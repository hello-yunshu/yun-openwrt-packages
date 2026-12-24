from __future__ import annotations

import importlib.util
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/assemble_feed.py"
SPEC = importlib.util.spec_from_file_location("assemble_feed", SCRIPT)
assemble_feed = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(assemble_feed)


class AssembleFeedTests(unittest.TestCase):
    def fixture_identity(self, package, release=None):
        lock = json.loads((assemble_feed.ROOT / "metadata/source-lock.json").read_text())
        support = json.loads((assemble_feed.ROOT / "metadata/mainstream-support.json").read_text())
        item = lock.get("rillRuntime", {}) if package == "rill-runtime" else lock.get("packages", {}).get(package, {})
        package_meta = support.get("packages", {}).get(package, {})
        local_revision = package_meta.get("localRevision")
        version = (
            f"{item.get('packageVersion')}.{local_revision}"
            if local_revision
            else item.get("packageVersion") or "1.0"
        )
        if package_meta.get("kernelModule"):
            kernel_version = next(
                (entry.get("kernelVersion") for entry in support["releases"] if entry["version"] == release),
                "6.12.122",
            )
            version = f"{kernel_version}.{version}"
        return (
            item.get("releaseTag") or item.get("ref") or "fixture-sha",
            version,
        )

    def write_evidence(self, source_dir: Path, package: str, release: str, arch: str,
                       extension: str, source_ref: str, package_version: str,
                       package_bytes: bytes = b"fixture") -> None:
        evidence = {
            "package": package,
            "openwrtVersion": release,
            "packageArch": arch,
            "packageFormat": "ipk" if extension == ".ipk" else "apk",
            "packageSha256": hashlib.sha256(package_bytes).hexdigest(),
            "sourceRef": source_ref,
            "packageVersion": package_version,
        }
        support = json.loads((assemble_feed.ROOT / "metadata/mainstream-support.json").read_text())
        language_meta = support.get("packages", {}).get(package, {}).get("languagePackage")
        if package == "luci-app-mosdns" or language_meta:
            if language_meta:
                language_package = language_meta["name"]
                language_name = f"{language_package}-{language_meta['version']}.apk"
            else:
                language_package = "luci-i18n-mosdns-zh-cn"
                language_name = "luci-i18n-mosdns-zh-cn-fixture.apk"
            language_bytes = b"fixture-language"
            (source_dir / language_name).write_bytes(language_bytes)
            evidence["languagePackage"] = {
                "package": language_package,
                "filename": language_name,
                "sha256": hashlib.sha256(language_bytes).hexdigest(),
                "compiledLmoVerified": True,
            }
        (source_dir / f"{package}.build-evidence.json").write_text(json.dumps(evidence))

    def test_stages_only_the_complete_matrix_under_release_scoped_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifacts = root / "artifacts"
            output = root / "candidate"
            for (release, arch), packages in assemble_feed.expected_files().items():
                source_dir = artifacts / release / arch
                source_dir.mkdir(parents=True)
                for package, extension in packages:
                    source_ref, package_version = self.fixture_identity(package, release)
                    if package == "rill-runtime":
                        filename = f"rill-runtime-v{release}-{arch}{extension}"
                    elif extension == ".ipk":
                        filename = f"{package}_{package_version}_all.ipk"
                    else:
                        filename = f"{package}-{package_version}-r1.apk"
                    package_file = source_dir / filename
                    package_file.write_bytes(b"fixture")
                    self.write_evidence(
                        source_dir, package, release, arch, extension,
                        source_ref, package_version,
                    )
            count = assemble_feed.stage(artifacts, output)
            self.assertEqual(count, sum(len(v) for v in assemble_feed.expected_files().values()))
            cfi_version = self.fixture_identity("luci-app-cloudflare-ip")[1]
            manager_version = self.fixture_identity("rill-runtime-manager")[1]
            self.assertTrue((output / f"24.10.8/x86_64/luci-app-cloudflare-ip_{cfi_version}_all.ipk").is_file())
            self.assertTrue((output / f"25.12.6/mipsel_24kc/rill-runtime-manager-{manager_version}-r1.apk").is_file())
            rill_version = self.fixture_identity("rill-runtime")[0].removeprefix("v")
            # apk downloads by canonical <name>-<version>.apk; the staged tree
            # must not keep the imported multi-arch asset name.
            self.assertTrue((output / f"25.12.6/aarch64_cortex-a53/rill-runtime-{rill_version}.apk").is_file())
            self.assertFalse((output / "25.12.6/aarch64_cortex-a53/rill-runtime-v25.12.6-aarch64_cortex-a53.apk").exists())
            self.assertFalse((output / "24.10.8/mipsel_24kc/luci-app-performance-manager-all-1.0-r1.ipk").exists())
            candidate = json.loads((output / "candidate.json").read_text())
            self.assertTrue(candidate["publishable"])
            self.assertEqual(candidate["status"], "publishable-candidate")
            self.assertEqual(candidate["qualificationPolicy"], "automatic-build-verified")
            self.assertEqual(candidate["qualificationSummary"]["pending"], 0)
            self.assertGreater(candidate["qualificationSummary"]["build-verified"], 0)
            self.assertFalse(candidate["unqualifiedCells"])

    def test_accepts_real_hyphenated_arch_and_release_zero_apk_filenames(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifacts = root / "artifacts"
            output = root / "candidate"
            packages = {"luci-app-openclash", "luci-app-performance-manager-all"}
            for (release, arch), entries in assemble_feed.expected_files(packages).items():
                source_dir = artifacts / release / arch
                source_dir.mkdir(parents=True)
                for package, extension in entries:
                    source_ref, package_version = self.fixture_identity(package, release)
                    if extension == ".ipk":
                        filename = (
                            f"{package}_{package_version}-r7_{arch}.ipk"
                            if package == "luci-app-performance-manager-all"
                            else f"{package}_{package_version}_all.ipk"
                        )
                    elif package == "luci-app-openclash":
                        # Release 0 omits the -r suffix from the APK filename.
                        filename = f"{package}-{package_version}.apk"
                    else:
                        filename = f"{package}-{package_version}-r7.apk"
                    package_file = source_dir / filename
                    package_file.write_bytes(b"fixture")
                    self.write_evidence(
                        source_dir, package, release, arch, extension,
                        source_ref, package_version,
                    )
            with mock.patch.dict(os.environ, {"FEED_BUILD_ID": "run-42"}):
                assemble_feed.stage(artifacts, output, packages)
            manager_version = self.fixture_identity("luci-app-performance-manager-all")[1]
            openclash_version = self.fixture_identity("luci-app-openclash")[1]
            # The package release (-rN) moves independently of the upstream
            # version, so assert the staged shape instead of pinning -r7.
            manager_artifacts = sorted(
                (output / "24.10.8/aarch64_cortex-a53").glob(
                    f"luci-app-performance-manager-all_{manager_version}-r*_aarch64_cortex-a53.ipk"
                )
            )
            self.assertEqual(len(manager_artifacts), 1, manager_artifacts)
            self.assertTrue(
                (output / f"25.12.6/x86_64/luci-app-openclash-{openclash_version}.apk").is_file()
            )
            candidate = json.loads((output / "candidate.json").read_text())
            self.assertEqual(candidate.get("buildId"), "run-42")

    def test_rejects_missing_artifacts_before_staging_anything(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifacts = root / "empty"
            artifacts.mkdir()
            output = root / "candidate"
            with self.assertRaisesRegex(ValueError, "incomplete package artifact matrix"):
                assemble_feed.stage(artifacts, output)
            self.assertFalse(output.exists())

    def test_rejects_locked_package_artifact_from_a_different_source_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifacts = root / "artifacts"
            output = root / "candidate"
            packages = {"luci-app-nginx-manager"}
            for (release, arch), entries in assemble_feed.expected_files(packages).items():
                source_dir = artifacts / release / arch
                source_dir.mkdir(parents=True)
                for package, extension in entries:
                    source_ref, package_version = self.fixture_identity(package, release)
                    filename = f"{package}_{package_version}_all.ipk" if extension == ".ipk" else f"{package}-{package_version}-r1.apk"
                    artifact = source_dir / filename
                    artifact.write_bytes(b"fixture")
                    self.write_evidence(
                        source_dir, package, release, arch, extension,
                        "f" * 40 if release == "24.10.8" and arch == "x86_64" else source_ref,
                        package_version,
                    )
            with self.assertRaisesRegex(ValueError, "sourceRef differs from immutable source lock"):
                assemble_feed.stage(artifacts, output, packages)
            self.assertFalse(output.exists())

    def test_rejects_cfi_without_mark_dependency_closure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifacts = root / "artifacts"
            artifacts.mkdir()
            output = root / "candidate"
            with self.assertRaisesRegex(ValueError, "dependency closure.*cloudflare-ip-mark-exec"):
                assemble_feed.stage(artifacts, output, {"luci-app-cloudflare-ip"})
            self.assertFalse(output.exists())

    def test_rejects_cfi_mark_lock_ref_mismatch_before_staging(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            support_dir = root / "metadata"
            support_dir.mkdir(parents=True)
            support = json.loads((assemble_feed.ROOT / "metadata/mainstream-support.json").read_text())
            lock = json.loads((assemble_feed.ROOT / "metadata/source-lock.json").read_text())
            lock["packages"]["cloudflare-ip-mark-exec"]["ref"] = "e" * 40
            (support_dir / "mainstream-support.json").write_text(json.dumps(support))
            (support_dir / "source-lock.json").write_text(json.dumps(lock))
            artifacts = root / "artifacts"
            artifacts.mkdir()
            output = root / "candidate"
            original_root = assemble_feed.ROOT
            original_support = assemble_feed.SUPPORT
            assemble_feed.ROOT = root
            assemble_feed.SUPPORT = support_dir / "mainstream-support.json"
            try:
                with self.assertRaisesRegex(ValueError, "same upstream ref"):
                    assemble_feed.stage(artifacts, output)
            finally:
                assemble_feed.ROOT = original_root
                assemble_feed.SUPPORT = original_support
            self.assertFalse(output.exists())

    def test_rejects_mark_missing_cfi_architecture(self):
        support = json.loads((assemble_feed.ROOT / "metadata/mainstream-support.json").read_text())
        support["packages"]["cloudflare-ip-mark-exec"]["architectures"].remove("mipsel_24kc")
        with self.assertRaisesRegex(ValueError, "missing CFI architectures: mipsel_24kc"):
            assemble_feed.validate_dependency_closure(
                support, {"luci-app-cloudflare-ip", "cloudflare-ip-mark-exec"}
            )

    def test_partial_candidate_cannot_be_marked_publishable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifacts = root / "artifacts"
            output = root / "candidate"
            packages = {"luci-app-nginx-manager"}
            for (release, arch), entries in assemble_feed.expected_files(packages).items():
                source_dir = artifacts / release / arch
                source_dir.mkdir(parents=True)
                for package, extension in entries:
                    source_ref, package_version = self.fixture_identity(package, release)
                    if package == "rill-runtime":
                        filename = f"rill-runtime-v{release}-{arch}{extension}"
                    elif extension == ".ipk":
                        filename = f"{package}_{package_version}-r1_all.ipk"
                    else:
                        filename = f"{package}-{package_version}-r1.apk"
                    package_file = source_dir / filename
                    package_file.write_bytes(b"fixture")
                    self.write_evidence(
                        source_dir, package, release, arch, extension,
                        source_ref, package_version,
                    )
            assemble_feed.stage(artifacts, output, packages)
            candidate = json.loads((output / "candidate.json").read_text())
            self.assertEqual(candidate["status"], "partial-candidate")
            self.assertFalse(candidate["publishable"])
            self.assertIn("luci-app-performance-manager-all", candidate["omittedPackages"])


if __name__ == "__main__":
    unittest.main()
