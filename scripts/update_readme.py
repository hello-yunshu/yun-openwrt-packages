#!/usr/bin/env python3
"""Refresh the auto-updated package block in README.md and README.en.md.

The block between <!-- AUTO:START --> and <!-- AUTO:END --> is rendered from
metadata/source-lock.json, metadata/mainstream-support.json, and (when called
by the publish workflow) the deployed candidate.json. Rendering is
deterministic, so repeated runs produce identical output.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from package_versions import display_package_version
README = ROOT / "README.md"
README_EN = ROOT / "README.en.md"
SUPPORT = ROOT / "metadata/mainstream-support.json"
LOCK = ROOT / "metadata/source-lock.json"
START = "<!-- AUTO:START -->"
END = "<!-- AUTO:END -->"

DESCRIPTIONS = {
    "luci-app-nginx-manager": "Nginx 站点、证书与日志管理",
    "luci-app-cloudflare-ip": "Cloudflare IP 测速优选与节点更新",
    "cloudflare-ip-mark-exec": "CFI 默认硬依赖：Mark 协议能力执行器",
    "luci-app-upnp-nat-relay": "下游 UPnP 映射中继到上游",
    "luci-app-openclash": "第三方 Clash / Mihomo LuCI 插件",
    "luci-app-performance-manager-all": "网络性能测试与事务式调优",
    "rill-runtime-manager": "Rill Runtime 软件包管理",
    "rill-runtime": "Rill 通用运行时",
    "mosdns": "DNS 分流与转发核心",
    "luci-app-mosdns": "mosdns 的 LuCI 界面",
}

DESCRIPTIONS_EN = {
    "luci-app-nginx-manager": "Nginx sites, certificates, and logs",
    "luci-app-cloudflare-ip": "Cloudflare IP speed tests and endpoint updates",
    "cloudflare-ip-mark-exec": "CFI default hard dependency: Mark capability executor",
    "luci-app-upnp-nat-relay": "Relays downstream UPnP mappings upstream",
    "luci-app-openclash": "Third-party Clash / Mihomo LuCI app",
    "luci-app-performance-manager-all": "Network performance tests and transactional tuning",
    "rill-runtime-manager": "Manages Rill Runtime packages",
    "rill-runtime": "Shared Rill runtime",
    "mosdns": "DNS routing and forwarding core",
    "luci-app-mosdns": "LuCI interface for mosdns",
}

STATUS_LABELS = {
    "publishable-candidate": "已发布",
    "partial-candidate": "部分候选",
    "unqualified-candidate": "未通过验证",
}

STATUS_LABELS_EN = {
    "publishable-candidate": "Published",
    "partial-candidate": "Partial candidate",
    "unqualified-candidate": "Not qualified",
}


def load(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def ordered_packages(lock: dict) -> list[str]:
    names = list(lock.get("packages", {}))
    if lock.get("rillRuntime"):
        index = names.index("rill-runtime-manager") if "rill-runtime-manager" in names else len(names)
        names.insert(index, "rill-runtime")
    return names


def repository_url(name: str, lock: dict) -> str:
    entry = lock.get("rillRuntime", {}) if name == "rill-runtime" else lock.get("packages", {}).get(name, {})
    return str(entry.get("repository") or "").removesuffix(".git")


def package_version(name: str, lock: dict, support: dict) -> str:
    if name == "rill-runtime":
        entry = lock.get("rillRuntime", {})
        tag = str(entry.get("releaseTag") or "")
        return tag.removeprefix("v") or str(entry.get("packageVersion") or "—")
    entry = lock.get("packages", {}).get(name, {})
    version = str(entry.get("packageVersion") or "—")
    meta = support.get("packages", {}).get(name, {})
    revision = meta.get("localRevision")
    release_mode = meta.get("localRevisionMode", "version") == "release"
    if not revision and not release_mode:
        return version
    # Both modes append the local revision to the package version. Release mode
    # additionally preserves the upstream PKG_RELEASE (5.3.4.1-r15).
    return display_package_version(
        version, entry.get("packageRelease"), {**meta, "name": name}
    )


def coverage(name: str, support: dict, english: bool = False) -> str:
    meta = support.get("packages", {}).get(name, {})
    series = meta.get("releaseSeries")
    releases = [
        release["version"]
        for release in support.get("releases", [])
        if series is None or any(release["version"].startswith(prefix) for prefix in series)
    ]
    short = " / ".join(".".join(version.split(".")[:2]) for version in releases)
    parts = [short] if short else []
    if meta.get("architectures"):
        count = len(meta["architectures"])
        parts.append(f"{count} archs" if english else f"{count} 种架构")
    return " · ".join(parts) or "—"


def render(support: dict, lock: dict, candidate: dict | None = None, english: bool = False) -> str:
    descriptions = DESCRIPTIONS_EN if english else DESCRIPTIONS
    lines: list[str] = []
    if candidate:
        build = str(candidate.get("buildId") or "").strip()
        summary = [
            f"**{(STATUS_LABELS_EN if english else STATUS_LABELS).get(candidate.get('status'), 'Unknown' if english else '状态未知')}**",
            f"{len(candidate.get('packages') or [])} " + ("packages" if english else "个软件包"),
            ("source lock" if english else "源锁") + f" `{str(candidate.get('sourceLockSha256') or '')[:8]}`",
        ]
        if build:
            summary.append(
                ("[build " if english else "[构建 ")
                + f"{build}](https://github.com/hello-yunshu/yun-openwrt-packages/actions/runs/{build})"
            )
        lines += ["> " + " · ".join(summary), ""]
    if english:
        lines += ["| Package | Purpose | Version | Coverage |", "| --- | --- | --- | --- |"]
    else:
        lines += ["| 软件包 | 用途 | 版本 | 覆盖范围 |", "| --- | --- | --- | --- |"]
    for name in ordered_packages(lock):
        repo = repository_url(name, lock)
        label = f"[{name}]({repo})" if repo else name
        lines.append(
            f"| {label} | {descriptions.get(name, '—')} | {package_version(name, lock, support)} | {coverage(name, support, english)} |"
        )
    if english:
        lines += [
            "",
            "*Updated automatically on every published feed; see [support-matrix.json](https://hello-yunshu.github.io/yun-openwrt-packages/support-matrix.json) for the full architecture and qualification matrix.*",
        ]
    else:
        lines += [
            "",
            "*本表随发布自动更新；完整架构与资格矩阵见 [support-matrix.json](https://hello-yunshu.github.io/yun-openwrt-packages/support-matrix.json)。*",
        ]
    return "\n".join(lines)


def replace_block(text: str, block: str) -> str:
    if text.count(START) != 1 or text.count(END) != 1:
        raise ValueError(f"README must contain exactly one {START} and one {END} marker")
    if text.index(END) < text.index(START):
        raise ValueError(f"{END} appears before {START}")
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    return f"{head}{START}\n{block}\n{END}{tail}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readme", type=Path, default=README)
    parser.add_argument("--readme-en", type=Path, default=README_EN)
    parser.add_argument("--support", type=Path, default=SUPPORT)
    parser.add_argument("--lock", type=Path, default=LOCK)
    parser.add_argument("--candidate", type=Path, help="candidate.json from the deployed feed")
    parser.add_argument("--write", action="store_true", help="rewrite the README files in place instead of printing the block")
    args = parser.parse_args(argv)

    support = load(args.support)
    lock = load(args.lock)
    candidate = load(args.candidate) if args.candidate else None
    targets = [(args.readme, False)]
    if args.readme_en.exists():
        targets.append((args.readme_en, True))

    for path, english in targets:
        block = render(support, lock, candidate, english)
        text = path.read_text(encoding="utf-8")
        updated = replace_block(text, block)
        if args.write:
            if updated != text:
                path.write_text(updated, encoding="utf-8")
        else:
            print(block)
    return 0


if __name__ == "__main__":
    sys.exit(main())
