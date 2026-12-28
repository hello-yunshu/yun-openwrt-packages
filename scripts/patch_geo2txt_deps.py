#!/usr/bin/env python3
"""Declare libc/libgcc runtime dependencies for the geo2txt recipe.

The OpenWrt-Add geo2txt recipe links its C binary dynamically against
``libc.so`` and ``libgcc_s.so.1`` but does not list the provider packages in
``DEPENDS``.  In a full OpenWrt build those come in implicitly with the
selectable package graph; our SDK single-package compile runs with
``NO_DEPS=1`` and ``CONFIG_ALL=n``, so ``make package/geo2txt/compile`` rejects
the package with ``missing dependencies for the following libraries``.

Declaring ``+libc +libgcc`` mirrors what the package actually links against
and lets the ARM image resolve the dependency from the official 25.12 feeds.
Idempotent: running it twice leaves the Makefile unchanged.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

DEPENDS_LINE = "  DEPENDS:=+libc +libgcc"
BLOCK = re.compile(r"(?ms)^define Package/geo2txt[ \t]*$.*?^endef[ \t]*$")
DEPENDS_FIELD = re.compile(r"(?m)^[ \t]*DEPENDS[ \t]*:?=.*$")


def apply(makefile: Path) -> bool:
    text = makefile.read_text(encoding="utf-8")
    match = BLOCK.search(text)
    if not match:
        raise SystemExit(f"在 {makefile} 里找不到 define Package/geo2txt")
    body = match.group(0)
    existing = DEPENDS_FIELD.search(body)
    if existing:
        value = existing.group(0)
        if "libc" in value and "libgcc" in value:
            return False
        raise SystemExit(f"geo2txt 已有不同的 DEPENDS 声明，拒绝覆盖：{value.strip()}")
    updated = body.replace("define Package/geo2txt", "define Package/geo2txt\n" + DEPENDS_LINE, 1)
    makefile.write_text(text[:match.start()] + updated + text[match.end():], encoding="utf-8")
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("makefile", type=Path)
    args = parser.parse_args()
    makefile = args.makefile
    if not makefile.is_file():
        raise SystemExit(f"找不到 {makefile}")
    changed = apply(makefile)
    print(("已插入" if changed else "已存在，跳过") + f"：{DEPENDS_LINE.strip()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())