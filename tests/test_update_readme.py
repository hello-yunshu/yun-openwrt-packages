from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/update_readme.py"
SPEC = importlib.util.spec_from_file_location("update_readme", SCRIPT)
update_readme = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(update_readme)

SUPPORT = {
    "releases": [{"version": "24.10.8"}, {"version": "25.12.6"}],
    "packages": {
        "luci-app-mosdns": {
            "architectures": ["x86_64", "aarch64_generic"],
            "releaseSeries": ["25.12"],
            "localRevision": "1",
        },
        "mosdns": {
            "architectures": ["x86_64", "aarch64_generic"],
            "releaseSeries": ["25.12"],
            "localRevision": "1",
            "localRevisionMode": "release",
        },
    },
}

LOCK = {
    "packages": {
        "luci-app-mosdns": {
            "repository": "https://github.com/sbwml/luci-app-mosdns.git",
            "packageVersion": "1.7.15",
        },
        "rill-runtime-manager": {
            "repository": "https://github.com/hello-yunshu/rill-openwrt-packages.git",
            "packageVersion": "1.0.0",
        },
        "mosdns": {
            "repository": "https://github.com/sbwml/luci-app-mosdns.git",
            "packageVersion": "5.3.4",
            "packageRelease": "15",
        },
    },
    "rillRuntime": {
        "repository": "https://github.com/hello-yunshu/rill-openwrt-packages",
        "releaseTag": "v1.5.6-r11",
        "packageVersion": "1.5.6",
    },
}

README = f"""# Feed

Intro.

## 软件包

{update_readme.START}
stale
{update_readme.END}

Tail.
"""


class UpdateReadmeTests(unittest.TestCase):
    def test_versions_follow_local_revision_modes(self):
        self.assertEqual(update_readme.package_version("luci-app-mosdns", LOCK, SUPPORT), "1.7.15.1")
        self.assertEqual(update_readme.package_version("mosdns", LOCK, SUPPORT), "5.3.4.1-r15")
        self.assertEqual(update_readme.package_version("rill-runtime", LOCK, SUPPORT), "1.5.6-r11")
        self.assertEqual(update_readme.package_version("rill-runtime-manager", LOCK, SUPPORT), "1.0.0")

    def test_render_orders_runtime_and_limits_coverage_to_declared_series(self):
        block = update_readme.render(SUPPORT, LOCK)
        rows = [line for line in block.splitlines() if line.startswith("| [")]
        names = [row.split("]")[0].split("[")[1] for row in rows]
        self.assertEqual(names, ["luci-app-mosdns", "rill-runtime", "rill-runtime-manager", "mosdns"])
        self.assertIn("| 1.7.15.1 | 25.12 · 2 种架构 |", block)
        self.assertIn("| 5.3.4.1-r15 | 25.12 · 2 种架构 |", block)
        self.assertIn("| 1.5.6-r11 | 24.10 / 25.12 |", block)

    def test_candidate_summary_and_idempotent_replace(self):
        candidate = {
            "status": "publishable-candidate",
            "publishable": True,
            "packages": ["mosdns"],
            "sourceLockSha256": "0123456789abcdef",
            "buildId": "45060083625",
        }
        block = update_readme.render(SUPPORT, LOCK, candidate)
        self.assertIn("**已发布** · 1 个软件包 · 源锁 `01234567`", block)
        self.assertIn("actions/runs/45060083625", block)
        once = update_readme.replace_block(README, block)
        self.assertEqual(update_readme.replace_block(once, block), once)
        self.assertNotIn("stale", once)

    def test_missing_or_duplicated_markers_are_rejected(self):
        with self.assertRaises(ValueError):
            update_readme.replace_block("# Feed\n", "block")
        with self.assertRaises(ValueError):
            update_readme.replace_block(README + README, "block")

    def test_english_block_uses_english_copy(self):
        block = update_readme.render(SUPPORT, LOCK, english=True)
        self.assertIn("| Package | Purpose | Version | Coverage |", block)
        self.assertIn("| 1.7.15.1 | 25.12 · 2 archs |", block)
        self.assertIn("Updated automatically on every published feed", block)
        self.assertNotIn("软件包", block)

    def test_repository_metadata_renders_deterministically(self):
        support = json.loads(update_readme.SUPPORT.read_text(encoding="utf-8"))
        lock = json.loads(update_readme.LOCK.read_text(encoding="utf-8"))
        block = update_readme.render(support, lock)
        self.assertEqual(block, update_readme.render(support, lock))
        self.assertIn("luci-app-nginx-manager", block)
        self.assertIn("rill-runtime", block)

    def test_write_mode_is_a_no_op_when_already_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            support = root / "support.json"
            lock = root / "lock.json"
            support.write_text(json.dumps(SUPPORT), encoding="utf-8")
            lock.write_text(json.dumps(LOCK), encoding="utf-8")
            path = root / "README.md"
            path.write_text(update_readme.replace_block(README, update_readme.render(SUPPORT, LOCK)), encoding="utf-8")
            path_en = root / "README.en.md"
            path_en.write_text(
                update_readme.replace_block(README, update_readme.render(SUPPORT, LOCK, english=True)),
                encoding="utf-8",
            )
            before = (path.read_text(encoding="utf-8"), path_en.read_text(encoding="utf-8"))
            args = [
                "--readme",
                str(path),
                "--readme-en",
                str(path_en),
                "--support",
                str(support),
                "--lock",
                str(lock),
                "--write",
            ]
            self.assertEqual(update_readme.main(args), 0)
            self.assertEqual((path.read_text(encoding="utf-8"), path_en.read_text(encoding="utf-8")), before)


if __name__ == "__main__":
    unittest.main()
