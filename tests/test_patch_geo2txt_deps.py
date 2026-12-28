from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/patch_geo2txt_deps.py"
SPEC = importlib.util.spec_from_file_location("patch_geo2txt_deps", SCRIPT)
assert SPEC and SPEC.loader
patcher = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(patcher)

MAKEFILE = """\
include $(TOPDIR)/rules.mk

PKG_NAME:=geo2txt
PKG_VERSION:=1.0.1
PKG_RELEASE:=1

include $(INCLUDE_DIR)/package.mk

define Package/geo2txt
  SECTION:=utils
  CATEGORY:=Utilities
  TITLE:=V2ray geosite & geoip unpacking CLI tool
endef

define Package/geo2txt/install
\t$(INSTALL_DIR) $(1)/usr/bin
\t$(INSTALL_BIN) $(PKG_BUILD_DIR)/geo2txt $(1)/usr/bin/geo2txt
endef

$(eval $(call BuildPackage,geo2txt))
"""


class Geo2TxtDepsPatchTests(unittest.TestCase):
    def _write(self, directory: str, text: str = MAKEFILE) -> Path:
        path = Path(directory) / "Makefile"
        path.write_text(text, encoding="utf-8")
        return path

    def test_depends_lands_inside_package_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            makefile = self._write(tmp)
            self.assertTrue(patcher.apply(makefile))
            text = makefile.read_text(encoding="utf-8")
        block = text.split("define Package/geo2txt", 1)[1].split("endef", 1)[0]
        self.assertIn("DEPENDS:=+libc +libgcc", block)

    def test_extra_provides_block_is_added_after_package_definition(self):
        with tempfile.TemporaryDirectory() as tmp:
            makefile = self._write(tmp)
            self.assertTrue(patcher.apply(makefile))
            text = makefile.read_text(encoding="utf-8")
        self.assertIn("define Package/geo2txt/extra_provides", text)
        block = text.split("define Package/geo2txt/extra_provides", 1)[1].split("endef", 1)[0]
        self.assertIn("libc.so", block)
        self.assertIn("libgcc_s.so.1", block)
        # 宏会被 make 展开进同一行 recipe：echo 必须写在一行里，避免换行把
        # 包起来的 shell 命令截断成语法错误。
        recipe = [line for line in block.splitlines() if line.strip()]
        self.assertEqual(len(recipe), 1)
        # 必须插在 install 节之前，且不改动原 install 内容
        self.assertLess(text.index("extra_provides"), text.index("define Package/geo2txt/install"))

    def test_second_run_is_a_noop(self):
        with tempfile.TemporaryDirectory() as tmp:
            makefile = self._write(tmp)
            self.assertTrue(patcher.apply(makefile))
            before = makefile.read_text(encoding="utf-8")
            self.assertFalse(patcher.apply(makefile))
            self.assertEqual(makefile.read_text(encoding="utf-8"), before)

    def test_missing_package_block_fails_loudly(self):
        with tempfile.TemporaryDirectory() as tmp:
            makefile = self._write(tmp, "PKG_NAME:=geo2txt\n")
            with self.assertRaises(SystemExit):
                patcher.apply(makefile)

    def test_conflicting_depends_is_rejected(self):
        source = MAKEFILE.replace(
            "  TITLE:=V2ray geosite & geoip unpacking CLI tool\n",
            "  TITLE:=V2ray geosite & geoip unpacking CLI tool\n  DEPENDS:=+libcurl\n",
        )
        with tempfile.TemporaryDirectory() as tmp:
            makefile = self._write(tmp, source)
            with self.assertRaises(SystemExit):
                patcher.apply(makefile)


if __name__ == "__main__":
    unittest.main()