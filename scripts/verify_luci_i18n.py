#!/usr/bin/env python3
"""Verify a Yun-built LuCI Simplified Chinese translation package.

The build enables CONFIG_PACKAGE_luci-i18n-<name>-zh-cn together with the
LuCI application recipe.  A translation APK is only accepted after it has
been extracted and every compiled ``*.zh-cn.lmo`` archive inside has a valid
LMO index; an empty or misnamed package is rejected before it reaches the
signed feed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

LMO_SUFFIX = ".zh-cn.lmo"


def validate_lmo(data: bytes) -> None:
    if len(data) < 4:
        raise ValueError("LMO is too short")
    index_offset = struct.unpack(">I", data[-4:])[0]
    if index_offset >= len(data) or (len(data) - index_offset - 4) % 16:
        raise ValueError("LMO index offset or entry count is invalid")
    count = (len(data) - index_offset - 4) // 16
    if count == 0:
        raise ValueError("LMO archive contains no translations")
    for index in range(count):
        _key_id, _value_id, offset, length = struct.unpack_from(
            ">IIII", data, index_offset + index * 16
        )
        if offset + length > index_offset:
            raise ValueError("LMO translation points outside the string area")


def verify_extracted_lmo(root: Path) -> list[str]:
    lmo_files = sorted(root.rglob(f"*{LMO_SUFFIX}"))
    if not lmo_files:
        raise ValueError(f"expected at least one *{LMO_SUFFIX}, found none")
    names = []
    for path in lmo_files:
        try:
            validate_lmo(path.read_bytes())
        except ValueError as exc:
            raise ValueError(f"invalid {path.name}: {exc}") from exc
        names.append(path.name)
    return names


def verify_language_package(artifact: Path, package: str, apk_tool: str,
                            expected_version: str | None = None) -> dict:
    artifact = artifact.resolve()
    if not artifact.is_file():
        raise ValueError(f"language package not found: {artifact}")
    if expected_version:
        expected_name = f"{package}-{expected_version}.apk"
        if artifact.name != expected_name:
            raise ValueError(
                f"language package filename {artifact.name!r} does not match expected {expected_name!r}"
            )
    elif not artifact.name.startswith(f"{package}-") or not artifact.name.endswith(".apk"):
        raise ValueError(f"unexpected language package filename: {artifact.name}")
    with tempfile.TemporaryDirectory(prefix="yun-luci-i18n-") as tmp:
        result = subprocess.run(
            [apk_tool, "extract", "--allow-untrusted", str(artifact)],
            cwd=tmp,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise ValueError(
                f"apk extract failed: {(result.stderr or result.stdout).strip()[:400]}"
            )
        lmo_files = verify_extracted_lmo(Path(tmp))
    return {
        "package": package,
        "filename": artifact.name,
        "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
        "lmoFiles": lmo_files,
        "compiledLmoVerified": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--package", required=True)
    parser.add_argument("--expected-version", default=None)
    parser.add_argument("--apk-tool", default=None)
    parser.add_argument("--evidence", type=Path, help="write verification JSON here")
    args = parser.parse_args()
    apk_tool = args.apk_tool or shutil.which("apk")
    if not apk_tool:
        parser.error("no apk tool found; pass --apk-tool")
    try:
        evidence = verify_language_package(
            args.artifact, args.package, apk_tool, args.expected_version
        )
    except ValueError as exc:
        print(f"error: {exc}")
        return 1
    if args.evidence:
        args.evidence.write_text(
            json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    print(f"verified compiled zh-cn translation: {evidence['filename']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
