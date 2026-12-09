#!/usr/bin/env python3
"""Verify the Yun-built Simplified Chinese mosdns translation package.

The .po patch alone is not enough: the published .lmo must contain the new
label, otherwise devices keep showing English even though the source catalog
looks correct.  This script extracts the APK with OpenWrt's apk tool and checks
the compiled translation bytes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

PACKAGE = "luci-i18n-mosdns-zh-cn"
LMO_SUFFIX = ".zh-cn.lmo"
MSGID = "Remote DNS backup server"
MSGSTR = "远程 DNS 备用服务器"
MASK32 = 0xFFFFFFFF


def _u32(value: int) -> int:
    return value & MASK32


def sfh_hash(data: bytes) -> int:
    """Paul Hsieh hash as used by OpenWrt LuCI's po2lmo/lmo.c."""
    if not data:
        return 0
    length = len(data)
    hash_value = len(data)
    offset = 0
    remaining = length & 3
    words = length >> 2

    def word16(at: int) -> int:
        return data[at] | (data[at + 1] << 8)

    for _ in range(words):
        hash_value = _u32(hash_value + word16(offset))
        tmp = _u32((word16(offset + 2) << 11) ^ hash_value)
        hash_value = _u32(_u32(hash_value << 16) ^ tmp)
        offset += 4
        hash_value = _u32(hash_value + (hash_value >> 11))

    if remaining == 3:
        hash_value = _u32(hash_value + word16(offset))
        hash_value = _u32(hash_value ^ _u32(hash_value << 16))
        signed = data[offset + 2] - 256 if data[offset + 2] >= 128 else data[offset + 2]
        hash_value = _u32(hash_value ^ _u32(signed << 18))
        hash_value = _u32(hash_value + (hash_value >> 11))
    elif remaining == 2:
        hash_value = _u32(hash_value + word16(offset))
        hash_value = _u32(hash_value ^ _u32(hash_value << 11))
        hash_value = _u32(hash_value + (hash_value >> 17))
    elif remaining == 1:
        signed = data[offset] - 256 if data[offset] >= 128 else data[offset]
        hash_value = _u32(hash_value + signed)
        hash_value = _u32(hash_value ^ _u32(hash_value << 10))
        hash_value = _u32(hash_value + (hash_value >> 1))

    hash_value = _u32(hash_value ^ _u32(hash_value << 3))
    hash_value = _u32(hash_value + (hash_value >> 5))
    hash_value = _u32(hash_value ^ _u32(hash_value << 4))
    hash_value = _u32(hash_value + (hash_value >> 17))
    hash_value = _u32(hash_value ^ _u32(hash_value << 25))
    hash_value = _u32(hash_value + (hash_value >> 6))
    return hash_value


def lmo_translation(data: bytes, msgid: str) -> str | None:
    """Return one non-plural translation from a compiled LuCI LMO archive."""
    import struct

    if len(data) < 4:
        raise ValueError("LMO is too short")
    index_offset = struct.unpack(">I", data[-4:])[0]
    if index_offset >= len(data) or (len(data) - index_offset - 4) % 16:
        raise ValueError("LMO index offset or entry count is invalid")
    wanted = sfh_hash(msgid.encode("utf-8"))
    count = (len(data) - index_offset - 4) // 16
    for index in range(count):
        key_id, _value_id, offset, length = struct.unpack_from(">IIII", data, index_offset + index * 16)
        if key_id != wanted:
            continue
        if offset + length > index_offset:
            raise ValueError("LMO translation points outside the string area")
        return data[offset:offset + length].decode("utf-8")
    return None


def verify_extracted_lmo(root: Path) -> str:
    lmo_files = sorted(root.rglob(f"*{LMO_SUFFIX}"))
    if len(lmo_files) != 1:
        raise ValueError(f"expected exactly one *{LMO_SUFFIX}, found {len(lmo_files)}")
    data = lmo_files[0].read_bytes()
    try:
        actual = lmo_translation(data, MSGID)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError(f"cannot parse {lmo_files[0].name}: {exc}") from exc
    if actual != MSGSTR:
        raise ValueError(
            f"{lmo_files[0].name} has translation {actual!r} for {MSGID!r}; "
            f"expected {MSGSTR!r}"
        )
    return lmo_files[0].name


def verify_language_package(artifact: Path, apk_tool: str) -> dict:
    # Extraction runs in a temporary cwd, so resolve the caller's relative
    # artifact path before entering it.
    artifact = artifact.resolve()
    if not artifact.is_file():
        raise ValueError(f"language package not found: {artifact}")
    with tempfile.TemporaryDirectory(prefix="yun-mosdns-i18n-") as tmp:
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
        verify_extracted_lmo(Path(tmp))
    return {
        "package": PACKAGE,
        "filename": artifact.name,
        "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
        "msgid": MSGID,
        "msgstr": MSGSTR,
        "compiledLmoVerified": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--apk-tool", default=None)
    parser.add_argument("--evidence", type=Path, help="write verification JSON here")
    args = parser.parse_args()
    apk_tool = args.apk_tool or shutil.which("apk")
    if not apk_tool:
        parser.error("no apk tool found; pass --apk-tool")
    try:
        evidence = verify_language_package(args.artifact, apk_tool)
    except ValueError as exc:
        print(f"error: {exc}")
        return 1
    if args.evidence:
        args.evidence.write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"verified compiled zh-cn translation: {evidence['filename']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
