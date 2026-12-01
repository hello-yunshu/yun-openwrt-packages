from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/update_source_lock.py"
SPEC = importlib.util.spec_from_file_location("update_source_lock", SCRIPT)
update_source_lock = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(update_source_lock)

FIXTURES = Path(__file__).resolve().parent / "fixtures/version_layouts"


def copy_fixture(name: str, destination: Path) -> Path:
    target = destination / name
    shutil.copytree(FIXTURES / name, target)
    return target


def make_git_repo(root: Path, files: dict[str, str],
                  symlinks: dict[str, str] | None = None) -> str:
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    for relative, content in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    for relative, target in (symlinks or {}).items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(target, path)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
         "commit", "-q", "-m", "fixture"],
        cwd=root, check=True,
    )
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()


class VersionLayoutTests(unittest.TestCase):
    def stage(self, directory: Path, fixture: str, path: str = ".",
              package_name: str = "fixture-pkg") -> tuple[str, Path, Path]:
        source = copy_fixture(fixture, directory)
        sdk = directory / "sdk"
        sdk_package = sdk / "package" / package_name
        sdk_package.mkdir(parents=True)
        version = update_source_lock.staged_source_version(
            source, path, sdk, sdk_package, package_name
        )
        return version, source, sdk_package

    def test_inline_pkg_version(self):
        with tempfile.TemporaryDirectory() as directory:
            version, _, _ = self.stage(Path(directory), "inline", package_name="inline-pkg")
            self.assertEqual(version, "1.2.3")

    def test_dynamic_shell_version_reads_version_file(self):
        with tempfile.TemporaryDirectory() as directory:
            version, _, sdk_package = self.stage(
                Path(directory), "dynamic-version", package_name="dynamic-pkg"
            )
            self.assertEqual(version, "2.0.0")
            self.assertEqual((sdk_package / "VERSION").read_text(), "2.0.0\n")

    def test_include_package_version_mk_reads_version_and_stages_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            version, _, sdk_package = self.stage(
                Path(directory), "include-package-version", package_name="include-pkg"
            )
            self.assertEqual(version, "2.7.1_rc2")
            self.assertEqual((sdk_package / "VERSION").read_text(), "2.7.1-rc.2\n")
            self.assertFalse((sdk_package / "package-version.mk").is_symlink())
            self.assertIn("PKG_VERSION:=$(strip", (sdk_package / "package-version.mk").read_text())

    def test_include_package_version_mk_supports_nested_package_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            version, _, _ = self.stage(
                Path(directory), "include-package-version",
                path="package/nested", package_name="nested-pkg",
            )
            self.assertEqual(version, "3.1.4")

    def test_version_txt_is_supported(self):
        with tempfile.TemporaryDirectory() as directory:
            version, _, sdk_package = self.stage(
                Path(directory), "version-txt", package_name="version-txt-pkg"
            )
            self.assertEqual(version, "6.7.8")
            self.assertEqual((sdk_package / "VERSION.txt").read_text(), "6.7.8\n")

    def test_pkg_source_version_indirection(self):
        with tempfile.TemporaryDirectory() as directory:
            version, _, _ = self.stage(
                Path(directory), "pkg-source-version", package_name="source-version-pkg"
            )
            self.assertEqual(version, "3.4.5")

    def test_pkg_source_version_only_is_a_version_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            version, _, _ = self.stage(
                Path(directory), "pkg-source-version-only", package_name="source-version-only"
            )
            self.assertEqual(version, "4.5.6")

    def test_pkg_source_version_commit_is_not_treated_as_a_version(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(update_source_lock.VersionResolutionError,
                                        "immutable commit"):
                self.stage(
                    Path(directory), "pkg-source-version-commit",
                    package_name="commit-version-pkg",
                )

    def test_other_mk_include_is_followed(self):
        with tempfile.TemporaryDirectory() as directory:
            version, _, _ = self.stage(
                Path(directory), "other-mk", package_name="other-mk-pkg"
            )
            self.assertEqual(version, "5.6.7")

    def test_multiple_packages_select_the_requested_path(self):
        with tempfile.TemporaryDirectory() as directory_a:
            version_a, _, _ = self.stage(
                Path(directory_a), "multi-package", path="package/a", package_name="package-a"
            )
        with tempfile.TemporaryDirectory() as directory_b:
            version_b, _, _ = self.stage(
                Path(directory_b), "multi-package", path="package/b", package_name="package-b"
            )
        self.assertEqual(version_a, "1.0.0")
        self.assertEqual(version_b, "2.0.0")

    def test_missing_version_reports_identity_and_strategies(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            root.mkdir()
            commit = make_git_repo(root, {"Makefile": (FIXTURES / "missing/Makefile").read_text()})
            with self.assertRaises(update_source_lock.VersionResolutionError) as caught:
                update_source_lock.read_makefile_version(str(root), commit, ".")
            message = str(caught.exception)
            for token in (
                "repository=", "ref=", "path=.", "inline PKG_VERSION",
                "PKG_SOURCE_VERSION",
            ):
                self.assertIn(token, message)

    def test_read_makefile_version_resolves_symlinked_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            root.mkdir()
            makefile = (FIXTURES / "include-package-version/Makefile").read_text()
            commit = make_git_repo(
                root,
                {
                    "package-version.mk": (
                        FIXTURES / "include-package-version/package-version.mk"
                    ).read_text(),
                    "VERSION": "2.7.1\n",
                    "package/example/Makefile": makefile,
                },
                symlinks={
                    "package/example/package-version.mk": "../../package-version.mk",
                    "package/example/VERSION": "../../VERSION",
                },
            )
            version = update_source_lock.read_makefile_version(
                str(root), commit, "package/example"
            )
            self.assertEqual(version, "2.7.1")

    def test_root_level_package_version_include_is_supported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            root.mkdir()
            makefile = (FIXTURES / "include-package-version/Makefile").read_text().replace(
                "include $(PKG_MAKEFILE_DIR)package-version.mk",
                "include $(TOPDIR)/package-version.mk",
            )
            commit = make_git_repo(
                root,
                {
                    "package-version.mk": (
                        FIXTURES / "include-package-version/package-version.mk"
                    ).read_text(),
                    "VERSION": "2.7.1\n",
                    "package/example/Makefile": makefile,
                },
            )
            version = update_source_lock.read_makefile_version(
                str(root), commit, "package/example"
            )
            self.assertEqual(version, "2.7.1")

    def test_staging_repairs_symlinked_include_and_version(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            package = source / "package/example"
            package.mkdir(parents=True)
            (source / "package-version.mk").write_text(
                (FIXTURES / "include-package-version/package-version.mk").read_text()
            )
            (source / "VERSION").write_text("2.7.1\n")
            (package / "Makefile").write_text(
                (FIXTURES / "include-package-version/Makefile").read_text()
            )
            os.symlink("../../package-version.mk", package / "package-version.mk")
            os.symlink("../../VERSION", package / "VERSION")

            sdk_package = Path(directory) / "sdk/package/example"
            sdk_package.mkdir(parents=True)
            version = update_source_lock.staged_source_version(
                source, "package/example", Path(directory) / "sdk", sdk_package, "example"
            )
            self.assertEqual(version, "2.7.1")
            self.assertFalse((sdk_package / "package-version.mk").is_symlink())
            self.assertEqual((sdk_package / "VERSION").read_text(), "2.7.1\n")

    def test_update_error_includes_package_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            root.mkdir()
            commit = make_git_repo(root, {"Makefile": (FIXTURES / "missing/Makefile").read_text()})
            lock = {
                "schemaVersion": 1,
                "packages": {
                    "broken-pkg": {
                        "repository": "https://github.com/example/broken-pkg.git",
                        "path": ".",
                        "ref": "0" * 40,
                        "packageVersion": "0.0.0",
                        "state": "locked",
                    }
                },
            }
            support = {
                "broken-pkg": {"repository": "https://github.com/example/broken-pkg.git",
                               "path": "."}
            }

            def version_reader(repository, ref, path):
                return update_source_lock.read_makefile_version(str(root), ref, path)

            with self.assertRaises(update_source_lock.VersionResolutionError) as caught:
                update_source_lock.update(
                    lock,
                    release_api=lambda slug: [
                        {"tag_name": "v1.0.0", "draft": False, "prerelease": False, "id": 1}
                    ],
                    tag_resolver=lambda repository, tag: commit,
                    version_reader=version_reader,
                    support_packages=support,
                )
            message = str(caught.exception)
            for token in (
                "package=broken-pkg", "repository=", f"ref={commit}", "path=.",
                "inline PKG_VERSION", "PKG_SOURCE_VERSION",
            ):
                self.assertIn(token, message)


if __name__ == "__main__":
    unittest.main()
