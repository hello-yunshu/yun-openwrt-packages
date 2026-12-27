from __future__ import annotations

import copy
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_script(name: str):
    path = ROOT / f"scripts/{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


validator = load_script("validate_mainstream_support")
assembler = load_script("assemble_feed")


class QualificationLevelTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "metadata/mainstream-support.json").read_text())

    def supported_row(self, data):
        return next(row for row in data["qualificationMatrix"] if row["status"] == "pending")

    def mark_row(self, row, level):
        row["status"] = level
        row["checks"] = {
            "build": "passed",
            "dependencyResolution": "passed",
            "signature": "passed",
            "cleanInstall": "passed",
            "upgrade": "passed",
            "runtime": "not-evaluated-device" if level == "build-install-qualified" else "passed",
        }
        row["evidence"] = {
            "sourceCommit": "a" * 40,
            "buildRun": "https://example.invalid/build/123",
            "buildEvidence": "https://example.invalid/build-evidence.json",
            "signatureEvidence": "https://example.invalid/signature-evidence.json",
            "dependencyEvidence": "https://example.invalid/dependency-evidence.json",
            "installEvidence": "https://example.invalid/install-evidence.json",
            "upgradeEvidence": "https://example.invalid/upgrade-evidence.json",
        }
        if level == "device-runtime-qualified":
            row["evidence"]["runtimeEvidence"] = "https://example.invalid/runtime-evidence.json"

    def test_real_matrix_remains_pending(self):
        validator.validate(copy.deepcopy(self.data))
        statuses = {row["status"] for row in self.data["qualificationMatrix"]}
        self.assertLessEqual(statuses, {"pending", "unsupported", "device-runtime-qualified"})
        # A cell may only be promoted through the recorded evidence path, so the
        # one promoted cell must stay pinned to the verified package/release/arch.
        promoted = [
            row for row in self.data["qualificationMatrix"]
            if row["status"] == "device-runtime-qualified"
        ]
        self.assertEqual(
            [(row["package"], row["openwrtVersion"], row["packageArch"]) for row in promoted],
            [("luci-app-performance-manager-all", "25.12.6", "x86_64")],
        )

    def test_build_install_level_does_not_require_or_claim_device_runtime(self):
        row = self.supported_row(self.data)
        self.mark_row(row, "build-install-qualified")
        validator.validate(self.data)

    def test_device_runtime_level_requires_runtime_check_and_evidence(self):
        row = self.supported_row(self.data)
        self.mark_row(row, "device-runtime-qualified")
        validator.validate(self.data)

    def test_build_install_level_cannot_claim_runtime_passed(self):
        row = self.supported_row(self.data)
        self.mark_row(row, "build-install-qualified")
        row["checks"]["runtime"] = "passed"
        with self.assertRaisesRegex(ValueError, "leave device Runtime unevaluated"):
            validator.validate(self.data)

    def test_device_runtime_level_requires_runtime_evidence(self):
        row = self.supported_row(self.data)
        self.mark_row(row, "device-runtime-qualified")
        del row["evidence"]["runtimeEvidence"]
        with self.assertRaisesRegex(ValueError, "without required evidence"):
            validator.validate(self.data)

    def test_ambiguous_qualified_status_is_rejected(self):
        row = self.supported_row(self.data)
        row["status"] = "qualified"
        with self.assertRaisesRegex(ValueError, "matrix status disagrees"):
            validator.validate(self.data)

    def test_candidate_accepts_build_install_rows_but_retains_each_level(self):
        selected = set(self.data["packages"])
        _, _, baseline = assembler.qualification_summary(self.data, selected)
        recorded_pending = [
            row for row in self.data["qualificationMatrix"] if row["status"] == "pending"
        ]
        for row in recorded_pending:
            self.mark_row(row, "build-install-qualified")
        levels, pending, counts = assembler.qualification_summary(self.data, selected)
        self.assertEqual(counts["build-install-qualified"],
                         baseline["build-install-qualified"] + len(recorded_pending))
        self.assertEqual(counts["unsupported"], baseline["unsupported"])
        self.assertEqual(counts["pending"], baseline["pending"] - len(recorded_pending))
        self.assertEqual(len(pending), counts["pending"])
        self.assertTrue(all(
            row["runtimeCheck"] == "not-evaluated-device"
            for row in levels if row["level"] == "build-install-qualified"
        ))

    def test_candidate_never_treats_pending_runtime_as_qualified(self):
        selected = set(self.data["packages"])
        _, _, baseline = assembler.qualification_summary(self.data, selected)
        row = self.supported_row(self.data)
        self.mark_row(row, "build-install-qualified")
        levels, pending, counts = assembler.qualification_summary(self.data, selected)
        self.assertEqual(len(pending), baseline["pending"] - 1)
        self.assertEqual(counts["build-install-qualified"],
                         baseline["build-install-qualified"] + 1)
        self.assertEqual(counts["pending"], baseline["pending"] - 1)

    def test_run_evidence_derives_build_verified_without_claiming_more(self):
        selected = set(self.data["packages"])
        baseline_levels, _, baseline_counts = assembler.qualification_summary(self.data, selected)
        cells = {
            (row["package"], row["openwrtVersion"], row["packageArch"])
            for row in baseline_levels if row["level"] == "pending"
        }
        levels, pending, counts = assembler.qualification_summary(self.data, selected, cells)
        self.assertEqual(pending, [])
        self.assertEqual(counts["pending"], 0)
        self.assertEqual(counts["build-verified"], len(cells))
        self.assertEqual(counts["unsupported"], baseline_counts["unsupported"])
        self.assertEqual(counts["build-install-qualified"], baseline_counts["build-install-qualified"])
        self.assertEqual(counts["device-runtime-qualified"], baseline_counts["device-runtime-qualified"])

    def test_new_package_without_qualification_rows_is_derived_at_assembly(self):
        selected_before = set(self.data["packages"])
        _, _, baseline = assembler.qualification_summary(self.data, selected_before)
        release_count = len(self.data["releases"])
        total_cells = sum(
            1
            for release in self.data["releases"]
            for arch in self.data["architectures"]
            if validator.arch_covers_release(arch, release["version"])
        )
        self.data["packages"]["luci-app-brand-new"] = {
            "repository": "https://github.com/hello-yunshu/luci-app-brand-new.git",
            "path": "package/luci-app-brand-new",
            "packageArch": "all",
            "architectures": ["x86_64"],
            "qualificationState": "pending",
        }
        validator.validate(self.data)
        selected = set(self.data["packages"])
        levels, pending, counts = assembler.qualification_summary(self.data, selected)
        new_cells = [row for row in levels if row["package"] == "luci-app-brand-new"]
        self.assertEqual({row["level"] for row in new_cells}, {"pending", "unsupported"})
        self.assertEqual(len(new_cells), total_cells)
        self.assertEqual(len([row for row in new_cells if row["level"] == "unsupported"]),
                         total_cells - release_count)
        self.assertEqual(counts["pending"], baseline["pending"] + release_count)
        self.assertEqual(counts["unsupported"],
                         baseline["unsupported"] + total_cells - release_count)
        self.assertEqual(len([row for row in pending if row["package"] == "luci-app-brand-new"]),
                         release_count)

        verified = {
            (row["package"], row["openwrtVersion"], row["packageArch"])
            for row in levels if row["level"] == "pending"
        }
        _, still_pending, counts = assembler.qualification_summary(self.data, selected, verified)
        self.assertEqual(still_pending, [])
        self.assertEqual(counts["build-verified"], baseline["pending"] + release_count)
        self.assertEqual(counts["pending"], 0)

    def test_local_revision_accepts_positive_integers(self):
        # The effective version is computed as 5.3.4.1, then 5.3.5.1 after an
        # upstream bump, so automatic lock refresh keeps working.
        for value in ("1", "2", "99"):
            with self.subTest(value=value):
                data = copy.deepcopy(self.data)
                data["packages"]["mosdns"]["localRevision"] = value
                validator.validate(data)

    def test_local_revision_rejects_non_positive_or_non_integer(self):
        for value in ("0", "01", "1.1", "1a", "", 1):
            with self.subTest(value=value):
                data = copy.deepcopy(self.data)
                data["packages"]["mosdns"]["localRevision"] = value
                with self.assertRaises(ValueError):
                    validator.validate(data)

    def test_local_revision_mode_accepts_known_values(self):
        for mode in ("version", "release"):
            with self.subTest(mode=mode):
                data = copy.deepcopy(self.data)
                data["packages"]["mosdns"]["localRevisionMode"] = mode
                validator.validate(data)

    def test_local_revision_mode_rejects_unknown_values(self):
        for mode in ("", "epoch", "release100", 1):
            with self.subTest(mode=mode):
                data = copy.deepcopy(self.data)
                data["packages"]["mosdns"]["localRevisionMode"] = mode
                with self.assertRaises(ValueError):
                    validator.validate(data)

    def test_local_release_and_local_version_are_retired(self):
        for retired in ("localRelease", "localVersion"):
            with self.subTest(retired=retired):
                data = copy.deepcopy(self.data)
                data["packages"]["mosdns"][retired] = "1"
                with self.assertRaises(ValueError):
                    validator.validate(data)

    def test_packages_without_local_revision_are_unaffected(self):
        data = copy.deepcopy(self.data)
        self.assertNotIn("localRevision", data["packages"]["luci-app-openclash"])
        validator.validate(data)


if __name__ == "__main__":
    unittest.main()
