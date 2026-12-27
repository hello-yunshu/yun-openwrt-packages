#!/usr/bin/env python3
"""Validate the user-facing OpenWrt release/architecture support inventory."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "metadata/mainstream-support.json"
GITHUB_REPOSITORY = re.compile(r"^https://github\.com/[^/]+/[^/]+?(?:\.git)?$")
QUALIFICATION_LEVELS = {"build-install-qualified", "device-runtime-qualified"}
BASE_EVIDENCE = (
    "sourceCommit", "buildRun", "buildEvidence", "signatureEvidence",
    "dependencyEvidence", "installEvidence", "upgradeEvidence",
)


def validate_qualified_evidence(row: dict, level: str, label: str) -> None:
    evidence = row.get("evidence")
    required = BASE_EVIDENCE + (("runtimeEvidence",) if level == "device-runtime-qualified" else ())
    if not isinstance(evidence, dict) or not all(evidence.get(key) for key in required):
        raise ValueError(f"{label} claims {level} without required evidence")
    if level == "build-install-qualified" and evidence.get("runtimeEvidence"):
        raise ValueError(f"{label} has device Runtime evidence but is labeled only build-install-qualified")


def release_series(version: str) -> str:
    return ".".join(str(version).split(".")[:2])


def covers_release(package: dict, release_version: str) -> bool:
    """Whether a package is published for an OpenWrt release.

    A package may restrict itself to some release series: nginx-quic pins both
    its nginx version and its cross-compile patch set to the feed branch of one
    release line, so it is not built (and not qualified) for the others.
    """
    release_versions = package.get("releaseVersions")
    if release_versions is not None:
        return release_version in release_versions
    declared = package.get("releaseSeries")
    return not declared or release_series(release_version) in declared


def arch_covers_release(arch: dict, release_version: str) -> bool:
    """Whether a package architecture is published for an OpenWrt release.

    Newer architectures may be scoped to a release series (for example only
    25.12 while 24.10 is already past its maintenance window).
    """
    declared = arch.get("releaseSeries")
    return not declared or release_series(release_version) in declared


SHARED_SOURCE_PACKAGES = ("luci-app-cloudflare-ip", "cloudflare-ip-mark-exec")
REQUIRED_SHARED_ARCHITECTURES = {
    "x86_64",
    "aarch64_generic",
    "aarch64_cortex-a53",
    "aarch64_cortex-a72",
    "aarch64_cortex-a76",
    "arm_cortex-a7_neon-vfpv4",
    "mipsel_24kc",
    "arm_cortex-a15_neon-vfpv4",
    "arm_cortex-a9",
    "arm_cortex-a9_vfpv3-d16",
    "mips_24kc",
}
ARCHITECTURE_TIERS = {"full", "light"}


def normalize_repository(value: object) -> str:
    return str(value or "").removesuffix(".git").rstrip("/")


def validate_cfi_mark_support(data: dict) -> None:
    packages = data.get("packages", {})
    if not all(name in packages for name in SHARED_SOURCE_PACKAGES):
        return
    cfi = packages["luci-app-cloudflare-ip"]
    mark = packages["cloudflare-ip-mark-exec"]
    if normalize_repository(cfi.get("repository")) != normalize_repository(mark.get("repository")):
        raise ValueError("CFI and Mark must use the same source repository")
    if cfi.get("packageArch") != "all":
        raise ValueError("CFI main package must remain architecture-independent (packageArch=all)")
    if mark.get("packageArch") != "architecture-specific":
        raise ValueError("Mark package must be architecture-specific")
    if cfi.get("path") != "package/luci-app-cloudflare-ip":
        raise ValueError("CFI package path must be package/luci-app-cloudflare-ip")
    if mark.get("path") != "package/cloudflare-ip-mark":
        raise ValueError("Mark package path must be package/cloudflare-ip-mark")
    if set(cfi.get("architectures", [])) != REQUIRED_SHARED_ARCHITECTURES:
        raise ValueError("CFI architecture set differs from the reviewed mainstream matrix")
    if len(cfi.get("architectures", [])) != len(set(cfi.get("architectures", []))):
        raise ValueError("CFI architecture list contains duplicates")
    if set(mark.get("architectures", [])) != set(cfi.get("architectures", [])):
        raise ValueError("Mark architectures must match the CFI support matrix")
    if len(mark.get("architectures", [])) != len(set(mark.get("architectures", []))):
        raise ValueError("Mark architecture list contains duplicates")
    cfi_releases = cfi.get("releaseVersions")
    mark_releases = mark.get("releaseVersions")
    if not isinstance(cfi_releases, list) or not cfi_releases:
        raise ValueError("CFI must declare the releases it is published for")
    if list(mark_releases or []) != list(cfi_releases):
        raise ValueError("Mark releaseVersions must match the CFI support matrix")
    if len(cfi_releases) != len(set(cfi_releases)):
        raise ValueError("CFI releaseVersions contains duplicates")
    release_inventory = {item.get("version") for item in data.get("releases", [])}
    if not set(cfi_releases) <= release_inventory:
        raise ValueError("CFI releaseVersions references a release outside the inventory")
    for series in {release_series(version) for version in release_inventory}:
        if not any(release_series(version) == series for version in cfi_releases):
            raise ValueError(f"CFI/Mark releaseVersions omit supported release series {series}")


def validate_shared_package_locks(packages: dict, support_packages: dict | None = None) -> None:
    entries = {}
    for name in SHARED_SOURCE_PACKAGES:
        entry = packages.get(name)
        if not isinstance(entry, dict):
            raise ValueError(f"{name} is missing from metadata/source-lock.json")
        entries[name] = entry
    cfi = entries["luci-app-cloudflare-ip"]
    mark = entries["cloudflare-ip-mark-exec"]
    if normalize_repository(cfi.get("repository")) != normalize_repository(mark.get("repository")):
        raise ValueError("CFI and Mark source-lock repositories differ")
    if not isinstance(cfi.get("ref"), str) or not re.fullmatch(r"[0-9a-f]{40}", cfi.get("ref", "")):
        raise ValueError("CFI/Mark source-lock ref must be a full commit SHA")
    if cfi.get("ref") != mark.get("ref"):
        raise ValueError(
            f"CFI and Mark must lock the same upstream ref: {cfi.get('ref')} != {mark.get('ref')}"
        )
    for name, entry in entries.items():
        if not isinstance(entry.get("packageVersion"), str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", entry.get("packageVersion", "")):
            raise ValueError(f"{name} source-lock packageVersion is not a semantic version")
    if cfi.get("packageVersion") != mark.get("packageVersion"):
        raise ValueError(
            f"CFI and Mark must lock the same packageVersion: "
            f"{cfi.get('packageVersion')} != {mark.get('packageVersion')}"
        )
    if support_packages:
        for name in SHARED_SOURCE_PACKAGES:
            support = support_packages.get(name, {})
            if normalize_repository(support.get("repository")) != normalize_repository(entries[name].get("repository")):
                raise ValueError(f"{name} source-lock repository disagrees with the support inventory")


def validate(data: dict | None = None, lock: dict | None = None) -> dict:
    if data is None:
        data = json.loads(MATRIX.read_text(encoding="utf-8"))
    if data.get("schemaVersion") != 1:
        raise ValueError("unsupported mainstream support schema")
    releases = {}
    for item in data.get("releases", []):
        version = item.get("version")
        package_format = item.get("packageFormat")
        if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
            raise ValueError(f"invalid OpenWrt release version: {version!r}")
        if version in releases:
            raise ValueError(f"duplicate OpenWrt release: {version}")
        series = tuple(int(part) for part in version.split(".")[:2])
        expected_format = "ipk" if series <= (24, 10) else "apk"
        if package_format != expected_format:
            raise ValueError(f"release/package-format mismatch for {version}: {package_format!r}")
        releases[version] = package_format
    if not releases or not any(version.startswith("24.10.") for version in releases) or not any(version.startswith("25.12.") for version in releases):
        raise ValueError(f"release inventory lacks required supported series: {sorted(releases)!r}")

    architectures = data.get("architectures", [])
    arch_names = [item.get("packageArch") for item in architectures]
    if len(arch_names) != len(set(arch_names)):
        raise ValueError("duplicate package architecture")
    if set(arch_names) != {
        "x86_64",
        "aarch64_generic",
        "aarch64_cortex-a53",
        "aarch64_cortex-a72",
        "aarch64_cortex-a76",
        "arm_cortex-a7_neon-vfpv4",
        "mipsel_24kc",
        "arm_cortex-a15_neon-vfpv4",
        "arm_cortex-a9",
        "arm_cortex-a9_vfpv3-d16",
        "mips_24kc",
    }:
        raise ValueError("mainstream architecture inventory changed without review")
    if any(not item.get("targets") for item in architectures):
        raise ValueError("architecture lacks official target/subtarget mapping")
    available_series = {release_series(version) for version in releases}
    for item in architectures:
        tier = item.get("tier")
        if tier not in ARCHITECTURE_TIERS:
            raise ValueError(f"architecture {item.get('packageArch')} must declare tier full or light")
        if tier == "full" and not item.get("rillRuntimeCandidate"):
            raise ValueError(f"full tier architecture {item.get('packageArch')} must be a Rill Runtime candidate")
        if tier == "light" and item.get("rillRuntimeCandidate"):
            raise ValueError(f"light tier architecture {item.get('packageArch')} cannot be a Rill Runtime candidate")
        release_series_declared = item.get("releaseSeries")
        if release_series_declared is not None and (
            not isinstance(release_series_declared, list)
            or not release_series_declared
            or len(set(release_series_declared)) != len(release_series_declared)
            or not set(release_series_declared) <= available_series
        ):
            raise ValueError(f"architecture {item.get('packageArch')} has an invalid releaseSeries")

    packages = data.get("packages", {})
    runtime_arches = set(packages["rill-runtime"]["architectures"])
    pm_arches = set(packages["luci-app-performance-manager-all"]["architectures"])
    manager_arches = set(packages["rill-runtime-manager"]["architectures"])
    cfi_arches = set(packages["luci-app-cloudflare-ip"]["architectures"])
    if runtime_arches != pm_arches:
        raise ValueError("PM and Rill Runtime architecture sets must match")
    if runtime_arches != {name for name, entry in zip(arch_names, architectures) if entry["rillRuntimeCandidate"]}:
        raise ValueError("Runtime candidate flags disagree with package architecture sets")
    if manager_arches != set(arch_names) or cfi_arches != set(arch_names):
        raise ValueError("CFI and Runtime Manager should include every selected feed architecture")
    validate_cfi_mark_support(data)
    for name, item in packages.items():
        if name != "rill-runtime":
            repository = item.get("repository")
            path = item.get("path")
            if not isinstance(repository, str) or not GITHUB_REPOSITORY.fullmatch(repository):
                raise ValueError(f"{name} must declare its source GitHub repository")
            if (
                not isinstance(path, str)
                or not path
                or path.startswith("/")
                or ".." in Path(path).parts
            ):
                raise ValueError(f"{name} must declare a relative source path")
        if item.get("kernelModule"):
            if not isinstance(item.get("license"), str) or not item["license"]:
                raise ValueError(f"{name} kernel module must preserve its upstream license")
        local_revision = item.get("localRevision")
        if local_revision is not None:
            # The effective version is recomputed on every upstream refresh.
            # "version" appends the revision to PKG_VERSION (5.3.4 -> 5.3.4.1)
            # and only suits packages whose source ref is independent of the
            # version. "release" preserves upstream PKG_RELEASE in the final
            # package version (5.3.4.1-r15) when the source URL embeds PKG_VERSION.
            if not isinstance(local_revision, str) or not re.fullmatch(r"[1-9][0-9]*", local_revision):
                raise ValueError(f"{name} localRevision must be a positive integer string")
            mode = item.get("localRevisionMode", "version")
            if mode not in ("version", "release"):
                raise ValueError(f"{name} localRevisionMode must be version or release")
        for retired in ("localRelease", "localVersion"):
            if retired in item:
                raise ValueError(f"{name} {retired} is retired; declare localRevision instead")
        package_level = item.get("qualificationState", "pending")
        if package_level == "qualified":
            raise ValueError(f"{name} uses ambiguous qualificationState='qualified'; use an explicit qualification level")
        if package_level in QUALIFICATION_LEVELS:
            adapter = {"evidence": item.get("qualificationEvidence")}
            validate_qualified_evidence(adapter, package_level, name)

    # The package/release/architecture Cartesian matrix is the qualification
    # record, not a claim inferred from merely having an index directory.
    arch_by_name = {item["packageArch"]: item for item in architectures}
    release_by_name = {item["version"]: item for item in data["releases"]}
    matrix = data.get("qualificationMatrix", [])
    expected_keys = {
        (package_name, release["version"], arch_name)
        for package_name, package in packages.items()
        for release in data["releases"]
        for arch_name in arch_names
        if arch_covers_release(arch_by_name[arch_name], release["version"])
    }
    actual_keys = [
        (row.get("package"), row.get("openwrtVersion"), row.get("packageArch"))
        for row in matrix
    ]
    if len(actual_keys) != len(set(actual_keys)):
        raise ValueError("duplicate package/release/architecture qualification row")
    extra = sorted(set(actual_keys) - expected_keys)
    if extra:
        raise ValueError(f"qualification matrix rows are outside the declared inventory: {extra}")
    checks_required = ("build", "dependencyResolution", "signature", "cleanInstall", "upgrade", "runtime")
    for row in matrix:
        package = packages[row["package"]]
        release = release_by_name[row["openwrtVersion"]]
        arch = arch_by_name[row["packageArch"]]
        target = arch["targets"][0]
        if row.get("packageFormat") != release["packageFormat"]:
            raise ValueError(f"wrong package format in matrix row: {row}")
        if row.get("target") != target["target"] or row.get("subtarget") != target["subtarget"]:
            raise ValueError(f"wrong target identity in matrix row: {row}")
        supports_arch = (
            row["packageArch"] in package["architectures"]
            and arch_covers_release(arch, row["openwrtVersion"])
        )
        status = row.get("status")
        allowed_statuses = {"pending", "unsupported", *QUALIFICATION_LEVELS}
        if status not in allowed_statuses:
            raise ValueError(f"matrix status disagrees with package capability: {row}")
        checks = row.get("checks", {})
        if not all(check in checks for check in checks_required):
            raise ValueError(f"matrix row omits a required qualification check: {row}")
        if not supports_arch and (status != "unsupported" or not row.get("reason") or any(checks[k] != "not-applicable" for k in checks_required)):
            raise ValueError(f"unsupported matrix row needs an exclusion reason: {row}")
        if supports_arch and status == "unsupported":
            raise ValueError(f"supported package architecture cannot be marked unsupported: {row}")
        if status == "pending" and not supports_arch:
            raise ValueError(f"unsupported package architecture must carry an exclusion: {row}")
        if status == "build-install-qualified":
            expected_checks = {key: "passed" for key in checks_required}
            expected_checks["runtime"] = "not-evaluated-device"
            if checks != expected_checks:
                raise ValueError(f"build/install-qualified row must leave device Runtime unevaluated: {row}")
            validate_qualified_evidence(row, status, str(row))
        if status == "device-runtime-qualified":
            if any(checks[key] != "passed" for key in checks_required):
                raise ValueError(f"device-runtime-qualified row has incomplete checks: {row}")
            validate_qualified_evidence(row, status, str(row))
    if all(name in packages for name in SHARED_SOURCE_PACKAGES):
        # CFI and Mark are default-coupled: every declared release and
        # architecture of the main package must carry an explicit qualification
        # row for both packages (even if its status is still pending).
        actual_set = set(actual_keys)
        for name in SHARED_SOURCE_PACKAGES:
            package = packages[name]
            for release_version in package.get("releaseVersions", []):
                for arch_name in package.get("architectures", []):
                    if not arch_covers_release(arch_by_name[arch_name], release_version):
                        continue
                    if (name, release_version, arch_name) not in actual_set:
                        raise ValueError(
                            f"qualification matrix misses {name} "
                            f"{release_version}/{arch_name}"
                        )
        lock_data = lock
        if lock_data is None:
            lock_path = ROOT / "metadata/source-lock.json"
            if lock_path.is_file():
                lock_data = json.loads(lock_path.read_text(encoding="utf-8"))
        if lock_data is not None:
            validate_shared_package_locks(lock_data.get("packages", {}), packages)
    return data


if __name__ == "__main__":
    matrix = validate()
    print(f"validated {len(matrix['releases'])} releases, {len(matrix['architectures'])} mainstream architectures")
