#!/usr/bin/env python3
"""Make the geo2txt recipe buildable in the SDK single-package pipeline.

Two gaps in the OpenWrt-Add recipe surface when the feed's build job compiles
one package with ``NO_DEPS=1`` and ``CONFIG_ALL=n``:

* the package links dynamically against ``libc.so`` and ``libgcc_s.so.1`` but
  does not declare ``+libc +libgcc`` in ``DEPENDS``;
* OpenWrt's ``CheckDependencies`` requires those library names to appear in
  ``$(PKG_INFO_DIR)/geo2txt.provides``.  That file is normally built from the
  already-built dependency packages' ``.provides``; with ``NO_DEPS=1`` they are
  never built, so the package is rejected with ``missing dependencies for the
  following libraries``.  ``Package/geo2txt/extra_provides`` is the build
  system's hook for declaring libraries supplied by the runtime dependency
  closure (``+libc`` -> libc.so, ``+libgcc`` -> libgcc_s.so.1).

Both insertions are idempotent: running the script twice leaves the Makefile
unchanged.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

DEPENDS_LINE = "  DEPENDS:=+libc +libgcc"
# Make expands the macro inside a single recipe line; keep it on one line
# (like package/kernel/linux's extra_provides) so no embedded newline splits
# the shell command.
EXTRA_PROVIDES = """\
define Package/geo2txt/extra_provides
\techo "libc.so"; echo "libgcc_s.so.1";
endef
"""
BLOCK = re.compile(r"(?ms)^define Package/geo2txt[ \t]*$.*?^endef[ \t]*$")
DEPENDS_FIELD = re.compile(r"(?m)^[ \t]*DEPENDS[ \t]*:?=.*$")


def apply(makefile: Path) -> bool:
    text = makefile.read_text(encoding="utf-8")
    match = BLOCK.search(text)
    if not match:
        raise SystemExit(f"在 {makefile} 里找不到 define Package/geo2txt")
    body = match.group(0)
    changed = False
    existing = DEPENDS_FIELD.search(body)
    if existing:
        value = existing.group(0)
        if not ("libc" in value and "libgcc" in value):
            raise SystemExit(f"geo2txt 已有不同的 DEPENDS 声明，拒绝覆盖：{value.strip()}")
    else:
        body = body.replace("define Package/geo2txt", "define Package/geo2txt\n" + DEPENDS_LINE, 1)
        changed = True
    remaining = text[match.end():]
    if "define Package/geo2txt/extra_provides" not in remaining:
        insertion = "\n\n" + EXTRA_PROVIDES
        if not remaining.startswith("\n"):
            insertion = "\n" + insertion
        text = text[:match.start()] + body + insertion + text[match.end():]
        changed = True
    else:
        text = text[:match.start()] + body + text[match.end():]
    if changed:
        makefile.write_text(text, encoding="utf-8")
    return changed


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("makefile", type=Path)
    args = parser.parse_args()
    makefile = args.makefile
    if not makefile.is_file():
        raise SystemExit(f"找不到 {makefile}")
    changed = apply(makefile)
    print(("已插入" if changed else "已存在，跳过") + "：geo2txt 的 libc/libgcc 依赖声明")
    return 0


if __name__ == "__main__":
    sys.exit(main())