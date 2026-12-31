#!/usr/bin/env python3
"""Generate the package × OpenWrt × package-architecture build matrix."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUPPORT = ROOT / "metadata/mainstream-support.json"
SOURCE_LOCK = ROOT / "metadata/source-lock.json"
sys.path.insert(0, str(ROOT / "scripts"))
from validate_mainstream_support import arch_covers_release, covers_release, validate_shared_package_locks
from package_versions import effective_package_version


def declared_identity(package: dict) -> tuple[str, object]:
    """Return the expected (repository, path) declared by the support matrix.

    The support matrix is the single package inventory, so adding a package
    never requires editing this script: its entry declares where the source
    comes from and the lock is validated against it.
    """
    repository = str(package.get("repository", "")).removesuffix(".git")
    return repository, package.get("path")


def load_matrix() -> dict:
    return json.loads(SUPPORT.read_text(encoding="utf-8"))


def pending_source_locks(data: dict | None = None) -> list[tuple[str, str]]:
    data = data or load_matrix()
    lock = json.loads(SOURCE_LOCK.read_text(encoding="utf-8"))
    if lock.get("schemaVersion") != 1:
        raise ValueError("unsupported source lock schema")
    package_locks = lock.get("packages", {})
    all_packages = set(data["packages"])
    pending = []
    for package_name in sorted(all_packages):
        if package_name == "rill-runtime":
            artifact_lock = lock.get("rillRuntime", {})
            values = (artifact_lock.get("releaseTag"), artifact_lock.get("releaseId"),
                     artifact_lock.get("qualificationSha256"), artifact_lock.get("sha256SumsSha256"),
                     artifact_lock.get("packageCommit"))
            valid_release_lock = (
                artifact_lock.get("state") == "locked"
                and isinstance(values[0], str) and re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+-r[0-9]+", values[0])
                and (isinstance(values[1], int) or (isinstance(values[1], str) and values[1].isdigit()))
                and isinstance(values[2], str) and re.fullmatch(r"[0-9a-f]{64}", values[2])
                and isinstance(values[3], str) and re.fullmatch(r"[0-9a-f]{64}", values[3])
                and isinstance(values[4], str) and re.fullmatch(r"[0-9a-f]{40}", values[4])
            )
            if not valid_release_lock:
                pending.append((package_name, artifact_lock.get("reason", "incomplete immutable Rill release lock")))
            continue
        package_lock = package_locks.get(package_name, {})
        ref = package_lock.get("ref")
        expected_repository, expected_path = declared_identity(data["packages"][package_name])
        if not expected_repository or not isinstance(expected_path, str) or not expected_path:
            pending.append((package_name, "support matrix entry must declare repository and path"))
            continue
        package_version = package_lock.get("packageVersion")
        repository = str(package_lock.get("repository", "")).removesuffix(".git")
        source_path = package_lock.get("path")
        if (
            package_lock.get("state") != "locked"
            or not isinstance(ref, str)
            or not re.fullmatch(r"[0-9a-f]{40}", ref)
            or repository != expected_repository
            or not isinstance(source_path, str)
            or not source_path
            or source_path != expected_path
            or not isinstance(package_version, str)
            or not package_version
            or (isinstance(source_path, str) and source_path != "." and (source_path.startswith("/") or ".." in Path(source_path).parts))
        ):
            pending.append((package_name, package_lock.get("reason", "source ref is not a full immutable commit SHA")))
    if all(name in data["packages"] for name in ("luci-app-cloudflare-ip", "cloudflare-ip-mark-exec")):
        validate_shared_package_locks(package_locks)
    rill_lock = lock.get("rillRuntime", {})
    manager_lock = package_locks.get("rill-runtime-manager", {})
    if (
        rill_lock.get("state") == "locked"
        and manager_lock.get("state") == "locked"
        and rill_lock.get("packageCommit") != manager_lock.get("ref")
    ):
        pending.append(("rill-runtime-manager", "manager package source must be the exact same Rill commit qualified by the Stable Runtime release"))
    rill_repository = str(rill_lock.get("repository", "")).removesuffix(".git")
    manager_repository = str(manager_lock.get("repository", "")).removesuffix(".git")
    if rill_lock.get("state") == "locked" and rill_repository != "https://github.com/hello-yunshu/rill-openwrt-packages":
        pending.append(("rill-runtime", "qualified Stable Runtime release must come from the Rill repository"))
    if manager_lock.get("state") == "locked" and (
        manager_repository != rill_repository
        or manager_lock.get("path") != "package/rill-runtime-manager"
    ):
        pending.append(("rill-runtime-manager", "manager source must come from the locked Rill repository package path"))
    return pending


def cache_fingerprint(
    source_lock: dict,
    package: dict,
    release: dict,
    arch: dict,
    rill_source_commit: str = "",
    rill_runtime_lock: dict | None = None,
) -> str:
    """Return the per-build-cell fingerprint used in the package cache key.

    The fingerprint covers only the inputs that define this cell: the
    package's own source-lock entry, its support-matrix declaration, the
    release and architecture rows it builds against, and (for packages that
    link the Rill runtime) the Rill commit/runtime lock it depends on.
    Folding the entire metadata/source-lock.json or mainstream-support.json
    into every cache key invalidated every package whenever any unrelated
    package was bumped, which forced a full matrix rebuild.
    """
    payload = {
        "schema": 1,
        "packageLock": source_lock,
        "package": package,
        "release": release,
        "architecture": arch,
        "rillSourceCommit": rill_source_commit,
        "rillRuntimeLock": rill_runtime_lock if rill_source_commit else None,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def expected_version(source_version: str, package: dict, release: dict) -> str:
    version = effective_package_version(source_version, package) if package.get("localRevision") else source_version
    if package.get("kernelModule"):
        kernel_version = release.get("kernelVersion")
        if not isinstance(kernel_version, str) or not kernel_version:
            raise ValueError(f"{package.get('name', 'kernel package')}: release {release['version']} lacks kernelVersion")
        return f"{kernel_version}.{version}"
    return version


def generate(scope: str = "all-required", packages_filter: set[str] | None = None) -> list[dict]:
    data = load_matrix()
    lock = json.loads(SOURCE_LOCK.read_text(encoding="utf-8"))
    package_locks = lock.get("packages", {})
    pending = pending_source_locks(data)
    all_packages = set(data["packages"])
    if scope not in ("all-required", "available-only"):
        raise ValueError(f"unknown build scope: {scope}")
    if scope == "all-required" and pending:
        raise ValueError("required source locks are pending:\n" + "\n".join(f"- {name}: {reason}" for name, reason in pending))
    available = all_packages - {name for name, _ in pending}
    rows = []
    for package_name, package in data["packages"].items():
        if package_name not in available:
            continue
        if packages_filter is not None and package_name not in packages_filter:
            continue
        allowed_arches = set(package["architectures"])
        for release in data["releases"]:
            # releaseSeries 是包的发布范围声明。assemble_feed.py 已按它裁剪
            # 完整性校验，这里必须同样裁剪，否则会为一个根本不发布的版本
            # 生成构建行——两者不一致时 CI 会编出没人要的包，且在目标版本上
            # 缺工具链（例如 Go 版本不足）时整条流水线失败。
            if not covers_release(package, release["version"]):
                continue
            for arch in data["architectures"]:
                package_arch = arch["packageArch"]
                if package_arch not in allowed_arches:
                    continue
                if not arch_covers_release(arch, release["version"]):
                    continue
                target = arch["targets"][0]
                source_lock = lock.get("rillRuntime", {}) if package_name == "rill-runtime" else package_locks[package_name]
                source_version = source_lock.get("packageVersion", "")
                local_revision = package.get("localRevision", "")
                local_mode = package.get("localRevisionMode", "version") if local_revision else ""
                local_version = (
                    effective_package_version(source_version, package)
                    if local_revision
                    else ""
                )
                package_release = source_lock.get("packageRelease", "") if local_mode == "release" else ""
                if local_mode == "release" and (
                    not isinstance(package_release, str)
                    or not re.fullmatch(r"[0-9]+", package_release)
                ):
                    raise ValueError(
                        f"{package_name}: release-mode local revision requires a numeric "
                        "packageRelease in source-lock.json"
                    )
                language_package = package.get("languagePackage") or {}
                # The lock carries the version derived from the immutable
                # source commit (luci findrev / PKG_RELEASE rules); fall back
                # to the support metadata declaration for older locks.
                language_version = (
                    source_lock.get("languagePackageVersion")
                    or language_package.get("version", "")
                )
                rill_source_commit = (
                    package_locks["rill-runtime-manager"].get("ref", "")
                    if package_name in {"luci-app-cloudflare-ip", "luci-app-performance-manager-all"}
                    else ""
                )
                rows.append({
                    "package": package_name,
                    "buildMode": (
                        "qualified-release-artifact"
                        if package_name == "rill-runtime"
                        else "sdk-package-build"
                    ),
                    "repository": source_lock.get("repository", ""),
                    "sourcePath": source_lock.get("path", ""),
                    "sourceRef": source_lock.get("ref") or source_lock.get("releaseTag"),
                    "sourcePackageVersion": source_version,
                    "localRevision": local_revision,
                    "localRevisionMode": local_mode,
                    "localVersion": local_version,
                    "packageRelease": package_release,
                    "expectedPackageVersion": expected_version(source_version, package, release),
                    "kernelModule": bool(package.get("kernelModule")),
                    "kernelVersion": release.get("kernelVersion", ""),
                    # LuCI recipes without PKG_VERSION derive it from git history.
                    # The derived value is pinned in source-lock.json and passed
                    # as a make override so the build does not depend on a .git tree.
                    "sourceVersionOverride": (
                        source_version if package.get("versionSource") == "luci-findrev" else ""
                    ),
                    "poVersionOverride": language_version,
                    "languagePackageName": language_package.get("name", ""),
                    "languagePackageVersion": language_version,
                    "luciLangZhHans": bool(package.get("luciZhHans") or language_package),
                    "sourceRoot": package.get("sourceRoot", ""),
                    "sourceRootVariable": package.get("sourceRootVariable", ""),
                    "rustToolchain": bool(package.get("rustToolchain")),
                    "sdkImage": release.get("sdkImage") or f"ghcr.io/openwrt/sdk:{target['sdkPrefix']}-v{release['version']}",
                    "sdkSwap": bool(release.get("sdkSwap")),
                    "rillSourceCommit": rill_source_commit,
                    "cacheFingerprint": cache_fingerprint(
                        source_lock, package, release, arch,
                        rill_source_commit, lock.get("rillRuntime", {}),
                    ),
                    "openwrtVersion": release["version"],
                    "packageFormat": release["packageFormat"],
                    "packageManager": release["packageManager"],
                    "packageArch": package_arch,
                    "rustTarget": arch.get("rustTarget"),
                    "target": target["target"],
                    "subtarget": target["subtarget"],
                    "sdkPrefix": target["sdkPrefix"],
                    "sdkTag": f"{target['sdkPrefix']}-v{release['version']}",
                })
    return rows


def index_matrix(scope: str = "all-required", packages_filter: set[str] | None = None) -> list[dict]:
    rows = generate(scope, packages_filter)
    pairs = {(row["openwrtVersion"], row["packageArch"]) for row in rows}
    data = load_matrix()
    result = []
    for release in data["releases"]:
        for arch in data["architectures"]:
            if (release["version"], arch["packageArch"]) not in pairs:
                continue
            result.append({
                "openwrtVersion": release["version"],
                "packageFormat": release["packageFormat"],
                "packageArch": arch["packageArch"],
                "sdkTag": f"x86_64-v{release['version']}",
                "sdkImage": release.get("sdkImage") or f"ghcr.io/openwrt/sdk:x86_64-v{release['version']}",
                "sdkSwap": bool(release.get("sdkSwap")),
            })
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--github-output", help="append a GitHub Actions matrix output to this file")
    parser.add_argument("--scope", choices=("all-required", "available-only"), default="all-required")
    parser.add_argument("--counts", action="store_true", help="print the matrix row count instead of JSON")
    parser.add_argument("--show-pending", action="store_true", help="report the complete proposed matrix and pending locks without building")
    parser.add_argument("--packages", default="", help="optional comma-separated package filter for a targeted verification run")
    args = parser.parse_args()
    packages_filter = {name.strip() for name in args.packages.split(",") if name.strip()} or None
    if packages_filter and "luci-app-cloudflare-ip" in packages_filter:
        # Mark is a default hard dependency of CFI; a targeted verification
        # build must include the matching Mark cell as a dependency closure.
        packages_filter.add("cloudflare-ip-mark-exec")
    if packages_filter is not None:
        unknown = packages_filter - set(load_matrix()["packages"])
        if unknown:
            parser.error(f"unknown package(s): {', '.join(sorted(unknown))}")
    if args.show_pending:
        data = load_matrix()
        all_rows = 0
        for package in data["packages"].values():
            for release in data["releases"]:
                if not covers_release(package, release["version"]):
                    continue
                all_rows += sum(
                    1 for arch in data["architectures"]
                    if arch["packageArch"] in package["architectures"]
                    and arch_covers_release(arch, release["version"])
                )
        locked_rows = len(generate("available-only"))
        print(json.dumps({
            "proposedBuildRows": all_rows,
            "lockedBuildRows": locked_rows,
            "pendingSourceLocks": [{"package": package, "reason": reason} for package, reason in pending_source_locks(data)],
        }, indent=2))
        return 0
    rows = generate(args.scope, packages_filter)
    if args.github_output:
        with Path(args.github_output).open("a", encoding="utf-8") as output:
            runtime_rows = [row for row in rows if row["package"] == "rill-runtime"]
            build_rows = [row for row in rows if row["buildMode"] == "sdk-package-build"]
            output.write("matrix=" + json.dumps({"include": build_rows}, separators=(",", ":")) + "\n")
            output.write("runtime_matrix=" + json.dumps({"include": runtime_rows}, separators=(",", ":")) + "\n")
            output.write("runtime_count=" + str(len(runtime_rows)) + "\n")
            output.write("index_matrix=" + json.dumps({"include": index_matrix(args.scope, packages_filter)}, separators=(",", ":")) + "\n")
            output.write("packages=" + ",".join(sorted({row["package"] for row in rows})) + "\n")
    if args.counts:
        print(len(rows))
    elif not args.github_output:
        json.dump({"include": rows}, sys.stdout, separators=(",", ":"))
        sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
