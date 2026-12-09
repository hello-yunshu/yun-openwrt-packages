import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

import importlib.util

spec = importlib.util.spec_from_file_location(
    "patch_luci_mosdns_ui", ROOT / "scripts/patch_luci_mosdns_ui.py"
)
patcher = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(patcher)

BASIC_SOURCE = """\
\t\to = s.taboption('basic', form.DynamicList, 'remote_dns', _('Remote DNS server'));
\t\to.value('tls://208.67.220.220', _('Cisco Public DNS (208.67.220.220)'));
\t\to.default = 'tls://8.8.8.8';
\t\to.depends('configfile', '/var/etc/mosdns.json');

\t\to = s.taboption('basic', form.Flag, 'custom_stream_media_dns', _('Custom Stream Media DNS'),
\t\t\t_('Netflix, Disney+, Hulu and streaming media rules list will use this DNS'));
\t\to.depends('configfile', '/var/etc/mosdns.json');
\t\to.default = false;

\t\to = s.taboption('basic', form.DynamicList, 'stream_media_dns', _('Streaming Media DNS server'));
\t\to.default = 'tls://8.8.8.8';
\t\to.depends('custom_stream_media_dns', '1');
"""

INIT_SOURCE = """\
get_config() {
\tconfig_get remote_dns $1 remote_dns "tls://8.8.8.8 tls://1.1.1.1"
}

generate_config() {
\t. /usr/share/libubox/jshn.sh
\tjson_init
\t# plugin: forward_stream_media
\tjson_add_object
\tjson_add_string "tag" "forward_stream_media"
\tjson_close_object
\t# plugin: fallback
\tjson_add_object
\tjson_add_string "tag" "fallback"
\tjson_add_object "args"
\tjson_add_string "secondary" "forward_remote_upstream"
\tjson_close_object
\tjson_close_object
\tjson_dump
}
"""


class PatchLuciMosdnsUiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.package = Path(self.tmp.name)
        self.basic = self.package / patcher.BASIC_JS
        self.basic.parent.mkdir(parents=True)
        self.basic.write_text(BASIC_SOURCE, encoding="utf-8")
        self.init = self.package / patcher.INIT_SCRIPT
        self.init.parent.mkdir(parents=True)
        self.init.write_text(INIT_SOURCE, encoding="utf-8")
        for relative in (patcher.POT_FILE, patcher.ZH_CN_PO):
            catalog = self.package / relative
            catalog.parent.mkdir(parents=True, exist_ok=True)
            catalog.write_text(
                'msgid "Remote DNS server"\nmsgstr "远程 DNS 服务器"\n'
                if relative == patcher.ZH_CN_PO
                else 'msgid "Remote DNS server"\nmsgstr ""\n',
                encoding="utf-8",
            )

    def tearDown(self):
        self.tmp.cleanup()

    def test_adds_doh_presets_and_domestic_default(self):
        patcher.patch(self.package)
        text = self.basic.read_text(encoding="utf-8")
        self.assertIn(patcher.DOH_URL, text)
        self.assertIn(patcher.ALIDNS_DOH_URL, text)
        self.assertIn("o.default = 'https://doh.pub/dns-query';", text)
        remote_block = text[
            text.index("'remote_dns'") : text.index("'remote_dns_backup'")
        ]
        self.assertNotIn("o.default = 'tls://8.8.8.8';", remote_block)
        self.assertIn("o.depends('configfile', '/var/etc/mosdns.json');", remote_block)
        init = self.init.read_text(encoding="utf-8")
        self.assertIn('config_get remote_dns $1 remote_dns "https://doh.pub/dns-query"', init)
        self.assertNotIn("tls://8.8.8.8 tls://1.1.1.1", init)

    def test_adds_backup_dynamiclist_between_remote_and_stream_media(self):
        patcher.patch(self.package)
        text = self.basic.read_text(encoding="utf-8")
        self.assertIn(
            "form.DynamicList, 'remote_dns_backup', _('Remote DNS backup server')", text
        )
        remote = text.index("'remote_dns'")
        backup = text.index("'remote_dns_backup'")
        stream = text.index("'custom_stream_media_dns'")
        self.assertLess(remote, backup)
        self.assertLess(backup, stream)
        backup_block = text[backup:stream]
        self.assertNotIn("o.default", backup_block)

    def test_adds_backup_label_to_pot_and_simplified_chinese_catalogs(self):
        patcher.patch(self.package)
        pot = (self.package / patcher.POT_FILE).read_text(encoding="utf-8")
        po = (self.package / patcher.ZH_CN_PO).read_text(encoding="utf-8")
        self.assertIn('msgid "Remote DNS backup server"\nmsgstr ""', pot)
        self.assertIn(
            'msgid "Remote DNS backup server"\nmsgstr "远程 DNS 备用服务器"', po
        )
        patcher.patch(self.package)
        self.assertEqual(pot.count('msgid "Remote DNS backup server"'), 1)
        self.assertEqual(po.count('msgid "Remote DNS backup server"'), 1)

    def test_refuses_to_overwrite_a_conflicting_translation(self):
        catalog = self.package / patcher.ZH_CN_PO
        catalog.write_text(
            'msgid "Remote DNS backup server"\nmsgstr "已有译法"\n', encoding="utf-8"
        )
        with self.assertRaisesRegex(patcher.PatchError, "unexpected translation"):
            patcher.patch(self.package)
        self.assertIn("已有译法", catalog.read_text(encoding="utf-8"))

    def test_po_version_is_set_before_luci_mk_and_idempotent(self):
        makefile = self.package / "Makefile"
        makefile.write_text(
            "PKG_NAME:=luci-app-mosdns\n\ninclude $(TOPDIR)/feeds/luci/luci.mk\n",
            encoding="utf-8",
        )
        version = "26.255.37786~dbdd91a-r3"
        self.assertTrue(patcher.set_po_version(self.package, version))
        lines = makefile.read_text(encoding="utf-8").splitlines()
        self.assertIn(f"PKG_PO_VERSION:={version}", lines)
        self.assertLess(
            lines.index(f"PKG_PO_VERSION:={version}"),
            next(i for i, line in enumerate(lines) if line.startswith("include") and line.endswith("luci.mk")),
        )
        before = makefile.read_text(encoding="utf-8")
        self.assertFalse(patcher.set_po_version(self.package, version))
        self.assertEqual(makefile.read_text(encoding="utf-8"), before)

    def test_init_renders_backup_upstream_and_conditional_secondary(self):
        patcher.patch(self.package)
        init = self.init.read_text(encoding="utf-8")
        self.assertIn('config_get remote_dns_backup $1 remote_dns_backup ""', init)
        self.assertIn('"tag" "forward_remote_backup"', init)
        self.assertIn('"tag" "forward_remote_backup_upstream"', init)
        self.assertIn("for addr in $remote_dns_backup", init)
        self.assertIn(
            '[ -n "$remote_dns_backup" ] && json_add_string "secondary" '
            '"forward_remote_backup_upstream" || json_add_string "secondary" '
            '"forward_remote_upstream"',
            init,
        )

    def test_is_idempotent(self):
        patcher.patch(self.package)
        first = (self.basic.read_text(encoding="utf-8"), self.init.read_text(encoding="utf-8"))
        patcher.patch(self.package)
        second = (self.basic.read_text(encoding="utf-8"), self.init.read_text(encoding="utf-8"))
        self.assertEqual(first, second)
        self.assertEqual(second[1].count('"tag" "forward_remote_backup"'), 1)
        self.assertEqual(second[1].count('"tag" "forward_remote_backup_upstream"'), 1)
        self.assertEqual(second[1].count("config_get remote_dns_backup"), 1)

    def test_tolerates_equivalent_formatting(self):
        self.basic.write_text(
            """\
\t\t o = s.taboption( "basic" , form . DynamicList , "remote_dns" , _("Remote DNS server") ) ;
\t\t o . value ( "tls://208.67.220.220" , _("Cisco") ) ;
\t\t o . default = "tls://8.8.8.8" ;
\t\t o . depends ( "configfile" , "/var/etc/mosdns.json" ) ;

\t\t o = s.taboption(
\t\t\t"basic",
\t\t\tform.Flag,
\t\t\t"custom_stream_media_dns",
\t\t\t_("Custom Stream Media DNS")
\t\t ) ;
\t\t o.depends("configfile", "/var/etc/mosdns.json");
""",
            encoding="utf-8",
        )
        self.init.write_text(
            """\
get_config() {
\tconfig_get  remote_dns  $1  remote_dns  'tls://8.8.8.8 tls://1.1.1.1'
}
generate_config() {
\t# plugin: forward_stream_media
\tjson_add_object
\tjson_add_string 'tag' 'forward_stream_media'
\tjson_close_object
\t# plugin: fallback
\tjson_add_object
\tjson_add_string 'tag' 'fallback'
\tjson_add_object 'args'
\tjson_add_string 'secondary' 'forward_remote_upstream'
\tjson_close_object
\tjson_close_object
}
""",
            encoding="utf-8",
        )
        patcher.patch(self.package)
        basic = self.basic.read_text(encoding="utf-8")
        init = self.init.read_text(encoding="utf-8")
        self.assertIn("'remote_dns_backup'", basic)
        self.assertIn('o.default = "https://doh.pub/dns-query";', basic)
        self.assertIn("config_get remote_dns $1 remote_dns 'https://doh.pub/dns-query'", init)
        self.assertIn('"tag" "forward_remote_backup_upstream"', init)

    def test_comment_mentions_do_not_count_as_patched(self):
        self.basic.write_text(
            "// remote_dns_backup is intentionally not provided here\n" + BASIC_SOURCE,
            encoding="utf-8",
        )
        self.init.write_text(
            '# json_add_string "tag" "forward_remote_backup"\n' + INIT_SOURCE,
            encoding="utf-8",
        )
        patcher.patch(self.package)
        basic = self.basic.read_text(encoding="utf-8")
        init = self.init.read_text(encoding="utf-8")
        self.assertEqual(basic.count("form.DynamicList, 'remote_dns_backup'"), 1)
        tags = [item["tag"] for item in patcher._tags(init)]
        self.assertEqual(tags.count("forward_remote_backup"), 1)
        self.assertEqual(tags.count("forward_remote_backup_upstream"), 1)

    def test_conflicting_backup_control_fails(self):
        self.basic.write_text(
            BASIC_SOURCE
            + "\n\t\to = s.taboption('basic', form.Value, 'remote_dns_backup', _('Backup'));\n",
            encoding="utf-8",
        )
        with self.assertRaises(ValueError) as ctx:
            patcher.patch(self.package)
        self.assertIn("remote_dns_backup", str(ctx.exception))
        self.assertIn("different semantics", str(ctx.exception))

    def test_conflicting_backup_plugin_fails(self):
        self.init.write_text(
            INIT_SOURCE.replace(
                '\t# plugin: fallback\n',
                '\t# plugin: forward_remote_backup\n'
                '\tjson_add_object\n'
                '\tjson_add_string "tag" "forward_remote_backup"\n'
                '\tjson_add_string "type" "forward"\n'
                '\tjson_close_object\n'
                '\t# plugin: fallback\n',
            ),
            encoding="utf-8",
        )
        with self.assertRaises(ValueError) as ctx:
            patcher.patch(self.package)
        self.assertIn("conflicts", str(ctx.exception))
        self.assertIn("forward_remote_backup_upstream", str(ctx.exception))

    def test_adapts_to_renamed_primary_secondary(self):
        # Upstream may rename the plugin that fallback points at; keep that tag
        # as the non-backup branch instead of pinning the old literal.
        self.init.write_text(
            INIT_SOURCE.replace(
                '"secondary" "forward_remote_upstream"', '"secondary" "custom_remote_tag"'
            ),
            encoding="utf-8",
        )
        patcher.patch(self.package)
        init = self.init.read_text(encoding="utf-8")
        self.assertIn(
            '[ -n "$remote_dns_backup" ] && json_add_string "secondary" '
            '"forward_remote_backup_upstream" || json_add_string "secondary" '
            '"custom_remote_tag"',
            init,
        )

    def test_missing_secondary_fails(self):
        self.init.write_text(
            INIT_SOURCE.replace(
                '\tjson_add_string "secondary" "forward_remote_upstream"\n', ""
            ),
            encoding="utf-8",
        )
        with self.assertRaises(ValueError) as ctx:
            patcher.patch(self.package)
        self.assertIn("secondary", str(ctx.exception))

    def test_ignores_doh_presets_from_other_fields(self):
        # local_dns already offers a doh.pub preset; it must not be mistaken
        # for the remote_dns block being already patched.
        self.basic.write_text(
            "\t\to.value('https://doh.pub/dns-query', _('Tencent Public DNS (DNS over HTTPS)'));\n"
            + BASIC_SOURCE,
            encoding="utf-8",
        )
        patcher.patch(self.package)
        text = self.basic.read_text(encoding="utf-8")
        self.assertIn("o.default = 'https://doh.pub/dns-query';", text)

    def test_rejects_missing_anchor(self):
        self.basic.write_text("o.default = 'tls://8.8.8.8';\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            patcher.patch(self.package)

    def test_rejects_missing_file(self):
        self.basic.unlink()
        with self.assertRaises(ValueError):
            patcher.patch(self.package)


if __name__ == "__main__":
    unittest.main()
