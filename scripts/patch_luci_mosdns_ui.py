#!/usr/bin/env python3
"""Patch luci-app-mosdns so DoH upstreams can be selected from LuCI.

The upstream 1.7.15 UI only offers tls:// presets for remote_dns and defaults
to tls://8.8.8.8, which is not reachable from mainland China. This patch adds
DoH presets and switches the default to a domestic DoH endpoint. The field is
still a DynamicList, so operators can also type any other DoH URL.

Upstream 1.7.15's init script (the ref pinned in metadata/source-lock.json) has
no remote_dns_backup support, so this patch intentionally does not add a backup
field: a UI field without a matching UCI consumer would be misleading.
"""

from __future__ import annotations

import sys
from pathlib import Path

BASIC_JS = Path("htdocs/luci-static/resources/view/mosdns/basic.js")
INIT_SCRIPT = Path("root/etc/init.d/mosdns")

OLD_INIT_DEFAULT = 'config_get remote_dns $1 remote_dns "tls://8.8.8.8 tls://1.1.1.1"'
NEW_INIT_DEFAULT = 'config_get remote_dns $1 remote_dns "https://doh.pub/dns-query"'

# The stream_media_dns field repeats the same tls:// list and default, so the
# anchor must start at the remote_dns taboption and stop at the next taboption.
START_ANCHOR = "\t\to = s.taboption('basic', form.DynamicList, 'remote_dns', _('Remote DNS server'));\n"
NEXT_TAB = "\t\to = s.taboption("
OLD_DEFAULT = "\t\to.default = 'tls://8.8.8.8';\n"

INSERT = (
    "\t\to.value('https://doh.pub/dns-query', _('Tencent Public DNS (DNS over HTTPS)'));\n"
    "\t\to.value('https://dns.alidns.com/dns-query', _('Aliyun Public DNS (DNS over HTTPS)'));\n"
    "\t\to.default = 'https://doh.pub/dns-query';\n"
)


def patch(package_dir: Path) -> None:
    path = package_dir / BASIC_JS
    if not path.is_file():
        raise ValueError(f"missing {path}")
    text = path.read_text(encoding="utf-8")
    if text.count(START_ANCHOR) != 1:
        raise ValueError(f"expected exactly one remote_dns taboption in {path}, found {text.count(START_ANCHOR)}")
    start = text.index(START_ANCHOR)
    next_tab = text.find(NEXT_TAB, start + len(START_ANCHOR))
    block_end = next_tab if next_tab != -1 else len(text)
    if "o.default = 'https://doh.pub/dns-query';" in text[start:block_end]:
        print(f"already patched: {path}")
        patch_init_default(package_dir)
        return
    default = text.find(OLD_DEFAULT, start, block_end)
    if default == -1:
        raise ValueError(f"remote_dns default anchor not found in {path}")
    patched = text[:default] + INSERT + text[default + len(OLD_DEFAULT):]
    path.write_text(patched, encoding="utf-8")
    print(f"patched {path}: added DoH presets, default is now https://doh.pub/dns-query")
    patch_init_default(package_dir)


def patch_init_default(package_dir: Path) -> None:
    path = package_dir / INIT_SCRIPT
    if not path.is_file():
        raise ValueError(f"missing {path}")
    text = path.read_text(encoding="utf-8")
    if NEW_INIT_DEFAULT in text:
        return
    if text.count(OLD_INIT_DEFAULT) != 1:
        raise ValueError(f"expected exactly one remote_dns default in {path}, found {text.count(OLD_INIT_DEFAULT)}")
    path.write_text(text.replace(OLD_INIT_DEFAULT, NEW_INIT_DEFAULT, 1), encoding="utf-8")
    print(f"patched {path}: fresh installs default to https://doh.pub/dns-query")


def main() -> int:
    if len(sys.argv) != 2:
        print(f"usage: {sys.argv[0]} <luci-app-mosdns-package-dir>", file=sys.stderr)
        return 2
    try:
        patch(Path(sys.argv[1]))
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
