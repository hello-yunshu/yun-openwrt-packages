import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import validate_mainstream_support as validator


class CfiMarkSupportTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "metadata/mainstream-support.json").read_text())
        self.lock = json.loads((ROOT / "metadata/source-lock.json").read_text())

    def assert_invalid(self, data):
        with self.assertRaises(ValueError):
            validator.validate(copy.deepcopy(data))

    def test_valid_matrix_passes(self):
        validator.validate(copy.deepcopy(self.data), copy.deepcopy(self.lock))

    def test_mark_architectures_must_match_supported_arch_matrix(self):
        data = copy.deepcopy(self.data)
        data["packages"]["cloudflare-ip-mark-exec"]["architectures"].remove("mipsel_24kc")
        self.assert_invalid(data)

    def test_mark_release_versions_must_match_cfi(self):
        data = copy.deepcopy(self.data)
        data["packages"]["cloudflare-ip-mark-exec"]["releaseVersions"].pop()
        self.assert_invalid(data)

    def test_mark_package_arch_must_stay_architecture_specific(self):
        data = copy.deepcopy(self.data)
        data["packages"]["cloudflare-ip-mark-exec"]["packageArch"] = "all"
        self.assert_invalid(data)

    def test_cfi_package_path_is_pinned(self):
        data = copy.deepcopy(self.data)
        data["packages"]["cloudflare-ip-mark-exec"]["path"] = "package/other"
        self.assert_invalid(data)

    def test_duplicate_mark_arch_is_rejected(self):
        data = copy.deepcopy(self.data)
        data["packages"]["cloudflare-ip-mark-exec"]["architectures"].append("x86_64")
        self.assert_invalid(data)

    def test_cfi_and_mark_qualification_rows_must_be_complete(self):
        for package in ("luci-app-cloudflare-ip", "cloudflare-ip-mark-exec"):
            data = copy.deepcopy(self.data)
            row = next(r for r in data["qualificationMatrix"]
                       if r["package"] == package
                       and r["openwrtVersion"] == "25.12.6"
                       and r["packageArch"] == "arm_cortex-a7_neon-vfpv4")
            data["qualificationMatrix"].remove(row)
            self.assert_invalid(data)

    def test_source_lock_ref_package_version_and_repository_are_cross_checked(self):
        cases = []
        lock = copy.deepcopy(self.lock)
        lock["packages"]["cloudflare-ip-mark-exec"]["ref"] = "0" * 40
        cases.append((self.data, lock))
        lock = copy.deepcopy(self.lock)
        lock["packages"]["cloudflare-ip-mark-exec"]["packageVersion"] = "9.9.9"
        cases.append((self.data, lock))
        lock = copy.deepcopy(self.lock)
        lock["packages"]["cloudflare-ip-mark-exec"]["repository"] = "https://github.com/example/other.git"
        cases.append((self.data, lock))
        for data, case_lock in cases:
            with self.assertRaises(ValueError):
                validator.validate(copy.deepcopy(data), copy.deepcopy(case_lock))


if __name__ == "__main__":
    unittest.main(verbosity=2)
