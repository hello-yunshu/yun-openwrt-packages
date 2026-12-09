#!/usr/bin/env python3
"""Force static linking for the mosdns Go binary.

OpenWrt's golang helpers default to ``-linkmode external`` without ``-static``,
so the produced binary links against musl dynamically. Two consequences:

* it cannot run outside the target rootfs — including on the CI runner, where
  the release gate needs to execute it. execve fails with ENOENT because the
  musl loader is absent, which looks like a broken gate rather than a binary
  that simply cannot run there;
* it comes out larger than the upstream release, which is built with
  ``GO_PKG_DEFAULT_LDFLAGS:=-w -s -extldflags "-static"``.

Upstream's own workflow applies exactly this override. Idempotent: running it
twice leaves the Makefile unchanged.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

OVERRIDE = 'GO_PKG_DEFAULT_LDFLAGS:=-w -s -extldflags "-static"'
ANCHOR = "golang-package.mk"


def apply(makefile: Path) -> bool:
    """Insert the override after the golang-package.mk include.

    It must land *before* the ``$(eval $(call GoBinPackage,...))`` lines, since
    that macro expands immediately and reads the variable at expansion time —
    appending to the end of the file would be too late.
    """
    text = makefile.read_text(encoding="utf-8")
    if OVERRIDE in text:
        return False
    lines = text.splitlines()
    out: list[str] = []
    inserted = False
    for line in lines:
        out.append(line)
        if not inserted and ANCHOR in line and line.lstrip().startswith("include"):
            out.append(OVERRIDE)
            inserted = True
    if not inserted:
        raise SystemExit(f"在 {makefile} 里找不到 include ...{ANCHOR}，无法插入静态链接覆盖")
    makefile.write_text("\n".join(out) + "\n", encoding="utf-8")
    return True


def apply_package_version(makefile: Path, version: str) -> bool:
    """Override the binary package VERSION without touching source identity.

    ``PKG_VERSION`` remains the upstream tarball version and ``PKG_RELEASE``
    remains the upstream packaging revision.  OpenWrt evaluates the package
    block after ``Package/Default``, so a ``VERSION`` assignment inside
    ``Package/mosdns`` changes only the emitted package metadata/filename.
    """
    if not re.fullmatch(r"[0-9][A-Za-z0-9.+_~:-]*-r[0-9]+", version):
        raise SystemExit(f"非法完整包版本：{version}")
    text = makefile.read_text(encoding="utf-8")
    block = re.compile(
        r"(?ms)^define Package/mosdns[ \t]*$.*?^endef[ \t]*$"
    )
    match = block.search(text)
    if not match:
        raise SystemExit(f"在 {makefile} 里找不到 define Package/mosdns")
    body = match.group(0)
    assignment = f"  VERSION:={version}"
    version_line = re.compile(r"(?m)^[ \t]*VERSION\s*:?=.*$")
    if version_line.search(body):
        updated_body = version_line.sub(assignment, body, count=1)
    else:
        updated_body = body.replace(
            "define Package/mosdns\n",
            "define Package/mosdns\n" + assignment + "\n",
            1,
        )
    if updated_body == body:
        return False
    makefile.write_text(text[:match.start()] + updated_body + text[match.end():], encoding="utf-8")
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("makefile", type=Path)
    parser.add_argument("--package-version", help="also override Package/mosdns VERSION")
    args = parser.parse_args()
    makefile = args.makefile
    if not makefile.is_file():
        raise SystemExit(f"找不到 {makefile}")
    changed = apply(makefile)
    print(("已插入" if changed else "已存在，跳过") + f"：{OVERRIDE}")
    if args.package_version:
        version_changed = apply_package_version(makefile, args.package_version)
        print(("已写入" if version_changed else "已存在，跳过") + f"：VERSION={args.package_version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
