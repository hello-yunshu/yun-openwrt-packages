from __future__ import annotations

import hashlib
import importlib.util
import struct
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "verify_mosdns_i18n", ROOT / "scripts/verify_mosdns_i18n.py"
)
module = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(module)


def lmo_with_translation(msgid: str, translation: str | None) -> bytes:
    entries = []
    strings = bytearray()
    if translation is not None:
        value = translation.encode("utf-8")
        offset = len(strings)
        strings.extend(value)
        strings.extend(b"\0" * ((4 - len(value) % 4) % 4))
        entries.append((module.sfh_hash(msgid.encode()), 1, offset, len(value)))
    index_offset = len(strings)
    index = b"".join(struct.pack(">IIII", *entry) for entry in entries)
    return bytes(strings) + index + struct.pack(">I", index_offset)


class VerifyMosdnsI18nTests(unittest.TestCase):
    def test_rejects_lmo_without_the_new_translation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifact = root / "zh.apk"
            artifact.write_bytes(b"fake apk")
            lmo = root / "source.lmo"
            lmo.write_bytes(lmo_with_translation("Remote DNS server", "远程 DNS 服务器"))
            tool = root / "apk"
            tool.write_text(
                "#!/bin/sh\n"
                "mkdir -p usr/lib/lua/luci/i18n\n"
                f"cp '{lmo}' usr/lib/lua/luci/i18n/mosdns.zh-cn.lmo\n",
                encoding="utf-8",
            )
            tool.chmod(0o755)
            with self.assertRaisesRegex(ValueError, "has translation None"):
                module.verify_language_package(artifact, str(tool))

    def test_rejects_wrong_translation_for_the_msgid(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifact = root / "zh.apk"
            artifact.write_bytes(b"fake apk")
            lmo = root / "source.lmo"
            lmo.write_bytes(lmo_with_translation(module.MSGID, "错误译文"))
            tool = root / "apk"
            tool.write_text(
                "#!/bin/sh\n"
                "mkdir -p usr/lib/lua/luci/i18n\n"
                f"cp '{lmo}' usr/lib/lua/luci/i18n/mosdns.zh-cn.lmo\n",
                encoding="utf-8",
            )
            tool.chmod(0o755)
            with self.assertRaisesRegex(ValueError, "expected"):
                module.verify_language_package(artifact, str(tool))

    def test_accepts_relative_artifact_path_when_extraction_changes_cwd(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifact = root / "zh.apk"
            artifact.write_bytes(b"fake apk")
            source = root / "source.lmo"
            source.write_bytes(lmo_with_translation(module.MSGID, module.MSGSTR))
            tool = root / "apk"
            tool.write_text(
                "#!/bin/sh\n"
                "mkdir -p usr/lib/lua/luci/i18n\n"
                f"cp '{source}' usr/lib/lua/luci/i18n/mosdns.zh-cn.lmo\n",
                encoding="utf-8",
            )
            tool.chmod(0o755)
            old_cwd = Path.cwd()
            try:
                import os
                os.chdir(root)
                module.verify_language_package(Path("zh.apk"), str(tool))
            finally:
                os.chdir(old_cwd)

    def test_accepts_lmo_with_msgid_and_chinese_msgstr(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifact = root / "zh.apk"
            artifact.write_bytes(b"fake apk")
            source = root / "source.lmo"
            source.write_bytes(lmo_with_translation(module.MSGID, module.MSGSTR))
            tool = root / "apk"
            tool.write_text(
                "#!/bin/sh\n"
                "mkdir -p usr/lib/lua/luci/i18n\n"
                f"cp '{source}' usr/lib/lua/luci/i18n/mosdns.zh-cn.lmo\n",
                encoding="utf-8",
            )
            tool.chmod(0o755)
            evidence = module.verify_language_package(artifact, str(tool))
            self.assertTrue(evidence["compiledLmoVerified"])
            self.assertEqual(evidence["sha256"], hashlib.sha256(b"fake apk").hexdigest())


if __name__ == "__main__":
    unittest.main()
