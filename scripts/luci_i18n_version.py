#!/usr/bin/env python3
"""Deterministic LuCI translation-package version for a patched source tree.

LuCI normally derives PKG_PO_VERSION from the last commit touching ``po/``.
The feed copies only the package directory into the SDK, so that Git metadata
is absent and LuCI would emit a low ``0.*`` version.  Resolve the identity from
the immutable source commit instead and append the Yun local revision.  Using
the source commit (rather than its last po-changing ancestor) also works in a
depth-1 clone and cannot predate the po commit used by upstream.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import subprocess
from pathlib import Path


def translation_version(source_tree: Path, revision: str) -> str:
    if not re.fullmatch(r"[1-9][0-9]*", revision):
        raise ValueError("local revision must be a positive integer")
    output = subprocess.run(
        ["git", "-C", str(source_tree), "log", "-1", "--format=%ct %h", "--abbrev=7"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if not output:
        raise ValueError(f"no source commit in {source_tree}")
    timestamp_text, short_sha = output.split()
    timestamp = int(timestamp_text)
    moment = dt.datetime.fromtimestamp(timestamp, tz=dt.timezone.utc)
    seconds = timestamp % 86400
    return f"{moment:%y}.{moment.timetuple().tm_yday:03d}.{seconds:05d}~{short_sha}-r{revision}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source_tree", type=Path)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    print(translation_version(args.source_tree, args.revision))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
