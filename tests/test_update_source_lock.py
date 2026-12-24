from __future__ import annotations

import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/update_source_lock.py"
SPEC = importlib.util.spec_from_file_location("update_source_lock", SCRIPT)
update_source_lock = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(update_source_lock)


def commit_for(tag: str) -> str:
    return hashlib.sha1(tag.encode("utf-8")).hexdigest()


class FakeUpstream:
    """Deterministic stand-in for the GitHub release, git, and download calls."""

    standard_tag = "v2.0.0"
    standard_version = "2.0.0"
    manager_version = "1.0.0"
    rill_tag = "v1.5.6-r8"
    rill_release_id = 453531268
    qualification_sha = "1" * 64
    sums_sha = "2" * 64

    def __init__(self):
        self.rill_commit = commit_for(self.rill_tag)
        self.resolved_tags = []
        self.qualification = {
            "schemaVersion": 4,
            "qualificationState": "automated-qualification",
            "releaseEligible": True,
            "packageCommit": self.rill_commit,
            "package": {"name": "rill-runtime", "version": "1.5.6", "release": "8"},
        }

    def releases(self, slug):
        if slug == update_source_lock.RILL_SLUG:
            return [
                {"tag_name": "v9.9.9-r1", "draft": False, "prerelease": True, "id": 9},
                {"tag_name": self.rill_tag, "draft": False, "prerelease": False, "id": self.rill_release_id},
            ]
        return [
            {"tag_name": "v9.9.9", "draft": False, "prerelease": True, "id": 1},
            {"tag_name": "v9.9.8", "draft": True, "prerelease": False, "id": 2},
            {"tag_name": self.standard_tag, "draft": False, "prerelease": False, "id": 3},
        ]

    def resolve(self, repository, tag):
        self.resolved_tags.append(tag)
        if tag == self.rill_tag:
            return self.rill_commit
        return commit_for(tag)

    def read_version(self, repository, commit, path):
        return update_source_lock.VersionResolution(
            version=self.manager_version if path == "package/rill-runtime-manager" else self.standard_version,
            release="1",
        )

    def download(self, repository_url, tag, directory):
        return {
            "qualificationSha256": self.qualification_sha,
            "sha256SumsSha256": self.sums_sha,
            "qualification": self.qualification,
        }


class MatchingLockUpstream:
    """Fake upstream whose answers reproduce a pre-refreshed lock exactly."""

    def __init__(self, lock, support):
        self.packages = lock["packages"]
        self.support = support
        self.rill = lock.get("rillRuntime")
        self.stable_tag = "v1.0.0"
        self.head_sha = "a" * 40
        self.path_commits = {}

    def releases(self, slug):
        if slug == update_source_lock.RILL_SLUG:
            return [
                {"tag_name": "v9.9.9-r1", "draft": False, "prerelease": True, "id": 1},
                {"tag_name": self.rill["releaseTag"], "draft": False, "prerelease": False,
                 "id": self.rill["releaseId"]},
            ]
        return [{"tag_name": self.stable_tag, "draft": False, "prerelease": False, "id": 2}]

    def resolve(self, repository, tag):
        for entry in self.packages.values():
            if entry["repository"] == repository:
                return entry["ref"]
        raise AssertionError(f"unexpected repository: {repository}")

    def head(self, repository):
        return "master", self.head_sha

    def path_commit(self, repository, ref, path):
        return self.path_commits[path]

    def read_version(self, repository, commit, path):
        for entry in self.packages.values():
            if entry["ref"] == commit and entry.get("path") == path:
                return update_source_lock.VersionResolution(
                    version=entry["packageVersion"],
                    release=entry.get("packageRelease"),
                )
        raise AssertionError(f"unexpected package source: {commit} {path}")

    def download(self, repository_url, tag, directory):
        release = self.rill["releaseTag"].rsplit("-r", 1)[1]
        return {
            "qualificationSha256": self.rill["qualificationSha256"],
            "sha256SumsSha256": self.rill["sha256SumsSha256"],
            "qualification": {
                "schemaVersion": 4,
                "qualificationState": "automated-qualification",
                "releaseEligible": True,
                "packageCommit": self.rill["packageCommit"],
                "package": {
                    "name": "rill-runtime",
                    "version": self.rill["packageVersion"],
                    "release": release,
                },
            },
        }


def apply_update(lock, upstream, support_packages=None, support_path=None,
                 support_releases=None):
    kwargs = {
        "release_api": upstream.releases,
        "tag_resolver": upstream.resolve,
        "version_reader": upstream.read_version,
        "rill_downloader": upstream.download,
    }
    if support_packages is not None:
        kwargs["support_packages"] = support_packages
    if support_path is not None:
        kwargs["support_path"] = support_path
    if support_releases is not None:
        kwargs["support_releases"] = support_releases
    if hasattr(upstream, "head"):
        kwargs["head_resolver"] = upstream.head
    if hasattr(upstream, "path_commit"):
        kwargs["path_commit_resolver"] = upstream.path_commit
    return update_source_lock.update(lock, **kwargs)


class UpdateSourceLockTests(unittest.TestCase):
    def test_sdk_stages_primary_and_dependency_versions_separately(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app = root / "app"
            rill = root / "rill"
            sdk = root / "sdk"
            runtime = rill / "package/rill-runtime"
            manager = rill / "package/rill-runtime-manager"
            for path in (app, runtime, manager):
                path.mkdir(parents=True)
                (path / "Makefile").write_text('PKG_VERSION:=$(shell cat "$(VERSION_FILE)")\n')
            (app / "VERSION").write_text("2.1.0\n")
            (rill / "VERSION").write_text("1.5.6\n")
            (manager / "VERSION").write_text("1.0.0\n")
            expected = {"app": "2.1.0", "rill-runtime": "1.5.6", "rill-runtime-manager": "1.0.0"}
            for package in expected:
                (sdk / "package" / package).mkdir(parents=True)
            for source, path, package, global_root in (
                (app, ".", "app", sdk),
                (rill, "package/rill-runtime", "rill-runtime", None),
                (rill, "package/rill-runtime-manager", "rill-runtime-manager", None),
            ):
                sdk_package = sdk / "package" / package
                self.assertEqual(update_source_lock.staged_source_version(source, path, global_root, sdk_package),
                                 expected[package])
                self.assertEqual((sdk_package / "VERSION").read_text().strip(), expected[package])
            self.assertEqual((sdk / "VERSION").read_text(), "2.1.0\n")
            self.assertEqual((sdk / "package/VERSION").read_text(), "2.1.0\n")

    def test_latest_stable_release_ignores_draft_and_prerelease(self):
        upstream = FakeUpstream()
        lock = {
            "schemaVersion": 1,
            "packages": {
                "luci-app-nginx-manager": {
                    "repository": "https://github.com/hello-yunshu/luci-app-nginx-manager.git",
                    "path": ".",
                    "ref": "0" * 40,
                    "packageVersion": "0.0.0",
                    "state": "locked",
                }
            },
        }
        changes = apply_update(
            lock, upstream, support_packages={"luci-app-nginx-manager": {}}
        )
        entry = lock["packages"]["luci-app-nginx-manager"]
        self.assertEqual(entry["ref"], commit_for(upstream.standard_tag))
        self.assertEqual(entry["packageVersion"], upstream.standard_version)
        self.assertEqual(entry["state"], "locked")
        self.assertNotIn("v9.9.9", upstream.resolved_tags)
        self.assertNotIn("v9.9.8", upstream.resolved_tags)
        self.assertTrue(changes)

    def test_rill_runtime_lock_binds_manager_and_records_evidence(self):
        upstream = FakeUpstream()
        lock = {
            "schemaVersion": 1,
            "packages": {
                "rill-runtime-manager": {
                    "repository": "https://github.com/hello-yunshu/rill-openwrt-packages.git",
                    "path": "package/rill-runtime-manager",
                    "state": "pending",
                }
            },
            "rillRuntime": {},
        }
        support = {
            "rill-runtime-manager": {"rillRuntime": "manager-only"},
            "rill-runtime": {"rillRuntime": "provider"},
        }
        apply_update(lock, upstream, support_packages=support)
        rill = lock["rillRuntime"]
        self.assertEqual(rill["repository"], update_source_lock.RILL_REPOSITORY)
        self.assertEqual(rill["packageCommit"], upstream.rill_commit)
        self.assertEqual(rill["releaseTag"], upstream.rill_tag)
        self.assertEqual(rill["releaseId"], upstream.rill_release_id)
        self.assertEqual(rill["qualificationSha256"], upstream.qualification_sha)
        self.assertEqual(rill["sha256SumsSha256"], upstream.sums_sha)
        self.assertEqual(rill["packageVersion"], "1.5.6")
        self.assertEqual(rill["channel"], "stable")
        self.assertEqual(rill["state"], "locked")
        self.assertNotIn("qualificationRunId", rill)
        self.assertNotIn("qualificationRunAttempt", rill)
        manager = lock["packages"]["rill-runtime-manager"]
        self.assertEqual(manager["ref"], rill["packageCommit"])
        self.assertEqual(manager["packageVersion"], upstream.manager_version)

    def test_no_changes_when_lock_matches_upstream(self):
        lock = {
            "schemaVersion": 1,
            "packages": {
                "luci-app-nginx-manager": {
                    "repository": "https://github.com/hello-yunshu/luci-app-nginx-manager.git",
                    "path": ".",
                    "ref": "a" * 40,
                    "packageVersion": "1.8.14",
                    "state": "locked",
                    "track": "release",
                    "tracking": "auto",
                },
                "head-package": {
                    "repository": "https://github.com/QiuSimons/OpenWrt-Add.git",
                    "path": "apps/head-package",
                    "ref": "b" * 40,
                    "packageVersion": "1.0.0",
                    "packageRelease": "2",
                    "state": "locked",
                    "track": "head",
                    "tracking": "auto",
                    "trackBranch": "master",
                },
            },
        }
        support = {
            "luci-app-nginx-manager": {
                "repository": "https://github.com/hello-yunshu/luci-app-nginx-manager.git",
                "path": ".",
            },
            "head-package": {
                "repository": "https://github.com/QiuSimons/OpenWrt-Add.git",
                "path": "apps/head-package",
                "track": "head",
            },
        }
        upstream = MatchingLockUpstream(lock, support)
        upstream.path_commits["apps/head-package"] = update_source_lock.CommitInfo(
            sha="b" * 40, timestamp=1765000000
        )
        changes = apply_update(lock, upstream, support_packages=support)
        self.assertEqual(changes, [])

    def test_head_track_follows_default_branch_path_commit(self):
        class HeadUpstream(FakeUpstream):
            def head(self, repository):
                return "master", "c" * 40

            def path_commit(self, repository, ref, path):
                self.resolved_paths.append((repository, ref, path))
                return update_source_lock.CommitInfo(
                    sha="d" * 40, timestamp=1765000000
                )

        upstream = HeadUpstream()
        upstream.resolved_paths = []
        lock = {
            "schemaVersion": 1,
            "packages": {
                "flowcone": {
                    "repository": "https://github.com/QiuSimons/OpenWrt-Add.git",
                    "path": "apps/FlowCone/openwrt/flowcone",
                    "ref": "e" * 40,
                    "packageVersion": "0.2.9",
                    "packageRelease": "1",
                    "state": "locked",
                    "track": "head",
                    "tracking": "auto",
                    "trackBranch": "master",
                }
            },
        }
        support = {
            "flowcone": {
                "repository": "https://github.com/QiuSimons/OpenWrt-Add.git",
                "path": "apps/FlowCone/openwrt/flowcone",
                "sourceRoot": "apps/FlowCone",
                "track": "head",
            }
        }
        changes = apply_update(lock, upstream, support_packages=support)
        entry = lock["packages"]["flowcone"]
        self.assertEqual(entry["ref"], "d" * 40)
        self.assertEqual(entry["track"], "head")
        self.assertEqual(entry["tracking"], "auto")
        self.assertEqual(entry["trackBranch"], "master")
        self.assertEqual(entry["trackPath"], "apps/FlowCone")
        self.assertEqual(entry["packageVersion"], upstream.standard_version)
        self.assertEqual(upstream.resolved_paths, [(
            "https://github.com/QiuSimons/OpenWrt-Add.git",
            "c" * 40,
            "apps/FlowCone",
        )])
        self.assertTrue(changes)

    def test_luci_findrev_and_language_package_versions_follow_commit(self):
        class FindrevUpstream(FakeUpstream):
            def head(self, repository):
                return "master", "c" * 40

            def path_commit(self, repository, ref, path):
                return update_source_lock.CommitInfo(
                    sha="1552e1e" + "0" * 33, timestamp=1765000000
                )

            def read_version(self, repository, commit, path):
                return update_source_lock.VersionResolution(
                    version="unused", release="5"
                )

        upstream = FindrevUpstream()
        lock = {
            "schemaVersion": 1,
            "packages": {
                "luci-app-findrev": {
                    "repository": "https://github.com/QiuSimons/OpenWrt-Add.git",
                    "path": "apps/luci-app-findrev",
                    "ref": "e" * 40,
                    "packageVersion": "old",
                    "state": "locked",
                    "track": "head",
                    "tracking": "auto",
                }
            },
        }
        support = {
            "luci-app-findrev": {
                "repository": "https://github.com/QiuSimons/OpenWrt-Add.git",
                "path": "apps/luci-app-findrev",
                "versionSource": "luci-findrev",
                "languagePackage": {
                    "name": "luci-i18n-findrev-zh-cn",
                    "version": "old",
                    "versionSource": "luci-findrev-release",
                },
                "track": "head",
            }
        }
        apply_update(lock, upstream, support_packages=support)
        entry = lock["packages"]["luci-app-findrev"]
        expected = update_source_lock.findrev_from_commit(
            "1552e1e" + "0" * 33, 1765000000
        )
        self.assertEqual(entry["packageVersion"], expected)
        self.assertEqual(entry["languagePackageVersion"], expected + "-r5")

    def test_source_lock_declares_tracking_mode_for_every_package(self):
        lock = json.loads(update_source_lock.DEFAULT_LOCK.read_text(encoding="utf-8"))
        support = json.loads(update_source_lock.DEFAULT_SUPPORT.read_text(encoding="utf-8"))
        for name, entry in lock["packages"].items():
            self.assertIn(entry.get("track"), update_source_lock.TRACKS, name)
            self.assertEqual(
                entry.get("tracking"),
                update_source_lock.tracking_mode(entry["track"]),
                name,
            )
            metadata = support["packages"][name]
            if "QiuSimons/OpenWrt-Add" in metadata.get("repository", ""):
                self.assertEqual(entry["track"], "head", name)
                self.assertEqual(entry["tracking"], "auto", name)
                self.assertEqual(entry["trackBranch"], "master", name)
            if "languagePackage" in metadata:
                self.assertIn("versionSource", metadata["languagePackage"], name)
                self.assertEqual(
                    entry.get("languagePackageVersion"),
                    metadata["languagePackage"]["version"],
                    name,
                )
        self.assertEqual(lock["rillRuntime"]["track"], "rill-release")
        self.assertEqual(lock["rillRuntime"]["tracking"], "auto")

    def test_vmlinux_btf_resolves_linux_version_from_support_release(self):
        self.assertEqual(
            update_source_lock.kernel_extra_variables(
                {"releaseVersions": ["25.12.7"]},
                [{"version": "25.12.6", "kernelVersion": "6.12.112"},
                 {"version": "25.12.7", "kernelVersion": "6.12.122"}],
            ),
            {"LINUX_VERSION": "6.12.122"},
        )

    def test_rejects_qualification_manifest_with_mismatched_release_tag(self):
        upstream = FakeUpstream()
        upstream.qualification = {
            "schemaVersion": 4,
            "qualificationState": "automated-qualification",
            "releaseEligible": True,
            "packageCommit": upstream.rill_commit,
            "package": {"name": "rill-runtime", "version": "9.9.9", "release": "1"},
        }
        lock = {"schemaVersion": 1, "packages": {}, "rillRuntime": {}}
        with self.assertRaisesRegex(ValueError, "release tag does not match"):
            apply_update(
                lock, upstream, support_packages={"rill-runtime": {"rillRuntime": "provider"}}
            )

    def test_new_support_package_is_resolved_without_a_lock_template(self):
        upstream = FakeUpstream()
        lock = {"schemaVersion": 1, "packages": {}}
        support = {
            "luci-app-brand-new": {
                "repository": "https://github.com/example/luci-app-brand-new.git",
                "path": "package/luci-app-brand-new",
            }
        }
        changes = apply_update(lock, upstream, support_packages=support)
        entry = lock["packages"]["luci-app-brand-new"]
        self.assertEqual(entry["repository"], "https://github.com/example/luci-app-brand-new.git")
        self.assertEqual(entry["path"], "package/luci-app-brand-new")
        self.assertEqual(entry["ref"], commit_for(upstream.standard_tag))
        self.assertEqual(entry["packageVersion"], upstream.standard_version)
        self.assertEqual(entry["state"], "locked")
        self.assertTrue(changes)

    def test_release_mode_records_upstream_package_release(self):
        upstream = FakeUpstream()
        lock = {"schemaVersion": 1, "packages": {}}
        support = {
            "mosdns": {
                "repository": "https://github.com/sbwml/luci-app-mosdns.git",
                "path": "mosdns",
                "localRevision": "1",
                "localRevisionMode": "release",
            }
        }
        apply_update(lock, upstream, support_packages=support)
        entry = lock["packages"]["mosdns"]
        self.assertEqual(entry["packageVersion"], upstream.standard_version)
        self.assertEqual(entry["packageRelease"], "1")

    def test_release_mode_rejects_missing_numeric_package_release(self):
        upstream = FakeUpstream()
        upstream.read_version = lambda repository, commit, path: (
            update_source_lock.VersionResolution(upstream.standard_version)
        )
        lock = {"schemaVersion": 1, "packages": {}}
        support = {
            "mosdns": {
                "repository": "https://github.com/sbwml/luci-app-mosdns.git",
                "path": "mosdns",
                "localRevision": "1",
                "localRevisionMode": "release",
            }
        }
        with self.assertRaisesRegex(ValueError, "cannot resolve numeric PKG_RELEASE"):
            apply_update(lock, upstream, support_packages=support)

    def test_support_matrix_pinned_track_never_touches_upstream_releases(self):
        class NoContactUpstream:
            def releases(self, slug):
                raise AssertionError("pinned package must not list upstream releases")

            def resolve(self, repository, tag):
                raise AssertionError("pinned package must not resolve tags")

            def read_version(self, repository, commit, path):
                raise AssertionError("pinned package must not read upstream versions")

            def download(self, repository_url, tag, directory):
                raise AssertionError("pinned package must not download Rill evidence")

        lock = {
            "schemaVersion": 1,
            "packages": {
                "nginx-quic": {
                    "repository": "https://github.com/hello-yunshu/yun-openwrt-packages.git",
                    "path": "local-packages/nginx-quic",
                    "ref": "1" * 40,
                    "packageVersion": "1.30.7",
                    "state": "locked",
                    "track": "pinned",
                    "tracking": "frozen",
                }
            },
        }
        changes = apply_update(
            lock,
            NoContactUpstream(),
            support_packages={"nginx-quic": {"track": "pinned"}},
        )
        self.assertEqual(changes, [])
        self.assertEqual(lock["packages"]["nginx-quic"]["ref"], "1" * 40)

    def test_rejects_source_identity_drift_between_support_and_lock(self):
        upstream = FakeUpstream()
        lock = {
            "schemaVersion": 1,
            "packages": {
                "luci-app-drift": {
                    "repository": "https://github.com/hello-yunshu/luci-app-drift.git",
                    "path": "package/luci-app-drift",
                    "state": "pending",
                }
            },
        }
        support = {
            "luci-app-drift": {
                "repository": "https://github.com/someone-else/luci-app-drift.git",
                "path": "package/luci-app-drift",
            }
        }
        with self.assertRaisesRegex(ValueError, "disagrees between the support matrix"):
            apply_update(lock, upstream, support_packages=support)

    def test_support_package_missing_from_lock_fails_closed(self):
        upstream = FakeUpstream()
        lock = {"schemaVersion": 1, "packages": {}}
        with self.assertRaisesRegex(ValueError, "luci-app-unlocked is missing"):
            apply_update(lock, upstream, support_packages={"luci-app-unlocked": {}})


class SharedSourcePackageLockTests(unittest.TestCase):
    def test_rejects_mismatched_cfi_and_mark_versions_during_refresh(self):
        support = {
            "luci-app-cloudflare-ip": {
                "repository": "https://github.com/hello-yunshu/luci-app-cloudflare-ip.git",
                "path": "package/luci-app-cloudflare-ip",
            },
            "cloudflare-ip-mark-exec": {
                "repository": "https://github.com/hello-yunshu/luci-app-cloudflare-ip.git",
                "path": "package/cloudflare-ip-mark",
            },
        }
        lock = {"packages": {
            "luci-app-cloudflare-ip": dict(support["luci-app-cloudflare-ip"]),
            "cloudflare-ip-mark-exec": dict(support["cloudflare-ip-mark-exec"]),
        }}
        upstream = FakeUpstream()
        upstream.standard_version = "3.2.1"
        original_read = upstream.read_version

        def read_version(repository, ref, path, **kwargs):
            if path == "package/cloudflare-ip-mark":
                return "9.9.9"
            return original_read(repository, ref, path, **kwargs)

        upstream.read_version = read_version
        with self.assertRaisesRegex(ValueError, "same packageVersion"):
            apply_update(lock, upstream, support_packages=support)

    def test_render_src_lock_lists_every_locked_package(self):
        lock = json.loads((update_source_lock.ROOT / "metadata/source-lock.json").read_text())
        rendered = update_source_lock.render_src_lock(lock)
        for name in lock["packages"]:
            self.assertIn(f"{name} git ", rendered)
        cfi_line = next(line for line in rendered.splitlines()
                        if line.startswith("luci-app-cloudflare-ip "))
        mark_line = next(line for line in rendered.splitlines()
                         if line.startswith("cloudflare-ip-mark-exec "))
        self.assertEqual(cfi_line.split()[3:], mark_line.split()[3:])


if __name__ == "__main__":
    unittest.main()
