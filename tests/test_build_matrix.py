from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/build_matrix.py"
SPEC = importlib.util.spec_from_file_location("build_matrix", SCRIPT)
build_matrix = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(build_matrix)


class BuildMatrixTests(unittest.TestCase):
    def test_matrix_uses_exact_release_format_pairs(self):
        rows = build_matrix.generate("available-only")
        support = json.loads((build_matrix.ROOT / "metadata/mainstream-support.json").read_text())
        self.assertEqual({(row["openwrtVersion"], row["packageFormat"]) for row in rows}, {
            (release["version"], release["packageFormat"]) for release in support["releases"]
        })

    def test_full_scope_fails_closed_while_source_locks_are_pending(self):
        lock = json.loads(build_matrix.SOURCE_LOCK.read_text())
        lock["packages"]["luci-app-openclash"]["state"] = "pending"
        with tempfile.TemporaryDirectory() as directory:
            lock_path = Path(directory) / "source-lock.json"
            lock_path.write_text(json.dumps(lock))
            original = build_matrix.SOURCE_LOCK
            build_matrix.SOURCE_LOCK = lock_path
            try:
                with self.assertRaisesRegex(ValueError, "required source locks are pending"):
                    build_matrix.generate("all-required")
            finally:
                build_matrix.SOURCE_LOCK = original

    def test_packages_filter_adds_mark_hard_dependency_for_cfi(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "github-output.txt"
            argv = ["build_matrix.py", "--scope", "available-only",
                    "--packages", "luci-app-cloudflare-ip", "--github-output", str(output)]
            with mock.patch("sys.argv", argv):
                self.assertEqual(build_matrix.main(), 0)
            text = output.read_text()
            matrix_line = next(
                line.split("=", 1)[1] for line in text.splitlines() if line.startswith("matrix=")
            )
            rows = json.loads(matrix_line)["include"]
            self.assertTrue(rows)
            self.assertEqual({row["package"] for row in rows},
                             {"luci-app-cloudflare-ip", "cloudflare-ip-mark-exec"})

    def test_rejects_cfi_mark_source_lock_mismatch(self):
        lock = json.loads(build_matrix.SOURCE_LOCK.read_text())
        lock["packages"]["cloudflare-ip-mark-exec"]["packageVersion"] = "0.0.0"
        with tempfile.TemporaryDirectory() as directory:
            lock_path = Path(directory) / "source-lock.json"
            lock_path.write_text(json.dumps(lock))
            original = build_matrix.SOURCE_LOCK
            build_matrix.SOURCE_LOCK = lock_path
            try:
                with self.assertRaisesRegex(ValueError, "same packageVersion"):
                    build_matrix.pending_source_locks()
            finally:
                build_matrix.SOURCE_LOCK = original

    def test_available_only_scope_contains_only_locked_sources(self):
        rows = build_matrix.generate("available-only")
        lock = json.loads(build_matrix.SOURCE_LOCK.read_text())
        self.assertEqual({row["package"] for row in rows}, {
            "luci-app-nginx-manager", "luci-app-upnp-nat-relay", "luci-app-openclash",
            "luci-app-cloudflare-ip", "luci-app-performance-manager-all", "rill-runtime-manager",
            "cloudflare-ip-mark-exec",
            "rill-runtime", "mosdns", "luci-app-mosdns", "geo2txt",
            "kmod-tcp-bbr3", "vmlinux-btf",
            "system-addon", "flowcone", "nat6", "luci-app-flowcone",
            "bandix", "luci-app-bandix", "vc100", "luci-app-vc100",
            "luci-app-arpbind", "luci-app-ramfree", "luci-app-aurora-config",
            "luci-theme-aurora", "luci-theme-vantage",
        })
        self.assertTrue(all(
            len(row["sourceRef"]) == 40
            if row["package"] != "rill-runtime"
            else row["sourceRef"] == lock["rillRuntime"]["releaseTag"]
            for row in rows
        ))
        support = json.loads((build_matrix.ROOT / "metadata/mainstream-support.json").read_text())
        expected_versions = {}
        for name, entry in lock["packages"].items():
            package = support["packages"].get(name, {})
            revision = package.get("localRevision")
            mode = package.get("localRevisionMode", "version")
            if package.get("kernelModule"):
                release_version = package["releaseVersions"][0]
                kernel = next(
                    release["kernelVersion"] for release in support["releases"]
                    if release["version"] == release_version and release.get("kernelVersion")
                )
                expected_versions[name] = f"{kernel}.{entry['packageVersion']}"
            else:
                expected_versions[name] = (
                    f"{entry['packageVersion']}.{revision}"
                    if revision
                    else entry["packageVersion"]
                )
        expected_versions["rill-runtime"] = lock["rillRuntime"]["packageVersion"]
        self.assertEqual({row["package"]: row["expectedPackageVersion"] for row in rows}, expected_versions)

    def test_local_revision_rebases_on_upstream_bump(self):
        # refresh-locks rewrites source-lock; the local revision must follow
        # automatically instead of pinning the old upstream version.
        lock = json.loads(build_matrix.SOURCE_LOCK.read_text())
        lock["packages"]["luci-app-mosdns"]["packageVersion"] = "1.7.16"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "source-lock.json"
            path.write_text(json.dumps(lock), encoding="utf-8")
            with mock.patch.object(build_matrix, "SOURCE_LOCK", path):
                rows = build_matrix.generate("available-only")
        versions = {
            row["expectedPackageVersion"]
            for row in rows
            if row["package"] == "luci-app-mosdns"
        }
        self.assertEqual(versions, {"1.7.16.3"})

    def test_release_mode_preserves_upstream_release_and_source_version(self):
        # The package metadata VERSION is overridden without changing
        # PKG_VERSION, which is embedded in mosdns's source tarball URL.
        lock = json.loads(build_matrix.SOURCE_LOCK.read_text())
        locked = lock["packages"]["mosdns"]
        source_version = locked["packageVersion"]
        source_release = locked["packageRelease"]
        rows = build_matrix.generate("available-only")
        mosdns = next(row for row in rows if row["package"] == "mosdns")
        self.assertEqual(mosdns["localRevisionMode"], "release")
        self.assertEqual(mosdns["sourcePackageVersion"], source_version)
        self.assertEqual(mosdns["packageRelease"], source_release)
        self.assertEqual(mosdns["localVersion"], f"{source_version}.1")
        self.assertEqual(mosdns["expectedPackageVersion"], f"{source_version}.1")

    def test_release_mode_rebases_version_and_upstream_release(self):
        lock = json.loads(build_matrix.SOURCE_LOCK.read_text())
        lock["packages"]["mosdns"]["packageVersion"] = "5.3.5"
        lock["packages"]["mosdns"]["packageRelease"] = "16"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "source-lock.json"
            path.write_text(json.dumps(lock), encoding="utf-8")
            with mock.patch.object(build_matrix, "SOURCE_LOCK", path):
                rows = build_matrix.generate("available-only")
        mosdns = next(row for row in rows if row["package"] == "mosdns")
        self.assertEqual(mosdns["localVersion"], "5.3.5.1")
        self.assertEqual(mosdns["packageRelease"], "16")

    def test_runtime_manager_is_locked_to_the_rill_source_commit(self):
        rows = build_matrix.generate("available-only")
        manager_rows = [row for row in rows if row["package"] == "rill-runtime-manager"]
        self.assertTrue(manager_rows)
        lock = json.loads(build_matrix.SOURCE_LOCK.read_text())
        manager_ref = lock["packages"]["rill-runtime-manager"]["ref"]
        self.assertEqual({row["sourceRef"] for row in manager_rows}, {manager_ref})
        for package in ("luci-app-cloudflare-ip", "luci-app-performance-manager-all"):
            consumer_rows = [row for row in rows if row["package"] == package]
            self.assertTrue(consumer_rows)
            self.assertEqual({row["rillSourceCommit"] for row in consumer_rows}, {manager_ref})

    def test_native_architecture_scope_is_reflected_in_manifest(self):
        data = build_matrix.load_matrix()
        for package in ("rill-runtime", "luci-app-performance-manager-all"):
            self.assertEqual(
                set(data["packages"][package]["architectures"]),
                {
                    "x86_64", "aarch64_generic", "aarch64_cortex-a53",
                    "aarch64_cortex-a72", "aarch64_cortex-a76",
                    "arm_cortex-a7_neon-vfpv4",
                },
            )

    def test_candidate_matrix_size_and_signing_axes(self):
        rows = build_matrix.generate("available-only")
        support = json.loads((build_matrix.ROOT / "metadata/mainstream-support.json").read_text())
        lock = json.loads(build_matrix.SOURCE_LOCK.read_text())
        expected_rows = 0
        for name in set(lock["packages"]) | {"rill-runtime"}:
            package = support["packages"][name]
            for release in support["releases"]:
                if build_matrix.covers_release(package, release["version"]):
                    expected_rows += sum(
                        1 for arch in support["architectures"]
                        if arch["packageArch"] in package["architectures"]
                        and build_matrix.arch_covers_release(arch, release["version"])
                    )
        self.assertEqual(len(rows), expected_rows)
        self.assertEqual(
            len(build_matrix.index_matrix("available-only")),
            len({(row["openwrtVersion"], row["packageArch"]) for row in rows}),
        )

    def test_noarch_cfi_and_manager_include_mips(self):
        data = build_matrix.load_matrix()
        for package in ("luci-app-cloudflare-ip", "rill-runtime-manager"):
            self.assertIn("mipsel_24kc", data["packages"][package]["architectures"])

    def test_sdk_tag_is_release_and_target_pinned(self):
        rows = build_matrix.generate("available-only")
        self.assertTrue(all(row["sdkTag"].endswith("-v" + row["openwrtVersion"]) for row in rows))

    def test_runtime_rows_are_imports_from_qualified_release_assets(self):
        data = build_matrix.load_matrix()
        self.assertEqual(len(data["packages"]["rill-runtime"]["architectures"]), 6)

    def test_light_tier_architectures_exclude_rill_and_heavy_packages(self):
        data = build_matrix.load_matrix()
        light = {arch["packageArch"] for arch in data["architectures"] if arch.get("tier") == "light"}
        self.assertIn("mipsel_24kc", light)
        self.assertIn("arm_cortex-a15_neon-vfpv4", light)
        self.assertIn("arm_cortex-a9", light)
        self.assertIn("arm_cortex-a9_vfpv3-d16", light)
        self.assertIn("mips_24kc", light)
        for package in ("luci-app-performance-manager-all", "rill-runtime", "mosdns", "luci-app-mosdns"):
            self.assertEqual(set(data["packages"][package]["architectures"]) & light, set(), package)
        for package in ("luci-app-cloudflare-ip", "cloudflare-ip-mark-exec", "luci-app-nginx-manager",
                        "luci-app-upnp-nat-relay", "luci-app-openclash", "rill-runtime-manager"):
            self.assertTrue(light <= set(data["packages"][package]["architectures"]), package)

    def test_new_architectures_are_scoped_to_25_12_release_series(self):
        rows = build_matrix.generate("available-only")
        new_arches = {"arm_cortex-a15_neon-vfpv4", "arm_cortex-a9", "arm_cortex-a9_vfpv3-d16", "mips_24kc"}
        versions = {row["openwrtVersion"] for row in rows if row["packageArch"] in new_arches}
        self.assertTrue(versions)
        self.assertTrue(all(version.startswith("25.12.") for version in versions), versions)

    def test_new_support_package_is_built_without_script_changes(self):
        support = build_matrix.load_matrix()
        lock = json.loads(build_matrix.SOURCE_LOCK.read_text())
        support["packages"]["luci-app-brand-new"] = {
            "repository": "https://github.com/hello-yunshu/luci-app-brand-new.git",
            "path": "package/luci-app-brand-new",
            "packageArch": "all",
            "architectures": ["x86_64"],
            "qualificationState": "pending",
        }
        lock["packages"]["luci-app-brand-new"] = {
            "repository": "https://github.com/hello-yunshu/luci-app-brand-new.git",
            "path": "package/luci-app-brand-new",
            "ref": "a" * 40,
            "packageVersion": "1.0.0",
            "state": "locked",
        }
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            (directory / "support.json").write_text(json.dumps(support), encoding="utf-8")
            (directory / "lock.json").write_text(json.dumps(lock), encoding="utf-8")
            original_support, original_lock = build_matrix.SUPPORT, build_matrix.SOURCE_LOCK
            build_matrix.SUPPORT = directory / "support.json"
            build_matrix.SOURCE_LOCK = directory / "lock.json"
            try:
                rows = [
                    row for row in build_matrix.generate("available-only")
                    if row["package"] == "luci-app-brand-new"
                ]
            finally:
                build_matrix.SUPPORT, build_matrix.SOURCE_LOCK = original_support, original_lock
        self.assertEqual({row["sourceRef"] for row in rows}, {"a" * 40})
        support = json.loads((build_matrix.ROOT / "metadata/mainstream-support.json").read_text())
        self.assertEqual({row["openwrtVersion"] for row in rows},
                         {release["version"] for release in support["releases"]})

    def test_undeclared_support_package_is_pending_instead_of_crashing(self):
        support = build_matrix.load_matrix()
        support["packages"]["luci-app-undeclared"] = {
            "packageArch": "all",
            "architectures": ["x86_64"],
            "qualificationState": "pending",
        }
        lock = json.loads(build_matrix.SOURCE_LOCK.read_text())
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            (directory / "support.json").write_text(json.dumps(support), encoding="utf-8")
            (directory / "lock.json").write_text(json.dumps(lock), encoding="utf-8")
            original_support, original_lock = build_matrix.SUPPORT, build_matrix.SOURCE_LOCK
            build_matrix.SUPPORT = directory / "support.json"
            build_matrix.SOURCE_LOCK = directory / "lock.json"
            try:
                pending = dict(build_matrix.pending_source_locks())
            finally:
                build_matrix.SUPPORT, build_matrix.SOURCE_LOCK = original_support, original_lock
        self.assertIn("luci-app-undeclared", pending)
        self.assertIn("declare repository and path", pending["luci-app-undeclared"])


    def _generate_with_metadata(self, *, lock: dict | None = None, support: dict | None = None) -> list[dict]:
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            paths = {}
            if lock is not None:
                paths["lock"] = directory / "source-lock.json"
                paths["lock"].write_text(json.dumps(lock), encoding="utf-8")
            if support is not None:
                paths["support"] = directory / "support.json"
                paths["support"].write_text(json.dumps(support), encoding="utf-8")
            originals = {}
            for key, attr in (("lock", "SOURCE_LOCK"), ("support", "SUPPORT")):
                if key in paths:
                    originals[attr] = getattr(build_matrix, attr)
                    setattr(build_matrix, attr, paths[key])
            try:
                return build_matrix.generate("available-only")
            finally:
                for attr, value in originals.items():
                    setattr(build_matrix, attr, value)

    @staticmethod
    def _fingerprints(rows: list[dict], package: str) -> set[str]:
        return {row["cacheFingerprint"] for row in rows if row["package"] == package}

    def test_cache_fingerprint_is_stable_when_unrelated_package_is_bumped(self):
        baseline = build_matrix.generate("available-only")
        lock = json.loads(build_matrix.SOURCE_LOCK.read_text())
        lock["packages"]["luci-app-nginx-manager"]["ref"] = "c" * 40
        lock["packages"]["luci-app-nginx-manager"]["packageVersion"] = "9.9.9"
        bumped = self._generate_with_metadata(lock=lock)

        self.assertNotEqual(
            self._fingerprints(baseline, "luci-app-nginx-manager"),
            self._fingerprints(bumped, "luci-app-nginx-manager"),
        )
        for unaffected in (
            "luci-app-upnp-nat-relay",
            "luci-app-cloudflare-ip",
            "luci-app-performance-manager-all",
            "mosdns",
        ):
            self.assertEqual(
                self._fingerprints(baseline, unaffected),
                self._fingerprints(bumped, unaffected),
                f"{unaffected} cache fingerprint must not depend on another package's lock entry",
            )

    def test_cache_fingerprint_is_stable_when_unrelated_support_entry_changes(self):
        baseline = build_matrix.generate("available-only")
        support = build_matrix.load_matrix()
        support["packages"]["luci-app-nginx-manager"]["qualificationState"] = "changed-elsewhere"
        changed = self._generate_with_metadata(support=support)

        self.assertNotEqual(
            self._fingerprints(baseline, "luci-app-nginx-manager"),
            self._fingerprints(changed, "luci-app-nginx-manager"),
        )
        for unaffected in (
            "luci-app-upnp-nat-relay",
            "luci-app-cloudflare-ip",
            "luci-app-performance-manager-all",
        ):
            self.assertEqual(
                self._fingerprints(baseline, unaffected),
                self._fingerprints(changed, unaffected),
                f"{unaffected} cache fingerprint must not depend on another package's support entry",
            )

    def test_cache_fingerprint_follows_rill_runtime_dependency(self):
        baseline = build_matrix.generate("available-only")
        lock = json.loads(build_matrix.SOURCE_LOCK.read_text())
        new_ref = "d" * 40
        lock["packages"]["rill-runtime-manager"]["ref"] = new_ref
        lock["rillRuntime"]["packageCommit"] = new_ref
        bumped = self._generate_with_metadata(lock=lock)

        for consumer in (
            "luci-app-cloudflare-ip",
            "luci-app-performance-manager-all",
            "rill-runtime-manager",
        ):
            self.assertNotEqual(
                self._fingerprints(baseline, consumer),
                self._fingerprints(bumped, consumer),
                f"{consumer} must rebuild when the Rill runtime commit moves",
            )
        self.assertEqual(
            self._fingerprints(baseline, "luci-app-nginx-manager"),
            self._fingerprints(bumped, "luci-app-nginx-manager"),
        )

    def test_workflow_package_cache_key_uses_per_cell_fingerprint(self):
        workflow = (build_matrix.ROOT / ".github/workflows/build.yml").read_text(encoding="utf-8")
        key_lines = [line for line in workflow.splitlines() if "yun-feed-pkg-" in line]
        self.assertEqual(len(key_lines), 1)
        key = key_lines[0]
        self.assertIn("matrix.cacheFingerprint", key)
        hash_expression = key[key.index("hashFiles("):]
        self.assertNotIn("metadata/source-lock.json", hash_expression)
        self.assertNotIn("metadata/mainstream-support.json", hash_expression)


if __name__ == "__main__":
    unittest.main()
