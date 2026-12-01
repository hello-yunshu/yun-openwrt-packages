#!/usr/bin/env python3
"""Resolve every package version in metadata/source-lock.json from its source.

This is the integration check for the version-layout resolver: it exercises the
same immutable-commit reader used by the feed refresh, but does not modify the
lock.  Run it after adding a package or changing an upstream version layout.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from update_source_lock import VersionResolutionError, read_makefile_version

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOCK = ROOT / "metadata/source-lock.json"


def check_package(name: str, repository: str, ref: str, path: str,
                  expected: str) -> tuple[str, str, str, str]:
    try:
        actual = read_makefile_version(repository, ref, path)
    except (VersionResolutionError, OSError, ValueError) as error:
        return name, "ERROR", str(error), expected
    status = "OK" if actual == expected else "MISMATCH"
    return name, status, actual, expected


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", type=Path, default=DEFAULT_LOCK, help="source lock path")
    args = parser.parse_args(argv)

    lock = json.loads(args.lock.read_text(encoding="utf-8"))
    rows = [
        check_package(name, entry["repository"], entry["ref"], entry["path"],
                      entry["packageVersion"])
        for name, entry in lock.get("packages", {}).items()
    ]
    rill = lock.get("rillRuntime")
    if rill:
        rows.append(check_package(
            "rill-runtime", rill["repository"], rill["packageCommit"],
            "package/rill-runtime", rill["packageVersion"],
        ))

    failures = 0
    print(f"{'package':40} {'status':10} {'resolved':24} expected")
    for name, status, actual, expected in rows:
        if status != "OK":
            failures += 1
        print(f"{name:40} {status:10} {actual:24} {expected:24}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
