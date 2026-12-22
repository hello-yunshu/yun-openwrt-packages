#!/usr/bin/env python3
"""Repository adapter for yun-openwrt-packages OpenWrt feed updates.

A new point release in an admitted series inherits that series' package
manager/lifecycle metadata, gets the official kernel version, and is tested by
the full unified feed build before it can enter metadata/mainstream-support.json.
A new series is never guessed and is reported for manual review.
"""
from __future__ import annotations

import copy
import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "metadata/mainstream-support.json"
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


def detect(root: Path, index: dict) -> dict:
    support = json.loads((root / "metadata/mainstream-support.json").read_text(encoding="utf-8"))
    known = {item["version"] for item in support["releases"]}
    candidates = [v for v in stable_versions(index) if v not in known
                  and any(series(r["version"]) == series(v) for r in support["releases"])]
    kernels = {version: fetch_kernel_version(version) for version in candidates}
    change = plan(index, support, kernels)
    messages = [f"  {version}: metadata inherited; kernel {kernels[version]}"
                for version in change.versions]
    messages.extend(f"  {version}: new release series needs manual review"
                    for version in change.manual)
    return {
        "changed": bool(change.versions),
        "versions": list(change.versions),
        "manual": list(change.manual),
        "messages": messages,
        "state": {"support": support, "change": change},
    }


def write(root: Path, detection: dict) -> list[str]:
    state = detection["state"]
    change = state["change"]
    if not change.versions:
        return []
    apply(root, state["support"], change)
    return ["metadata/mainstream-support.json"]