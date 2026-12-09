#!/usr/bin/env python3
"""Patch luci-app-mosdns for the Yun feed.

The script runs against the unpacked 1.7.15 package tree during the build and
applies two independent, idempotent changes:

1. DoH presets for ``remote_dns`` plus a domestic default, because the upstream
   ``tls://8.8.8.8`` default is unreachable from mainland China. The field
   stays a DynamicList, so operators can still type any other endpoint.
2. A ``remote_dns_backup`` DynamicList (backup DNS servers). The init script
   renders a dedicated ``forward_remote_backup`` upstream and points
   ``fallback.secondary`` at it.

Matching is structural rather than line-literal: taboption declarations, plugin
tags and ``config_get`` lines are located with whitespace/quote tolerant
patterns, and insertion points follow the neighbouring structure. Reformatting
or moving blocks upstream is applied automatically; only changes that alter the
meaning (for example declaring ``remote_dns_backup`` with another control, or
removing the fallback secondary) raise an error.

Every run ends with post-conditions that fail loudly instead of producing a
package without the feature or with a dangling plugin reference. When
``remote_dns_backup`` is empty the generator keeps emitting
``forward_remote_upstream`` as ``fallback.secondary``, so existing installs are
unaffected.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

BASIC_JS = Path("htdocs/luci-static/resources/view/mosdns/basic.js")
INIT_SCRIPT = Path("root/etc/init.d/mosdns")
POT_FILE = Path("po/templates/mosdns.pot")
ZH_CN_PO = Path("po/zh_Hans/mosdns.po")
BACKUP_LABEL = "Remote DNS backup server"
BACKUP_LABEL_ZH = "远程 DNS 备用服务器"

DOH_URL = "https://doh.pub/dns-query"
ALIDNS_DOH_URL = "https://dns.alidns.com/dns-query"
BACKUP_TAG = "forward_remote_backup"
BACKUP_SEQ_TAG = "forward_remote_backup_upstream"

# Structural taboption matcher: section, form control and option key, tolerant
# of quote style, line breaks and spaces around tokens.
TABOPTION_RE = re.compile(
    r"""s\s*\.\s*taboption\s*\(\s*(?P<q1>['"])(?P<section>[^'"]+)(?P=q1)\s*,\s*"""
    r"""form\s*\.\s*(?P<form>\w+)\s*,\s*(?P<q2>['"])(?P<key>[\w-]+)(?P=q2)""",
    re.S,
)

DOH_DEFAULT_RE = re.compile(
    r"""o\s*\.\s*default\s*=\s*(?P<q>['"])https://doh\.pub/dns-query(?P=q)"""
)
TLS_DEFAULT_RE = re.compile(
    r"""(?m)^(?P<indent>[ \t]*)o\s*\.\s*default\s*=\s*(?P<q>['"])tls://8\.8\.8\.8(?P=q)\s*;?[ \t]*$"""
)

CONFIG_GET_RE = re.compile(
    r"""(?m)^(?P<indent>[ \t]*)config_get[ \t]+(?P<var>[A-Za-z_]\w*)[ \t]+"""
    r"""(?P<section>[^\s#]+)[ \t]+(?P<option>[A-Za-z_]\w*)(?P<rest>[^\n]*)$"""
)
DEFAULT_VALUE_RE = re.compile(r"""^\s+(?P<q>['"])(?P<value>.*?)(?P=q)\s*$""")

TAG_RE = re.compile(
    r"""json_add_string\s+(?P<q1>['"])tag(?P=q1)\s+(?P<q2>['"])(?P<tag>[^'"]+)(?P=q2)"""
)
TYPE_RE = re.compile(
    r"""json_add_string\s+(?P<q1>['"])type(?P=q1)\s+(?P<q2>['"])(?P<type>[^'"]+)(?P=q2)"""
)
SECONDARY_RE = re.compile(
    r"""(?m)^(?P<indent>[ \t]*)(?P<prefix>[^\n]*?)json_add_string\s+"""
    r"""(?P<q1>['"])secondary(?P=q1)\s+(?P<q2>['"])(?P<value>[^'"]+)(?P=q2)[^\n]*$"""
)


class PatchError(ValueError):
    """Raised when upstream structure cannot be patched without guessing."""


def _line_number(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _line_text(text: str, pos: int) -> str:
    start = text.rfind("\n", 0, pos) + 1
    end = text.find("\n", pos)
    if end == -1:
        end = len(text)
    return text[start:end].strip()


def _where(text: str, pos: int) -> str:
    return f"line {_line_number(text, pos)}: {_line_text(text, pos)}"


def _summary(text: str, matches: list[re.Match]) -> str:
    return "; ".join(_where(text, m.start()) for m in matches)


def _js_commented(text: str, pos: int) -> bool:
    line_start = text.rfind("\n", 0, pos) + 1
    return "//" in text[line_start:pos]


def _shell_commented(text: str, pos: int) -> bool:
    line_start = text.rfind("\n", 0, pos) + 1
    return text[line_start:pos].lstrip().startswith("#")


def _indent_at(text: str, pos: int) -> str:
    line_start = text.rfind("\n", 0, pos) + 1
    return re.match(r"[ \t]*", text[line_start:]).group(0)


def _js_insert_point(text: str, pos: int) -> int:
    """Start of the line at *pos* plus any immediately preceding // comments."""
    start = text.rfind("\n", 0, pos) + 1
    while start > 0:
        prev_end = start - 1
        prev_start = text.rfind("\n", 0, prev_end) + 1
        if text[prev_start:prev_end].strip().startswith("//"):
            start = prev_start
        else:
            break
    return start


def _shell_object_start(text: str, pos: int) -> int:
    """Start of the bare ``json_add_object`` owning the tag at *pos*."""
    idx = text.rfind("\n", 0, pos) + 1
    obj_start = None
    while idx > 0:
        prev_end = idx - 1
        prev_start = text.rfind("\n", 0, prev_end) + 1
        line = text[prev_start:prev_end].strip()
        if line == "json_add_object":
            obj_start = prev_start
            break
        if line and not line.startswith("#"):
            break
        idx = prev_start
    if obj_start is None:
        raise PatchError(
            "init.d: cannot find the json_add_object that owns the plugin tag "
            f"at {_where(text, pos)}"
        )
    start = obj_start
    while start > 0:
        prev_end = start - 1
        prev_start = text.rfind("\n", 0, prev_end) + 1
        if text[prev_start:prev_end].strip().startswith("#"):
            start = prev_start
        else:
            break
    return start


def _taboptions(text: str) -> list[dict]:
    options = []
    for match in TABOPTION_RE.finditer(text):
        if _js_commented(text, match.start()):
            continue
        options.append(
            {
                "section": match.group("section"),
                "form": match.group("form"),
                "key": match.group("key"),
                "match": match,
            }
        )
    return options


def _first_js_match(pattern: re.Pattern, text: str, start: int, end: int):
    for match in pattern.finditer(text, start, end):
        if not _js_commented(text, match.start()):
            return match
    return None


def _remote_tab(text: str):
    options = _taboptions(text)
    remotes = [item for item in options if item["key"] == "remote_dns"]
    if len(remotes) != 1:
        detail = f"expected exactly one remote_dns taboption, found {len(remotes)}"
        if remotes:
            detail += f" ({_summary(text, [item['match'] for item in remotes])})"
        raise PatchError(f"basic.js: {detail}")
    remote = remotes[0]
    if remote["section"] != "basic" or remote["form"] != "DynamicList":
        raise PatchError(
            "basic.js: remote_dns changed meaning; expected basic/DynamicList, got "
            f"{remote['section']}/{remote['form']} ({_where(text, remote['match'].start())})"
        )
    later = [item for item in options if item["match"].start() > remote["match"].start()]
    block_end = min((item["match"].start() for item in later), default=len(text))
    return remote, block_end


def _doh_presets(indent: str, quote: str) -> str:
    return (
        f"{indent}o.value({quote}{DOH_URL}{quote}, _('Tencent Public DNS (DNS over HTTPS)'));\n"
        f"{indent}o.value({quote}{ALIDNS_DOH_URL}{quote}, _('Aliyun Public DNS (DNS over HTTPS)'));\n"
        f"{indent}o.default = {quote}{DOH_URL}{quote};\n"
    )


def _backup_option(indent: str) -> str:
    values = (
        "tls://1.1.1.1",
        "tls://1.0.0.1",
        "tls://8.8.8.8",
        "tls://8.8.4.4",
        "tls://9.9.9.9",
        "tls://149.112.112.112",
        "tls://208.67.222.222",
        "tls://208.67.220.220",
    )
    labels = (
        "CloudFlare Public DNS (1.1.1.1)",
        "CloudFlare Public DNS (1.0.0.1)",
        "Google Public DNS (8.8.8.8)",
        "Google Public DNS (8.8.4.4)",
        "Quad9 Public DNS (9.9.9.9)",
        "Quad9 Public DNS (149.112.112.112)",
        "Cisco Public DNS (208.67.222.222)",
        "Cisco Public DNS (208.67.220.220)",
    )
    lines = [
        f"{indent}o = s.taboption('basic', form.DynamicList, 'remote_dns_backup', _('{BACKUP_LABEL}'));"
    ]
    lines += [f"{indent}o.value('{value}', _('{label}'));" for value, label in zip(values, labels)]
    lines += [
        f"{indent}o.value('{DOH_URL}', _('Tencent Public DNS (DNS over HTTPS)'));",
        f"{indent}o.value('{ALIDNS_DOH_URL}', _('Aliyun Public DNS (DNS over HTTPS)'));",
        f"{indent}o.depends('configfile', '/var/etc/mosdns.json');",
    ]
    return "\n".join(lines) + "\n"


def _patch_doh(text: str) -> str:
    remote, block_end = _remote_tab(text)
    start = remote["match"].start()
    if _first_js_match(DOH_DEFAULT_RE, text, start, block_end):
        return text
    default = _first_js_match(TLS_DEFAULT_RE, text, start, block_end)
    if default is None:
        raise PatchError(
            "basic.js: remote_dns block has neither the DoH default nor the "
            f"tls://8.8.8.8 default to replace; actual block:\n{text[start:block_end]}"
        )
    return text[: default.start()] + _doh_presets(default.group("indent"), default.group("q")) + text[default.end():]


def _ensure_backup_option(text: str) -> str:
    options = _taboptions(text)
    existing = [item for item in options if item["key"] == "remote_dns_backup"]
    if existing:
        if len(existing) > 1:
            raise PatchError(
                "basic.js: remote_dns_backup is declared "
                f"{len(existing)} times ({_summary(text, [item['match'] for item in existing])})"
            )
        item = existing[0]
        if item["section"] != "basic" or item["form"] != "DynamicList":
            raise PatchError(
                "basic.js: remote_dns_backup already exists with different semantics; "
                f"expected basic/DynamicList, got {item['section']}/{item['form']} "
                f"({_where(text, item['match'].start())})"
            )
        return text

    remote, _ = _remote_tab(text)
    options = _taboptions(text)
    later = sorted(
        (item for item in options if item["match"].start() > remote["match"].start()),
        key=lambda item: item["match"].start(),
    )
    if not later:
        raise PatchError(
            "basic.js: cannot place remote_dns_backup: remote_dns is the last taboption "
            f"({_where(text, remote['match'].start())})"
        )
    following = later[0]
    if following["section"] != "basic":
        raise PatchError(
            "basic.js: cannot place remote_dns_backup without guessing: remote_dns is the "
            f"last taboption in the basic section ({_where(text, following['match'].start())})"
        )
    insert_at = _js_insert_point(text, following["match"].start())
    return (
        text[:insert_at]
        + _backup_option(_indent_at(text, following["match"].start()))
        + "\n"
        + text[insert_at:]
    )


def _check_basic(text: str) -> None:
    problems = []
    options = _taboptions(text)
    remotes = [item for item in options if item["key"] == "remote_dns"]
    backups = [item for item in options if item["key"] == "remote_dns_backup"]
    if len(remotes) != 1:
        detail = f"remote_dns taboption count is {len(remotes)}, expected 1"
        if remotes:
            detail += f" ({_summary(text, [item['match'] for item in remotes])})"
        problems.append(detail)
    else:
        remote = remotes[0]
        if remote["section"] != "basic" or remote["form"] != "DynamicList":
            problems.append(
                f"remote_dns is {remote['section']}/{remote['form']}, expected basic/DynamicList "
                f"({_where(text, remote['match'].start())})"
            )
        start = remote["match"].start()
        later = [item for item in options if item["match"].start() > start]
        end = min((item["match"].start() for item in later), default=len(text))
        if _first_js_match(DOH_DEFAULT_RE, text, start, end) is None:
            problems.append(
                "remote_dns block lost the DoH default; block:\n" + text[start:end]
            )
    if len(backups) != 1:
        detail = f"remote_dns_backup taboption count is {len(backups)}, expected 1"
        if backups:
            detail += f" ({_summary(text, [item['match'] for item in backups])})"
        problems.append(detail)
    elif backups[0]["section"] != "basic" or backups[0]["form"] != "DynamicList":
        problems.append(
            f"remote_dns_backup is {backups[0]['section']}/{backups[0]['form']}, "
            f"expected basic/DynamicList ({_where(text, backups[0]['match'].start())})"
        )
    if problems:
        raise PatchError("basic.js: post-check failed: " + "; ".join(problems))


def _config_gets(text: str, option: str) -> list[re.Match]:
    return [match for match in CONFIG_GET_RE.finditer(text) if match.group("option") == option]


def _ensure_remote_default(text: str) -> str:
    matches = _config_gets(text, "remote_dns")
    if len(matches) != 1:
        detail = f"expected exactly one config_get remote_dns, found {len(matches)}"
        if matches:
            detail += f" ({_summary(text, matches)})"
        raise PatchError(f"init.d: {detail}")
    match = matches[0]
    rest = match.group("rest")
    quote = '"'
    if rest.strip():
        default = DEFAULT_VALUE_RE.match(rest)
        if default is None:
            raise PatchError(
                "init.d: config_get remote_dns has a non-literal default "
                f"({_where(text, match.start())})"
            )
        if default.group("value").strip() == DOH_URL:
            return text
        quote = default.group("q")
    line = (
        f'{match.group("indent")}config_get {match.group("var")} '
        f'{match.group("section")} {match.group("option")} {quote}{DOH_URL}{quote}'
    )
    return text[: match.start()] + line + text[match.end():]


def _ensure_backup_get(text: str) -> str:
    existing = _config_gets(text, "remote_dns_backup")
    if len(existing) > 1:
        raise PatchError(
            "init.d: config_get remote_dns_backup appears "
            f"{len(existing)} times ({_summary(text, existing)})"
        )
    if existing:
        return text
    anchor = _config_gets(text, "remote_dns")
    if len(anchor) != 1:
        raise PatchError(
            "init.d: cannot place config_get remote_dns_backup: "
            f"config_get remote_dns count is {len(anchor)}"
        )
    match = anchor[0]
    line = f'{match.group("indent")}config_get remote_dns_backup $1 remote_dns_backup ""'
    return text[: match.end()] + "\n" + line + text[match.end():]


def _tags(text: str) -> list[dict]:
    matches = [match for match in TAG_RE.finditer(text) if not _shell_commented(text, match.start())]
    tags = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        type_match = TYPE_RE.search(text, match.end(), end)
        tags.append(
            {
                "tag": match.group("tag"),
                "type": type_match.group("type") if type_match else None,
                "match": match,
            }
        )
    return tags


def _tag_summary(tags: list[dict]) -> str:
    return ", ".join(f"{item['tag']}({item['type']})" for item in tags) or "none"


def _ensure_backup_plugin(text: str) -> str:
    tags = _tags(text)
    backup = [item for item in tags if item["tag"] == BACKUP_TAG]
    sequence = [item for item in tags if item["tag"] == BACKUP_SEQ_TAG]
    if backup or sequence:
        problems = []
        if len(backup) != 1:
            detail = f"{BACKUP_TAG} tag count is {len(backup)}, expected 1"
            if backup:
                detail += f" ({_summary(text, [item['match'] for item in backup])})"
            problems.append(detail)
        elif backup[0]["type"] != "forward":
            problems.append(
                f"{BACKUP_TAG} has type {backup[0]['type']!r}, expected 'forward' "
                f"({_where(text, backup[0]['match'].start())})"
            )
        if len(sequence) != 1:
            detail = f"{BACKUP_SEQ_TAG} tag count is {len(sequence)}, expected 1"
            if sequence:
                detail += f" ({_summary(text, [item['match'] for item in sequence])})"
            problems.append(detail)
        elif sequence[0]["type"] != "sequence":
            problems.append(
                f"{BACKUP_SEQ_TAG} has type {sequence[0]['type']!r}, expected 'sequence' "
                f"({_where(text, sequence[0]['match'].start())})"
            )
        if problems:
            raise PatchError(
                "init.d: existing backup upstream conflicts with the patch: " + "; ".join(problems)
            )
        return text

    anchors = [item for item in tags if item["tag"] == "forward_stream_media"] or [
        item for item in tags if item["tag"] == "fallback"
    ]
    if not anchors:
        raise PatchError(
            "init.d: neither forward_stream_media nor fallback plugin tag exists, so the "
            f"backup upstream cannot be placed. Plugin tags found: {_tag_summary(tags)}"
        )
    if len(anchors) > 1:
        raise PatchError(
            f"init.d: anchor tag {anchors[0]['tag']!r} appears {len(anchors)} times "
            f"({_summary(text, [item['match'] for item in anchors])})"
        )
    insert_at = _shell_object_start(text, anchors[0]["match"].start())
    return text[:insert_at] + _backup_plugin() + text[insert_at:]


def _backup_plugin() -> str:
    return (
        "\t# plugin: forward_remote_backup\n"
        '\t[ -n "$remote_dns_backup" ] && {\n'
        "\t\tjson_add_object\n"
        f'\t\tjson_add_string "tag" "{BACKUP_TAG}"\n'
        '\t\tjson_add_string "type" "forward"\n'
        '\t\tjson_add_object "args"\n'
        '\t\tjson_add_int "concurrent" "$concurrent"\n'
        '\t\tjson_add_array "upstreams"\n'
        "\t\tfor addr in $remote_dns_backup; do\n"
        "\t\t\tenable_http3=0\n"
        '\t\t\tif echo "$addr" | grep -q "^h3://"; then\n'
        "\t\t\t\tenable_http3=1\n"
        "\t\t\t\taddr=$(echo $addr | sed 's/h3:\\/\\//https:\\/\\//g')\n"
        "\t\t\tfi\n"
        "\t\t\tjson_add_object\n"
        '\t\t\tjson_add_string "addr" "$addr"\n'
        '\t\t\tjson_add_string "bootstrap" "$bootstrap_dns"\n'
        '\t\t\tjson_add_boolean "enable_pipeline" "$enable_pipeline"\n'
        '\t\t\tjson_add_boolean "insecure_skip_verify" "$insecure_skip_verify"\n'
        '\t\t\tjson_add_int "idle_timeout" "$idle_timeout"\n'
        '\t\t\t[ "$enable_http3" -eq 1 ] && json_add_boolean "enable_http3" "1"\n'
        "\t\t\tjson_close_object\n"
        "\t\tdone\n"
        "\t\tjson_close_array\n"
        "\t\tjson_close_object\n"
        "\t\tjson_close_object\n"
        "\t\t# plugin: forward_remote_backup_upstream\n"
        "\t\tjson_add_object\n"
        f'\t\tjson_add_string "tag" "{BACKUP_SEQ_TAG}"\n'
        '\t\tjson_add_string "type" "sequence"\n'
        '\t\tjson_add_array "args"\n'
        '\t\t[ "$prefer_ipv4" -eq 1 ] && {\n'
        "\t\t\tjson_add_object\n"
        '\t\t\tjson_add_string "exec" "prefer_ipv4"\n'
        "\t\t\tjson_close_object\n"
        "\t\t}\n"
        '\t\t[ "$enable_ecs_remote" -eq 1 ] && {\n'
        "\t\t\tjson_add_object\n"
        '\t\t\tjson_add_string "exec" "ecs $remote_ecs_ip"\n'
        "\t\t\tjson_close_object\n"
        "\t\t}\n"
        "\t\tjson_add_object\n"
        f'\t\tjson_add_string "exec" "\\${BACKUP_TAG}"\n'
        "\t\tjson_close_object\n"
        "\t\tjson_close_array\n"
        "\t\tjson_close_object\n"
        "\t}\n"
    )


def _secondary_matches(text: str) -> tuple[list[re.Match], int, int]:
    tags = _tags(text)
    fallback = [item for item in tags if item["tag"] == "fallback"]
    if len(fallback) != 1:
        detail = f"expected exactly one fallback plugin tag, found {len(fallback)}"
        if fallback:
            detail += f" ({_summary(text, [item['match'] for item in fallback])})"
        raise PatchError(f"init.d: {detail}")
    block_start = fallback[0]["match"].end()
    later = [item for item in tags if item["match"].start() > fallback[0]["match"].start()]
    block_end = min((item["match"].start() for item in later), default=len(text))
    matches = [
        match
        for match in SECONDARY_RE.finditer(text, block_start, block_end)
        if not _shell_commented(text, match.start())
    ]
    return matches, block_start, block_end


def _ensure_secondary(text: str) -> str:
    matches, block_start, block_end = _secondary_matches(text)
    new = [match for match in matches if match.group("value") == BACKUP_SEQ_TAG]
    if new:
        if len(matches) != 1:
            raise PatchError(
                "init.d: fallback has extra secondary assignments besides the backup one. "
                f"Actual block:\n{text[block_start:block_end]}"
            )
        return text
    unconditional = [match for match in matches if not match.group("prefix").strip()]
    if len(matches) != 1 or len(unconditional) != 1:
        raise PatchError(
            "init.d: fallback plugin must have exactly one unconditional secondary "
            f"line to convert; found {len(matches)} assignment(s), "
            f"{len(unconditional)} unconditional. Actual block:\n{text[block_start:block_end]}"
        )
    match = unconditional[0]
    # Keep whatever tag the fallback currently points at as the non-backup
    # branch, so renaming the primary upstream does not require a code change.
    old_tag = match.group("value")
    line = (
        f'{match.group("indent")}[ -n "$remote_dns_backup" ] && '
        f'json_add_string "secondary" "{BACKUP_SEQ_TAG}" || '
        f'json_add_string "secondary" "{old_tag}"'
    )
    return text[: match.start()] + line + text[match.end():]


def _check_init(text: str) -> None:
    problems = []
    remotes = _config_gets(text, "remote_dns")
    if len(remotes) != 1:
        detail = f"config_get remote_dns count is {len(remotes)}, expected 1"
        if remotes:
            detail += f" ({_summary(text, remotes)})"
        problems.append(detail)
    else:
        default = DEFAULT_VALUE_RE.match(remotes[0].group("rest"))
        if default is None or default.group("value").strip() != DOH_URL:
            problems.append(
                "config_get remote_dns default is not the DoH endpoint "
                f"({_where(text, remotes[0].start())})"
            )
    backup_gets = _config_gets(text, "remote_dns_backup")
    if len(backup_gets) != 1:
        detail = f"config_get remote_dns_backup count is {len(backup_gets)}, expected 1"
        if backup_gets:
            detail += f" ({_summary(text, backup_gets)})"
        problems.append(detail)

    tags = _tags(text)
    backup = [item for item in tags if item["tag"] == BACKUP_TAG]
    sequence = [item for item in tags if item["tag"] == BACKUP_SEQ_TAG]
    if len(backup) != 1:
        detail = f"{BACKUP_TAG} tag count is {len(backup)}, expected 1"
        if backup:
            detail += f" ({_summary(text, [item['match'] for item in backup])})"
        problems.append(detail)
    elif backup[0]["type"] != "forward":
        problems.append(
            f"{BACKUP_TAG} type is {backup[0]['type']!r}, expected 'forward' "
            f"({_where(text, backup[0]['match'].start())})"
        )
    if len(sequence) != 1:
        detail = f"{BACKUP_SEQ_TAG} tag count is {len(sequence)}, expected 1"
        if sequence:
            detail += f" ({_summary(text, [item['match'] for item in sequence])})"
        problems.append(detail)
    elif sequence[0]["type"] != "sequence":
        problems.append(
            f"{BACKUP_SEQ_TAG} type is {sequence[0]['type']!r}, expected 'sequence' "
            f"({_where(text, sequence[0]['match'].start())})"
        )

    matches, block_start, block_end = _secondary_matches(text)
    new = [match for match in matches if match.group("value") == BACKUP_SEQ_TAG]
    if len(matches) != 1 or len(new) != 1:
        problems.append(
            f"expected exactly one fallback secondary pointing at {BACKUP_SEQ_TAG}, "
            f"found {len(matches)} assignment(s). Actual block:\n{text[block_start:block_end]}"
        )

    if problems:
        raise PatchError("init.d: post-check failed: " + "; ".join(problems))


def _ensure_translation(path: Path, translated: bool) -> bool:
    """Add the Yun-only label to a gettext template or Simplified Chinese catalog."""
    if not path.is_file():
        raise PatchError(f"missing translation catalog: {path}")
    text = path.read_text(encoding="utf-8")
    escaped = re.escape(BACKUP_LABEL)
    entry_re = re.compile(
        rf'(?m)^msgid "{escaped}"\nmsgstr "(?P<translation>(?:[^"\\]|\\.)*)"[ \t]*$'
    )
    match = entry_re.search(text)
    if match:
        expected = BACKUP_LABEL_ZH if translated else ""
        if match.group("translation") != expected:
            raise PatchError(
                f"{path}: {BACKUP_LABEL!r} has unexpected translation "
                f"{match.group('translation')!r}; refusing to overwrite it"
            )
        return False
    if f'msgid "{BACKUP_LABEL}"' in text:
        raise PatchError(f"{path}: {BACKUP_LABEL!r} exists but is not a simple msgid/msgstr entry")
    entry = (
        f'\n#: htdocs/luci-static/resources/view/mosdns/basic.js\n'
        f'msgid "{BACKUP_LABEL}"\n'
        f'msgstr "{BACKUP_LABEL_ZH if translated else ""}"\n'
    )
    separator = "" if text.endswith("\n") else "\n"
    path.write_text(text + separator + entry, encoding="utf-8")
    return True


def set_po_version(package_dir: Path, version: str) -> bool:
    """Set PKG_PO_VERSION before luci.mk evaluates translation packages."""
    if not re.fullmatch(r"[0-9][A-Za-z0-9.+_~:-]*-r[0-9]+", version):
        raise PatchError(f"invalid LuCI translation version: {version}")
    makefile = package_dir / "Makefile"
    if not makefile.is_file():
        raise PatchError(f"missing {makefile}")
    text = makefile.read_text(encoding="utf-8")
    include = re.search(r"(?m)^include\s+\S*luci\.mk\s*$", text)
    if not include:
        raise PatchError(f"{makefile}: cannot find include ...luci.mk")
    text = re.sub(r"(?m)^PKG_PO_VERSION\s*[:?+]?=.*\n?", "", text)
    include = re.search(r"(?m)^include\s+\S*luci\.mk\s*$", text)
    assert include is not None
    updated = text[:include.start()] + f"PKG_PO_VERSION:={version}\n" + text[include.start():]
    if updated == makefile.read_text(encoding="utf-8"):
        return False
    makefile.write_text(updated, encoding="utf-8")
    return True


def patch(package_dir: Path) -> None:
    basic = package_dir / BASIC_JS
    if not basic.is_file():
        raise PatchError(f"missing {basic}")
    original = basic.read_text(encoding="utf-8")
    text = _ensure_backup_option(_patch_doh(original))
    _check_basic(text)
    basic.write_text(text, encoding="utf-8")
    print(f"{'patched' if text != original else 'already patched'}: {basic}")

    init = package_dir / INIT_SCRIPT
    if not init.is_file():
        raise PatchError(f"missing {init}")
    original = init.read_text(encoding="utf-8")
    text = _ensure_secondary(
        _ensure_backup_plugin(_ensure_backup_get(_ensure_remote_default(original)))
    )
    _check_init(text)
    init.write_text(text, encoding="utf-8")
    print(f"{'patched' if text != original else 'already patched'}: {init}")

    for relative, translated in ((POT_FILE, False), (ZH_CN_PO, True)):
        catalog = package_dir / relative
        changed = _ensure_translation(catalog, translated)
        print(f"{'patched' if changed else 'already patched'}: {catalog}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("package_dir", type=Path)
    parser.add_argument("--po-version")
    args = parser.parse_args()
    try:
        patch(args.package_dir)
        if args.po_version:
            changed = set_po_version(args.package_dir, args.po_version)
            print(f"{'set' if changed else 'already set'}: PKG_PO_VERSION={args.po_version}")
    except PatchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
