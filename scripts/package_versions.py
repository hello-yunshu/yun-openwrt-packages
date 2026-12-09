#!/usr/bin/env python3
"""Shared Yun package-version calculations.

``packageVersion`` in source-lock.json is the upstream version without the
packaging release.  Packages with a local revision expose
``<upstream-version>.<revision>`` as their package version.  In ``release``
mode the upstream ``PKG_RELEASE`` is preserved and appended only for display
and provenance, e.g. ``5.3.4.1-r15``.
"""

from __future__ import annotations

import re


def effective_package_version(source_version: str, package_meta: dict) -> str:
    """Return the package version before the ``-rN`` packaging suffix."""
    revision = package_meta.get("localRevision")
    return f"{source_version}.{revision}" if revision else source_version


def display_package_version(source_version: str, source_release: str | None,
                            package_meta: dict) -> str:
    """Return the human-readable version, including a preserved upstream release."""
    version = effective_package_version(source_version, package_meta)
    if package_meta.get("localRevisionMode", "version") != "release":
        return version
    if not isinstance(source_release, str) or not re.fullmatch(r"[0-9]+", source_release):
        name = package_meta.get("name", "package")
        raise ValueError(f"{name}: release-mode package requires a numeric packageRelease in source-lock.json")
    return f"{version}-r{source_release}"
