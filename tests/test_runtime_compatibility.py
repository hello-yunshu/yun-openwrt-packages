import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from update_source_lock import check_runtime_compatibility


class RuntimeCompatibilityTests(unittest.TestCase):
    def test_minimum_only(self):
        check_runtime_compatibility("cf", "1.10.0", {"schemaVersion": 1, "minVersion": "1.5.6"})

    def test_legacy_pm_rejects_newer_releases(self):
        legacy = {"schemaVersion": 1, "minVersion": "1.5.6", "maxVersionExclusive": "1.5.7"}
        for version in ("1.5.7", "1.9.0", "1.10.0"):
            with self.assertRaises(ValueError):
                check_runtime_compatibility("pm", version, legacy)

    def test_discrete_versions(self):
        versions = ["1.5.6", "1.9.0", "1.10.0"]
        manifest = {"schemaVersion": 1, "minVersion": "1.5.6",
                    "maxVersionExclusive": "1.10.1", "supportedVersions": versions}
        for version in versions:
            check_runtime_compatibility("pm", version, manifest)
        for version in ("1.6.0", "1.9.1", "1.10.0-rc.1", "1.10.1"):
            with self.assertRaises(ValueError):
                check_runtime_compatibility("pm", version, manifest)
