#!/usr/bin/env python3
"""Refresh metadata/source-lock.json from the newest stable upstream releases.

The feed build consumes immutable commit SHAs and release identities from
metadata/source-lock.json.  The authoritative package set comes from
metadata/mainstream-support.json; each support package must already have a lock
entry (repository, path, and optionally track) or the refresh fails closed.  The
script resolves each "release"-tracked package to its newest non-draft,
non-prerelease GitHub Release, pins the tag to its commit, and reads the package
version from its Makefile or repository-root VERSION at that commit.
"rill-release" packages follow the
qualified Rill Runtime commit, "pinned" packages are left untouched, and Rill
Runtime itself is validated from the immutable qualification manifest published
with its release.  Nothing is written unless --write is supplied.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import posixpath
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOCK = ROOT / "metadata/source-lock.json"

RILL_REPOSITORY = "https://github.com/hello-yunshu/rill-openwrt-packages"
RILL_SLUG = "hello-yunshu/rill-openwrt-packages"
RILL_TAG = re.compile(r"^v[0-9]+\.[0-9]+\.[0-9]+-r[0-9]+$")
SHA1 = re.compile(r"^[0-9a-f]{40}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
VERSION_TOKEN = re.compile(r"[0-9][A-Za-z0-9._+~\-]*")

VERSION_FILE_NAMES = ("VERSION", "VERSION.txt")
ASSIGNMENT = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*(?::=|\?=|\+=|=)\s*(.*?)\s*$")
INCLUDE_DIRECTIVE = re.compile(r"^\s*include\s+(.+?)\s*$")
VARIABLE_REFERENCE = re.compile(r"\$(?:[({])([A-Za-z_][A-Za-z0-9_]*)(?:[)}])")
VERSION_FILE_HINT = re.compile(r"VERSION_FILE|VERSION\.txt|\bVERSION\b")
SHELL_FILE_READER = re.compile(r"\b(?:cat|sed|awk|head|tail|tr|cut)\b")
SYSTEM_INCLUDE_MARKERS = (
    "$(TOPDIR)", "${TOPDIR}",
    "$(INCLUDE_DIR)", "${INCLUDE_DIR}",
    "$(STAGING_DIR)", "${STAGING_DIR}",
)

DEFAULT_SUPPORT = ROOT / "metadata/mainstream-support.json"

RILL_RUNTIME = "rill-runtime"
TRACKS = ("release", "rill-release", "pinned")


def run_command(args: list[str], cwd: Path | None = None) -> str:
    """Run a non-interactive command and return stdout."""
    completed = subprocess.run(
        args,
        cwd=str(cwd) if cwd is not None else None,
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout


def slug_from_repository(repository: str) -> str:
    """Return the owner/repo slug for a GitHub HTTPS repository URL."""
    prefix = "https://github.com/"
    if not repository.startswith(prefix):
        raise ValueError(f"unsupported GitHub repository URL: {repository}")
    return repository[len(prefix):].removesuffix(".git").strip("/")


def load_support_packages(path: Path = DEFAULT_SUPPORT) -> dict[str, dict]:
    """Return the authoritative support-matrix package map, preserving order."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    packages = data.get("packages")
    if not isinstance(packages, dict) or not packages:
        raise ValueError("mainstream support matrix does not declare any packages")
    return packages


def _default_track(metadata: dict, repository) -> str:
    """Infer the default tracking mode from support metadata and source repo."""
    if metadata.get("rillRuntime") == "manager-only":
        return "rill-release"
    # Any package sourced from the Rill repository follows the qualified
    # Runtime commit unless it explicitly opts into its own release stream.
    if isinstance(repository, str) and repository.removesuffix(".git") == RILL_REPOSITORY:
        return "rill-release"
    return "release"


def fetch_releases(slug: str, runner=run_command) -> list[dict]:
    """Return the newest GitHub Releases for a repository slug."""
    output = runner(["gh", "api", f"repos/{slug}/releases?per_page=30"])
    releases = json.loads(output)
    if not isinstance(releases, list):
        raise ValueError(f"unexpected GitHub releases response for {slug}")
    return releases


def select_latest_stable(releases: list[dict], tag_pattern: re.Pattern | None = None) -> dict:
    """Return the newest release that is neither a draft nor a prerelease."""
    for release in releases:
        if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
            continue
        tag = release.get("tag_name")
        if not isinstance(tag, str) or not tag:
            continue
        if tag_pattern is not None and not tag_pattern.fullmatch(tag):
            continue
        return release
    raise ValueError("no stable GitHub Release is available")


def resolve_tag_commit(repository: str, tag: str, runner=run_command) -> str:
    """Resolve an upstream tag to the commit it peels to."""
    output = runner([
        "git", "ls-remote", "--tags", repository,
        f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}",
    ])
    direct = None
    peeled = None
    for line in output.splitlines():
        fields = line.split()
        if len(fields) != 2:
            continue
        sha, ref = fields
        if ref == f"refs/tags/{tag}^{{}}":
            peeled = sha
        elif ref == f"refs/tags/{tag}":
            direct = sha
    commit = peeled or direct
    if not commit or not SHA1.fullmatch(commit):
        raise ValueError(f"cannot resolve a 40-character commit for {repository} tag {tag}")
    return commit


class VersionResolutionError(ValueError):
    """Raised when a package version cannot be resolved deterministically."""


class VersionResolution(NamedTuple):
    version: str
    version_file_text: str | None = None
    version_file_name: str | None = None
    includes: tuple[tuple[str, str], ...] = ()
    strategies: tuple[str, ...] = ()
    release: str | None = None


def _assignment_pairs(text: str) -> list[tuple[str, str]]:
    pairs = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = ASSIGNMENT.fullmatch(line)
        if match:
            pairs.append((match.group(1), match.group(2).strip()))
    return pairs


def _clean_include_target(target: str) -> str | None:
    cleaned = re.sub(r"\$[({][^)}]*[)}]", "", target).strip().strip('"').rstrip("/")
    if not cleaned.endswith(".mk") or ".." in Path(cleaned).parts:
        return None
    return Path(cleaned).name


def _local_include_names(text: str) -> list[str]:
    names = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line.startswith("include "):
            continue
        match = INCLUDE_DIRECTIVE.fullmatch(line)
        if not match:
            continue
        target = match.group(1).strip()
        if any(marker in target for marker in SYSTEM_INCLUDE_MARKERS):
            # System includes are not package source.  A package-version
            # include may still point at the repository root, so keep it.
            if "package-version.mk" not in target:
                continue
        name = _clean_include_target(target)
        if name:
            names.append(name)
    return names


def _load_include_texts(makefile: str, read_include: Callable[[str], str | None] | None,
                        attempted: list[str]) -> list[tuple[str, str]]:
    include_texts: list[tuple[str, str]] = []
    pending = _local_include_names(makefile)
    seen: set[str] = set()
    while pending and len(seen) < 8:
        name = pending.pop(0)
        if name in seen:
            continue
        seen.add(name)
        text = read_include(name) if read_include is not None else None
        if text is None:
            if "package-version" in name:
                raise VersionResolutionError(
                    f"Makefile includes {name} but it could not be read"
                )
            continue
        include_texts.append((name, text))
        pending.extend(_local_include_names(text))
    if include_texts:
        attempted.append("included .mk: " + ", ".join(name for name, _ in include_texts))
    return include_texts


def _expand_variables(value: str, variables: dict[str, str], depth: int = 0) -> str:
    if depth > 10:
        return value

    def replace(match: re.Match) -> str:
        name = match.group(1)
        if name in variables:
            return _expand_variables(variables[name], variables, depth + 1)
        return match.group(0)

    return VARIABLE_REFERENCE.sub(replace, value)


def _references_version_file(value: str) -> bool:
    if not VERSION_FILE_HINT.search(value):
        return False
    if SHELL_FILE_READER.search(value):
        return True
    return "VERSION_FILE" in value or "VERSION.txt" in value or bool(
        re.search(r"""["']VERSION(?:\.txt)?["']""", value)
    )


def _normalize_version(text: str) -> str:
    version = text.strip()
    if not VERSION_TOKEN.fullmatch(version):
        raise VersionResolutionError(
            f"VERSION content {version!r} is not a single package version"
        )
    return re.sub(r"-rc\.", "_rc", version)


def _resolve_version_value(value: str, variables: dict[str, str],
                           read_version_file: Callable[[], tuple[str, str] | None],
                           attempted: list[str]) -> tuple[str, str | None, str | None]:
    expanded = _expand_variables(value, variables)
    if _references_version_file(expanded):
        version_file = read_version_file()
        if version_file is None:
            raise VersionResolutionError(
                "PKG_VERSION references a VERSION file but no VERSION or VERSION.txt was found"
            )
        name, text = version_file
        attempted.append(f"{name} file")
        return _normalize_version(text), text, name
    if "$" in expanded:
        raise VersionResolutionError(
            f"unsupported dynamic PKG_VERSION expression: {value!r}"
        )
    return _normalize_version(expanded), None, None


def _resolve_pkg_version(makefile: str,
                         read_version_file: Callable[[], tuple[str, str] | None],
                         read_include: Callable[[str], str | None] | None,
                         extra_variables: dict[str, str] | None = None) -> VersionResolution:
    attempted = ["inline PKG_VERSION"]
    include_texts = _load_include_texts(makefile, read_include, attempted)
    texts = [makefile] + [text for _, text in include_texts]
    variables: dict[str, str] = dict(extra_variables or {})
    pkg_versions: list[str] = []
    for text in texts:
        for name, value in _assignment_pairs(text):
            variables[name] = value
            if name == "PKG_VERSION":
                pkg_versions.append(value)
    if pkg_versions:
        distinct = list(dict.fromkeys(pkg_versions))
        if len(distinct) > 1:
            raise VersionResolutionError(
                f"conflicting PKG_VERSION definitions {distinct}; "
                f"tried {', '.join(attempted)}"
            )
        raw = distinct[0]
        explicit = True
    elif isinstance(extra_variables, dict) and "PKG_SRC_VERSION" in extra_variables:
        # LuCI recipes without an explicit PKG_VERSION derive it from git
        # history (findrev). The pinned derived version is supplied as a
        # PKG_SRC_VERSION override so resolution stays deterministic without a
        # .git directory in the staged package tree.
        raw = extra_variables["PKG_SRC_VERSION"]
        explicit = False
        attempted.append("PKG_SRC_VERSION override")
    elif "PKG_SOURCE_VERSION" in variables:
        raw = variables["PKG_SOURCE_VERSION"]
        explicit = False
        attempted.append("PKG_SOURCE_VERSION")
    else:
        attempted.extend(("PKG_SOURCE_VERSION", "VERSION/VERSION.txt"))
        raise VersionResolutionError(
            "no package version definition found; tried " + ", ".join(attempted)
        )
    version, original, version_file_name = _resolve_version_value(
        raw, variables, read_version_file, attempted
    )
    if not explicit and SHA1.fullmatch(version):
        raise VersionResolutionError(
            "PKG_SOURCE_VERSION is an immutable commit, not a package version; "
            "define PKG_VERSION or a VERSION file"
        )
    raw_release = variables.get("PKG_RELEASE", "").strip()
    release = raw_release if re.fullmatch(r"[0-9]+", raw_release) else None
    return VersionResolution(
        version=version,
        version_file_text=original,
        version_file_name=version_file_name,
        includes=tuple(include_texts),
        strategies=tuple(attempted),
        release=release,
    )


def resolve_pkg_version(makefile: str,
                        read_version_file: Callable[[], tuple[str, str] | None],
                        read_include: Callable[[str], str | None] | None = None,
                        context: str = "",
                        extra_variables: dict[str, str] | None = None) -> VersionResolution:
    """Resolve a package version from the Makefile and local version inputs."""
    try:
        return _resolve_pkg_version(makefile, read_version_file, read_include, extra_variables)
    except VersionResolutionError as error:
        if context:
            raise VersionResolutionError(f"{context}: {error}") from error
        raise


def sdk_linux_version(sdk_root: Path) -> str:
    """Read the kernel version baked into the OpenWrt SDK tree."""
    sdk_root = Path(sdk_root)
    for release_file in sorted((sdk_root / "build_dir").glob("target-*/linux-*/linux-*/include/config/kernel.release")):
        text = release_file.read_text(encoding="utf-8").strip()
        if text:
            return text
    generic = sdk_root / "target/linux/generic"
    patchver = None
    for target_mk in sorted((sdk_root / "target/linux").glob("*/Makefile")):
        match = re.search(r"^KERNEL_PATCHVER\s*:?=\s*(\S+)", target_mk.read_text(encoding="utf-8"), re.M)
        if match:
            patchver = match.group(1)
            break
    candidates = [generic / f"kernel-{patchver}"] if patchver else sorted(generic.glob("kernel-*"))
    found = []
    for path in candidates:
        if not path.is_file():
            continue
        match = re.search(r"^LINUX_VERSION-([0-9.]+)\s*=\s*\.(\d+)", path.read_text(encoding="utf-8"), re.M)
        if match:
            found.append(f"{match.group(1)}.{match.group(2)}")
    if not found:
        raise VersionResolutionError(f"cannot determine LINUX_VERSION from SDK {sdk_root}")
    return max(found, key=lambda item: tuple(int(part) for part in item.split(".") if part.isdigit()))


def staged_source_version(source_tree: Path, path: str, sdk_root: Path | None,
                          sdk_package: Path | None = None,
                          package_name: str | None = None,
                          extra_variables: dict[str, str] | None = None) -> str:
    source_tree = Path(source_tree)
    source_package = source_tree / path
    context = f"package={package_name or 'unknown'} source_tree={source_tree} path={path}"
    makefile_path = source_package / "Makefile"
    if not makefile_path.is_file():
        raise VersionResolutionError(f"{context}: Makefile not found at {makefile_path}")
    makefile = makefile_path.read_text(encoding="utf-8")
    include_paths: dict[str, str] = {}

    def read_include(name: str) -> str | None:
        for base in (source_package, source_tree):
            candidate = base / name
            if candidate.is_file():
                text = candidate.read_text(encoding="utf-8")
                include_paths[name] = text
                return text
        return None

    def read_version_file() -> tuple[str, str] | None:
        for base in (source_package, source_tree):
            for filename in VERSION_FILE_NAMES:
                candidate = base / filename
                if candidate.is_file():
                    return filename, candidate.read_text(encoding="utf-8")
        return None

    merged_variables: dict[str, str] = dict(extra_variables or {})
    if sdk_root is not None:
        try:
            merged_variables["LINUX_VERSION"] = sdk_linux_version(Path(sdk_root))
        except VersionResolutionError:
            pass
    resolution = resolve_pkg_version(
        makefile, read_version_file, read_include, context=context,
        extra_variables=merged_variables,
    )
    if sdk_package is not None:
        sdk_package = Path(sdk_package)
        for name, _text in resolution.includes:
            target = sdk_package / name
            if target.is_symlink():
                target.unlink()
            target.write_text(include_paths[name], encoding="utf-8")
        if resolution.version_file_text is not None and resolution.version_file_name:
            target = sdk_package / resolution.version_file_name
            if target.is_symlink():
                target.unlink()
            target.write_text(resolution.version_file_text, encoding="utf-8")
    if (resolution.version_file_text is not None and sdk_root is not None
            and source_package == source_tree):
        # Preserve the two legacy lookup locations for the primary recipe.
        for target in (Path(sdk_root) / "VERSION", Path(sdk_root) / "package" / "VERSION"):
            if target.exists() and target.read_text(encoding="utf-8") != resolution.version_file_text:
                raise VersionResolutionError(f"{context}: conflicting VERSION already staged at {target}")
            target.write_text(resolution.version_file_text, encoding="utf-8")
    return resolution.version


def _read_git_file(runner, commit: str, path: str, directory: Path,
                   depth: int = 0) -> str:
    if depth > 8:
        raise VersionResolutionError(f"too many symlink levels while reading {path}")
    tree = runner(["git", "ls-tree", commit, "--", path], cwd=directory)
    lines = tree.strip().splitlines()
    if not lines:
        raise FileNotFoundError(path)
    fields = lines[0].split(None, 3)
    if len(fields) < 4:
        raise FileNotFoundError(path)
    content = runner(["git", "show", f"{commit}:{path}"], cwd=directory)
    if fields[0] == "120000":
        target = content.strip()
        resolved = posixpath.normpath(posixpath.join(posixpath.dirname(path), target))
        return _read_git_file(runner, commit, resolved, directory, depth + 1)
    return content


def read_makefile_resolution(repository: str, commit: str, path: str,
                             runner=run_command) -> VersionResolution:
    """Read version and release inputs from the same immutable upstream commit."""
    if not SHA1.fullmatch(commit):
        raise ValueError(f"invalid immutable commit for {repository}: {commit}")
    package_dir = "" if path in ("", ".") else path.rstrip("/")
    makefile = "Makefile" if not package_dir else f"{package_dir}/Makefile"
    context = f"repository={repository} ref={commit} path={path}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        repository_dir = Path(directory)
        runner(["git", "init", "-q"], cwd=repository_dir)
        runner(["git", "remote", "add", "origin", repository], cwd=repository_dir)
        runner(["git", "fetch", "-q", "--depth", "1", "origin", commit], cwd=repository_dir)
        try:
            makefile_text = _read_git_file(runner, commit, makefile, repository_dir)
        except FileNotFoundError as error:
            raise VersionResolutionError(f"{context}: Makefile not found") from error

        def read_include(name: str) -> str | None:
            candidates = []
            if package_dir:
                candidates.append(posixpath.join(package_dir, name))
            candidates.append(name)
            for candidate in candidates:
                try:
                    return _read_git_file(runner, commit, candidate, repository_dir)
                except FileNotFoundError:
                    continue
            return None

        def read_version_file() -> tuple[str, str] | None:
            bases = [package_dir] if package_dir else []
            bases.append("")
            for base in bases:
                for filename in VERSION_FILE_NAMES:
                    candidate = posixpath.join(base, filename) if base else filename
                    try:
                        return filename, _read_git_file(
                            runner, commit, candidate, repository_dir
                        )
                    except FileNotFoundError:
                        continue
            return None

        return resolve_pkg_version(
            makefile_text, read_version_file, read_include, context=context
        )


def read_makefile_version(repository: str, commit: str, path: str, runner=run_command) -> str:
    """Read only the package version; retained for callers that do not need release."""
    return read_makefile_resolution(repository, commit, path, runner).version


def download_rill_evidence(repository_url: str, tag: str, directory: Path, runner=run_command) -> dict:
    """Download and fingerprint the immutable qualification evidence for a tag."""
    directory = Path(directory)
    runner([
        "gh", "release", "download", tag,
        "--repo", slug_from_repository(repository_url),
        "--pattern", "qualification.json",
        "--pattern", "SHA256SUMS",
        "--dir", str(directory),
    ])
    qualification_file = directory / "qualification.json"
    sums_file = directory / "SHA256SUMS"
    if not qualification_file.is_file() or not sums_file.is_file():
        raise ValueError("Rill release is missing qualification.json or SHA256SUMS")
    return {
        "qualificationSha256": hashlib.sha256(qualification_file.read_bytes()).hexdigest(),
        "sha256SumsSha256": hashlib.sha256(sums_file.read_bytes()).hexdigest(),
        "qualification": json.loads(qualification_file.read_text(encoding="utf-8")),
    }


def validate_rill_qualification(qualification: dict, tag: str) -> tuple[str, str]:
    """Validate a Rill qualification manifest and return (packageCommit, version)."""
    if not isinstance(qualification, dict):
        raise ValueError("Rill qualification manifest is not a JSON object")
    if qualification.get("schemaVersion") != 4:
        raise ValueError("Rill qualification manifest schemaVersion is not 4")
    if qualification.get("qualificationState") != "automated-qualification":
        raise ValueError("Rill qualification manifest is not an automated qualification")
    if qualification.get("releaseEligible") is not True:
        raise ValueError("Rill qualification manifest is not release eligible")
    package = qualification.get("package")
    if not isinstance(package, dict) or package.get("name") != "rill-runtime":
        raise ValueError("Rill qualification manifest is not for rill-runtime")
    commit = qualification.get("packageCommit")
    if not isinstance(commit, str) or not SHA1.fullmatch(commit):
        raise ValueError("Rill qualification manifest has no immutable packageCommit")
    version = package.get("version")
    if not isinstance(version, str) or not version:
        raise ValueError("Rill qualification manifest has no package version")
    expected_tag = f"v{version}-r{package.get('release')}"
    if expected_tag != tag:
        raise ValueError(f"release tag does not match qualified Rill package identity: {tag} != {expected_tag}")
    return commit, version


def _declared_source(metadata: dict, entry: dict | None) -> tuple[str | None, str | None]:
    """Return the source identity declared by the support matrix or the lock.

    The support matrix is the authoritative package inventory, so a new package
    only needs ``repository`` and ``path`` there; the lock entry is optional and
    is created automatically.  If both places declare the same field they must
    agree, otherwise the refresh fails closed instead of silently repointing a
    package at another repository.
    """
    stored = entry if isinstance(entry, dict) else {}
    for field in ("repository", "path"):
        declared = metadata.get(field)
        locked = stored.get(field)
        if declared and locked and declared != locked:
            raise ValueError(
                f"package source {field} disagrees between the support matrix and "
                f"the source lock: {declared!r} != {locked!r}"
            )
    return metadata.get("repository") or stored.get("repository"), metadata.get("path") or stored.get("path")


def _package_identity(entry: dict) -> dict:
    keys = ["repository", "path", "ref", "packageVersion", "state"]
    if entry.get("packageRelease") is not None:
        keys.insert(4, "packageRelease")
    return {key: entry.get(key) for key in keys}


def _apply_package(packages: dict, name: str, repository: str, path: str, ref: str,
                   version: str, changes: list[str], *, release: str | None = None,
                   release_mode: bool = False) -> None:
    desired = {
        "repository": repository,
        "path": path,
        "ref": ref,
        "packageVersion": version,
        "state": "locked",
    }
    if release_mode:
        if release is None:
            raise VersionResolutionError(
                f"{name}: cannot resolve numeric PKG_RELEASE required by release mode"
            )
        desired["packageRelease"] = release
    existing = packages.get(name)
    if existing is None:
        packages[name] = desired
        changes.append(f"{name}: unset -> {ref}")
        return
    if _package_identity(existing) == desired:
        return
    old_ref = existing.get("ref")
    old_version = existing.get("packageVersion")
    if not release_mode:
        existing.pop("packageRelease", None)
    existing.update(desired)
    if old_ref != ref:
        changes.append(f"{name}: {old_ref or 'unset'} -> {ref}")
    elif old_version != version:
        changes.append(f"{name}: {old_version or 'unset'} -> {version}")
    else:
        changes.append(f"{name}: source metadata updated")


def _rill_identity(entry: dict) -> dict:
    keys = (
        "repository", "packageCommit", "releaseTag", "releaseId",
        "qualificationSha256", "sha256SumsSha256", "state",
        "packageVersion", "channel",
        "qualificationRunId", "qualificationRunAttempt",
    )
    return {key: entry.get(key) for key in keys}


def _read_package_version(version_reader, name: str, repository: str, ref: str,
                          path: str) -> str:
    print(
        f"[source-lock] resolving {name}: repository={repository} ref={ref} path={path}",
        file=sys.stderr,
    )
    try:
        return version_reader(repository, ref, path)
    except VersionResolutionError as error:
        raise VersionResolutionError(f"package={name}: {error}") from error
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise VersionResolutionError(
            f"package={name} repository={repository} ref={ref} path={path}: {error}"
        ) from error


def update(lock: dict, release_api=None, tag_resolver=None, version_reader=None,
           rill_downloader=None, support_packages=None,
           support_path: Path = DEFAULT_SUPPORT) -> list[str]:
    """Resolve the newest upstream state and update lock in place.

    The feed package set comes from metadata/mainstream-support.json; the lock
    only supplies each package's repository, path, and optional ``track`` mode.
    A support-matrix package without a lock entry fails closed.  All upstream
    operations are injectable so tests never touch the network or a real
    git/gh checkout.
    """
    release_api = release_api or fetch_releases
    tag_resolver = tag_resolver or resolve_tag_commit
    version_reader = version_reader or read_makefile_resolution
    rill_downloader = rill_downloader or download_rill_evidence

    if support_packages is None:
        support = load_support_packages(support_path)
    elif isinstance(support_packages, dict):
        support = support_packages
    else:
        support = {name: {} for name in support_packages}

    packages = lock.setdefault("packages", {})
    previous_rill = lock.get("rillRuntime") or {}

    for name, metadata in support.items():
        if name == RILL_RUNTIME:
            if not isinstance(lock.get("rillRuntime"), dict):
                raise ValueError(
                    "support matrix package rill-runtime is missing from "
                    "metadata/source-lock.json (rillRuntime)"
                )
            continue
        entry = packages.get(name)
        if not isinstance(entry, dict):
            # A new package needs no lock template: the support matrix alone
            # declares where it comes from and the entry is created below.
            repository, path = _declared_source(metadata, None)
            if not repository or not path:
                raise ValueError(
                    f"support matrix package {name} is missing from metadata/source-lock.json "
                    "and declares no repository/path in the support matrix"
                )

    package_commit = None
    desired_rill = None
    if RILL_RUNTIME in support:
        # Resolve the immutable Runtime release first: packages tracked as
        # "rill-release" are pinned to exactly the commit it qualified.
        rill_release = select_latest_stable(release_api(RILL_SLUG), RILL_TAG)
        rill_tag = rill_release["tag_name"]
        release_id = rill_release.get("id")
        if isinstance(release_id, bool) or not isinstance(release_id, int) or release_id <= 0:
            raise ValueError(f"Rill release {rill_tag} has no numeric release id")
        with tempfile.TemporaryDirectory() as directory:
            evidence = rill_downloader(RILL_REPOSITORY, rill_tag, Path(directory))
        qualification_sha = evidence.get("qualificationSha256")
        sums_sha = evidence.get("sha256SumsSha256")
        if not isinstance(qualification_sha, str) or not SHA256.fullmatch(qualification_sha):
            raise ValueError("Rill qualification.json digest is not a SHA256")
        if not isinstance(sums_sha, str) or not SHA256.fullmatch(sums_sha):
            raise ValueError("Rill SHA256SUMS digest is not a SHA256")
        package_commit, package_version = validate_rill_qualification(
            evidence.get("qualification"), rill_tag
        )
        desired_rill = {
            "repository": RILL_REPOSITORY,
            "packageCommit": package_commit,
            "releaseTag": rill_tag,
            "releaseId": release_id,
            "qualificationSha256": qualification_sha,
            "sha256SumsSha256": sums_sha,
            "state": "locked",
            "reason": f"Stable {rill_tag} release verified automatically from its immutable qualification manifest.",
            "packageVersion": package_version,
            "channel": "stable",
        }
        if previous_rill.get("packageCommit") == package_commit:
            # An unchanged commit keeps the run identity that produced it; a
            # new commit invalidates that identity and drops the stale fields.
            for key in ("qualificationRunId", "qualificationRunAttempt"):
                if key in previous_rill:
                    desired_rill[key] = previous_rill[key]

    resolved = []
    for name, metadata in support.items():
        if name == RILL_RUNTIME:
            continue
        entry = packages.get(name) or {}
        repository, path = _declared_source(metadata, entry)
        # The lock entry wins when it declares a track; the support matrix is
        # the next authority (it declares "pinned" for packages whose version
        # is dictated per release series), and only then infer from the repo.
        track = entry.get("track") or metadata.get("track") or _default_track(metadata, repository)
        if track not in TRACKS:
            raise ValueError(f"package {name} uses unsupported track: {track!r}")
        if track == "pinned":
            print(f"[source-lock] {name}: pinned track, not refreshed", file=sys.stderr)
            continue
        if not isinstance(repository, str) or not repository or not isinstance(path, str) or not path:
            raise ValueError(
                f"package {name} must declare repository and path in the support matrix or source lock"
            )
        release_mode = metadata.get("localRevisionMode") == "release"
        if track == "rill-release":
            if package_commit is None:
                raise ValueError(
                    f"package {name} requires track 'rill-release' but the "
                    "support matrix has no rill-runtime"
                )
            ref = package_commit
            resolved_version = _read_package_version(version_reader, name, repository, ref, path)
        else:
            release_info = select_latest_stable(release_api(slug_from_repository(repository)))
            tag = release_info["tag_name"]
            ref = tag_resolver(repository, tag)
            if not isinstance(ref, str) or not SHA1.fullmatch(ref):
                raise ValueError(f"{name} tag {tag} did not resolve to an immutable commit")
            resolved_version = _read_package_version(version_reader, name, repository, ref, path)
        if isinstance(resolved_version, VersionResolution):
            version = resolved_version.version
            package_release = resolved_version.release
        else:
            version = resolved_version
            # Injectable test readers may return only a version string. An
            # existing immutable release remains valid only for that same ref.
            package_release = entry.get("packageRelease") if entry.get("ref") == ref else None
        resolved.append((name, repository, path, ref, version, package_release, release_mode))

    # Apply only after every upstream identity has been resolved successfully.
    changes: list[str] = []
    if desired_rill is not None and _rill_identity(previous_rill) != _rill_identity(desired_rill):
        old_tag = previous_rill.get("releaseTag")
        changes.append(f"rill-runtime: {old_tag or 'unset'} -> {desired_rill['releaseTag']}")
        lock["rillRuntime"] = desired_rill
    for name, repository, path, ref, version, package_release, release_mode in resolved:
        _apply_package(
            packages, name, repository, path, ref, version, changes,
            release=package_release, release_mode=release_mode,
        )
    return changes


RILL_CONSUMERS = {
    "luci-app-performance-manager-all": "files/usr/share/performance-manager/rill-runtime-compat.json",
    "luci-app-cloudflare-ip": "root/usr/share/cf-ip/rill-runtime-compat.json",
}


def check_runtime_compatibility(name: str, version: str, manifest: dict) -> None:
    def semver(value):
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]+[.][0-9]+[.][0-9]+", value):
            raise ValueError(f"{name}: invalid Rill version {value!r}")
        return tuple(map(int, value.split(".")))

    if manifest.get("schemaVersion") != 1:
        raise ValueError(f"{name}: unsupported Rill compatibility schema")
    candidate = semver(version)
    valid = candidate >= semver(manifest.get("minVersion"))
    if "maxVersionExclusive" in manifest:
        valid &= candidate < semver(manifest["maxVersionExclusive"])
    if "supportedVersions" in manifest:
        accepted = manifest["supportedVersions"]
        if not isinstance(accepted, list) or not accepted:
            raise ValueError(f"{name}: invalid Rill supportedVersions")
        valid &= candidate in {semver(item) for item in accepted}
    if not valid:
        raise ValueError(f"{name} does not support rill-runtime {version}")


def check_runtime_consumers(lock: dict, runner=run_command) -> None:
    """Read consumer manifests at the proposed immutable refs before writing."""
    runtime = lock.get("rillRuntime")
    if not runtime:
        return
    for name, suffix in RILL_CONSUMERS.items():
        entry = lock["packages"].get(name)
        if not entry:
            continue
        commit = entry["ref"]
        if not SHA1.fullmatch(commit):
            raise ValueError(f"{name}: expected immutable source ref")
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            runner(["git", "init", "-q"], cwd=repo)
            runner(["git", "remote", "add", "origin", entry["repository"]], cwd=repo)
            runner(["git", "fetch", "-q", "--depth", "1", "origin", commit], cwd=repo)
            raw = _read_git_file(runner, commit, posixpath.join(entry["path"], suffix), repo)
            check_runtime_compatibility(name, runtime["packageVersion"], json.loads(raw))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", type=Path, default=DEFAULT_LOCK, help="source lock path")
    parser.add_argument("--write", action="store_true", help="write the refreshed lock in place")
    parser.add_argument("--source-tree", type=Path, help="read the version from an already checked out source tree")
    parser.add_argument("--package-path", help="path to the package recipe within --source-tree")
    parser.add_argument("--sdk-root", type=Path, help="stage the required VERSION into this SDK")
    parser.add_argument("--sdk-package", type=Path, help="stage VERSION beside this SDK package recipe")
    parser.add_argument("--package-name", help="package name used in diagnostics")
    parser.add_argument(
        "--define", action="append", default=[], metavar="KEY=VALUE",
        help="extra make variable used to resolve the staged package version",
    )
    args = parser.parse_args(argv)
    if args.source_tree is not None:
        if args.package_path is None or args.write:
            parser.error("--source-tree requires --package-path and cannot be used with --write")
        defines: dict[str, str] = {}
        for item in args.define:
            key, sep, value = item.partition("=")
            if not sep or not key:
                parser.error(f"--define expects KEY=VALUE, got {item!r}")
            defines[key] = value
        print(staged_source_version(args.source_tree, args.package_path, args.sdk_root,
                                    args.sdk_package, args.package_name,
                                    extra_variables=defines))
        return 0
    if (args.package_path is not None or args.sdk_root is not None
            or args.sdk_package is not None or args.package_name is not None):
        parser.error("--package-path, --sdk-root, --sdk-package and --package-name require --source-tree")
    lock = json.loads(args.lock.read_text(encoding="utf-8"))
    changes = update(lock)
    if any(change.split(":", 1)[0] in {*RILL_CONSUMERS, "rill-runtime"} for change in changes):
        check_runtime_consumers(lock)
    if args.write:
        args.lock.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"changed": bool(changes), "changes": changes}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
