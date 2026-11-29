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

ANCHOR_SOURCE = """\
\t\to = s.taboption('basic', form.DynamicList, 'remote_dns', _('Remote DNS server'));
\t\to.value('tls://208.67.220.220', _('Cisco Public DNS (208.67.220.220)'));
\t\to.default = 'tls://8.8.8.8';
\t\to.depends('configfile', '/var/etc/mosdns.json');
"""


class PatchLuciMosdnsUiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.package = Path(self.tmp.name)
        self.basic = self.package / patcher.BASIC_JS
        self.basic.parent.mkdir(parents=True)
        self.basic.write_text(ANCHOR_SOURCE, encoding="utf-8")
        self.init = self.package / patcher.INIT_SCRIPT
        self.init.parent.mkdir(parents=True)
        self.init.write_text(patcher.OLD_INIT_DEFAULT + "\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_adds_doh_presets_and_domestic_default(self):
        patcher.patch(self.package)
        text = self.basic.read_text(encoding="utf-8")
        self.assertIn("https://doh.pub/dns-query", text)
        self.assertIn("https://dns.alidns.com/dns-query", text)
        self.assertIn("o.default = 'https://doh.pub/dns-query';", text)
        self.assertNotIn("o.default = 'tls://8.8.8.8';", text)
        self.assertIn("o.depends('configfile', '/var/etc/mosdns.json');", text)
        init = self.init.read_text(encoding="utf-8")
        self.assertIn(patcher.NEW_INIT_DEFAULT, init)
        self.assertNotIn(patcher.OLD_INIT_DEFAULT, init)

    def test_is_idempotent(self):
        patcher.patch(self.package)
        first = self.basic.read_text(encoding="utf-8")
        patcher.patch(self.package)
        self.assertEqual(first, self.basic.read_text(encoding="utf-8"))

    def test_ignores_doh_presets_from_other_fields(self):
        # local_dns already offers a doh.pub preset; it must not be mistaken
        # for the remote_dns block being already patched.
        self.basic.write_text(
            "\t\to.value('https://doh.pub/dns-query', _('Tencent Public DNS (DNS over HTTPS)'));\n"
            + ANCHOR_SOURCE,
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
