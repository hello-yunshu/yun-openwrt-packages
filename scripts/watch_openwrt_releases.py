#!/usr/bin/env python3
"""Detect new OpenWrt stable releases and qualify them through a PR.

A new point release in an admitted series inherits that series' package
manager/lifecycle metadata, gets the official kernel version, and is tested by
the full unified feed build before it can enter metadata/mainstream-support.json.
A new series is never guessed and is reported for manual review.
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "metadata/mainstream-support.json"
DEFAULT_VERSIONS_URL = "https://downloads.openwrt.org/.versions.json"
PROFILES_URL = "https://downloads.openwrt.org/releases/{version}/targets/x86/64/profiles.json"


@dataclass
class Plan:
    versions: list[str]
    releases: list[dict]
    manual: list[str]


def version_key(value: str) -> tuple[int, ...]:
    if not re.fullmatch(r"\d+\.\d+\.\d+", value):
        raise ValueError(f"invalid OpenWrt version: {value!r}")
    return tuple(int(part) for part in value.split("."))


def series(version: str) -> str:
    return ".".join(version.split(".")[:2])


def fetch_versions(url: str = DEFAULT_VERSIONS_URL) -> dict:
    with urllib.request.urlopen(url, timeout=30) as response:
        data = json.load(response)
    if not isinstance(data, dict):
        raise ValueError("versions index is not a JSON object")
    return data


def fetch_kernel_version(version: str) -> str:
    with urllib.request.urlopen(PROFILES_URL.format(version=version), timeout=30) as response:
        data = json.load(response)
    kernel = (data.get("linux_kernel") or {}).get("version")
    if not isinstance(kernel, str) or not re.fullmatch(r"\d+\.\d+\.\d+", kernel):
        raise ValueError(f"kernel version missing from OpenWrt {version} profiles.json")
    return kernel


def stable_versions(index: dict) -> list[str]:
    versions = []
    for key in ("stable_version", "oldstable_version"):
        value = index.get(key)
        if isinstance(value, str) and re.fullmatch(r"\d+\.\d+\.\d+", value) and value not in versions:
            versions.append(value)
    if not versions:
        raise ValueError("versions index contains no stable_version/oldstable_version")
    return versions


def plan(index: dict, support: dict, kernel_versions: dict[str, str]) -> Plan:
    releases = copy.deepcopy(support["releases"])
    known = {item["version"] for item in releases}
    additions: list[str] = []
    manual: list[str] = []
    for version in stable_versions(index):
        if version in known:
            continue
        same_series = [item for item in releases if series(item["version"]) == series(version)]
        if not same_series:
            manual.append(version)
            continue
        kernel = kernel_versions.get(version)
        if not kernel:
            raise ValueError(f"kernel version not supplied for OpenWrt {version}")
        template = copy.deepcopy(max(same_series, key=lambda item: version_key(item["version"])))
        base_sdk_image = template.get("sdkImage") or f"ghcr.io/openwrt/sdk:x86_64-v{template['version']}"
        template["version"] = version
        template["kernelVersion"] = kernel
        template["sdkImage"] = base_sdk_image
        template["sdkSwap"] = True
        releases.append(template)
        known.add(version)
        additions.append(version)
    releases.sort(key=lambda item: version_key(item["version"]))
    additions.sort(key=version_key)
    return Plan(versions=additions, releases=releases if additions else support["releases"],
                manual=manual)


def apply(root: Path, support: dict, change: Plan) -> None:
    if not change.versions:
        return
    updated = copy.deepcopy(support)
    updated["releases"] = change.releases
    (root / "metadata/mainstream-support.json").write_text(
        json.dumps(updated, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--versions-file")
    parser.add_argument("--versions-url", default=DEFAULT_VERSIONS_URL)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--github-output")
    args = parser.parse_args()
    index = (json.loads(Path(args.versions_file).read_text(encoding="utf-8"))
             if args.versions_file else fetch_versions(args.versions_url))
    support = json.loads(MATRIX.read_text(encoding="utf-8"))
    known = {item["version"] for item in support["releases"]}
    candidates = [v for v in stable_versions(index) if v not in known
                  and any(series(r["version"]) == series(v) for r in support["releases"])]
    kernels = {version: fetch_kernel_version(version) for version in candidates}
    change = plan(index, support, kernels)
    print(f"OpenWrt series candidates: {change.versions or 'none'}")
    for version in change.versions:
        print(f"  {version}: metadata inherited; kernel {kernels[version]}")
    for version in change.manual:
        print(f"  {version}: new release series needs manual review")
    if args.write:
        apply(ROOT, support, change)
    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as handle:
            handle.write(f"changed={'true' if change.versions else 'false'}\n")
            handle.write(f"versions={','.join(change.versions)}\n")
            handle.write(f"manual={','.join(change.manual)}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
