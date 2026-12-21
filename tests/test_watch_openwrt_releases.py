import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import watch_openwrt_releases as watch

SPEC = __import__("importlib.util").util.spec_from_file_location(
    "validate_support", ROOT / "scripts/validate_mainstream_support.py")
validator = __import__("importlib.util").util.module_from_spec(SPEC)
SPEC.loader.exec_module(validator)


class OpenWrtWatcherTests(unittest.TestCase):
    def setUp(self):
        self.support = json.loads((ROOT / "metadata/mainstream-support.json").read_text())

    def test_plan_adds_point_releases_with_kernel_and_sdk_swap(self):
        change = watch.plan(
            {"stable_version": "25.12.8", "oldstable_version": "24.10.9"},
            self.support,
            {"25.12.8": "6.12.130", "24.10.9": "6.6.100"},
        )
        self.assertEqual(change.versions, ["24.10.9", "25.12.8"])
        by_version = {item["version"]: item for item in change.releases}
        self.assertEqual(by_version["25.12.8"]["kernelVersion"], "6.12.130")
        self.assertEqual(by_version["25.12.8"]["packageFormat"], "apk")
        self.assertTrue(by_version["25.12.8"]["sdkSwap"])
        self.assertEqual(by_version["25.12.8"]["sdkImage"],
                         by_version["25.12.7"]["sdkImage"])
        self.assertEqual(by_version["24.10.9"]["kernelVersion"], "6.6.100")
        self.assertEqual(by_version["24.10.9"]["packageFormat"], "ipk")
        self.assertEqual(by_version["24.10.9"]["sdkImage"], "ghcr.io/openwrt/sdk:x86_64-v24.10.8")
        self.assertTrue(by_version["24.10.9"]["sdkSwap"])

    def test_plan_leaves_new_series_for_manual_review(self):
        change = watch.plan(
            {"stable_version": "26.04.0", "oldstable_version": "25.12.7"},
            self.support, {},
        )
        self.assertEqual(change.versions, [])
        self.assertEqual(change.manual, ["26.04.0"])

    def test_apply_updates_only_release_metadata_and_validates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "metadata").mkdir()
            (root / "metadata/mainstream-support.json").write_text(
                json.dumps(self.support, indent=2))
            support = json.loads((root / "metadata/mainstream-support.json").read_text())
            change = watch.plan(
                {"stable_version": "25.12.8", "oldstable_version": "24.10.9"},
                support, {"25.12.8": "6.12.130", "24.10.9": "6.6.100"},
            )
            watch.apply(root, support, change)
            updated = json.loads((root / "metadata/mainstream-support.json").read_text())
            self.assertEqual([r["version"] for r in updated["releases"]],
                             ["24.10.8", "24.10.9", "25.12.6", "25.12.7", "25.12.8"])
            validator.validate(copy.deepcopy(updated))


if __name__ == "__main__":
    unittest.main(verbosity=2)
