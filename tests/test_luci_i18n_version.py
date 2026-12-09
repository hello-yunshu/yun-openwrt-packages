from __future__ import annotations

import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "luci_i18n_version", ROOT / "scripts/luci_i18n_version.py"
)
module = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(module)


class LuciI18nVersionTests(unittest.TestCase):
    def test_uses_source_commit_and_appends_yun_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = root / "luci-app-mosdns"
            (package / "po/zh_Hans").mkdir(parents=True)
            (package / "po/zh_Hans/mosdns.po").write_text("msgid x\n", encoding="utf-8")
            env = {
                **os.environ,
                "GIT_AUTHOR_NAME": "Test",
                "GIT_AUTHOR_EMAIL": "test@example.invalid",
                "GIT_COMMITTER_NAME": "Test",
                "GIT_COMMITTER_EMAIL": "test@example.invalid",
                "GIT_AUTHOR_DATE": "2026-09-12T10:29:46Z",
                "GIT_COMMITTER_DATE": "2026-09-12T10:29:46Z",
            }
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "translation"], cwd=root, check=True, env=env)
            version = module.translation_version(root, "3")
            self.assertRegex(version, r"^26\.255\.37786~[0-9a-f]{7}-r3$")


if __name__ == "__main__":
    unittest.main()
