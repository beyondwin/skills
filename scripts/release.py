#!/usr/bin/env python3
"""Check product versions during development and before a release tag."""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

if sys.version_info < (3, 11):
    raise SystemExit(
        "Repository tools require Python 3.11 or newer; "
        "run this command with python3.11 or newer."
    )

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.lib.product_contract import (  # noqa: E402
    SEMVER_RE,
    load_product_release,
    payload_sha256,
    require_dated_changelog,
    validate_product,
)
from scripts.lib.product_registry import ProductRegistry, load_registry  # noqa: E402


SHARED_RELEASE_PATHS = (
    "products.toml",
    "scripts/release.py",
    "scripts/lib/product_contract.py",
    "scripts/lib/product_registry.py",
)


class ReleaseError(RuntimeError):
    """A release check could not read the repository state it needs."""


def check_version(root: Path, name: str) -> tuple[list[str], str]:
    """Compare one product with its last release. Return (errors, status line).

    This is the development check. It must keep passing right after a tag is made and
    while several changes share one unreleased version, so it only asks whether a
    changed payload has a higher version than the last product tag behind HEAD.
    """
    root = Path(root)
    skill_root = root / "skills" / name
    try:
        version = load_product_release(skill_root).version
        if not SEMVER_RE.fullmatch(version):
            return [f"{name}: invalid SemVer: {version}"], ""
        baseline = _latest_baseline(root, name)
        if baseline is None:
            return [], f"{name} {version}: not compared, no {name}-v* tag behind HEAD"
        baseline_version, baseline_hash = baseline
        changed = payload_sha256(skill_root) != baseline_hash
    except (OSError, ValueError, KeyError, ReleaseError) as exc:
        return [f"{name}: {exc}"], ""
    if _semver_tuple(version) < _semver_tuple(baseline_version):
        return [f"{name}: version {version} is lower than released {baseline_version}"], ""
    if changed and version == baseline_version:
        return [
            f"{name}: installed files changed since {name}-v{baseline_version} "
            "but the version did not advance"
        ], ""
    state = "changed" if changed else "unchanged"
    return [], f"{name} {version}: {state} since {name}-v{baseline_version}"


def check_release(root: Path, name: str, registry: ProductRegistry) -> list[str]:
    """Check that one product is ready for a new tag on the current commit."""
    root = Path(root)
    skill_root = root / "skills" / name
    errors = validate_product(skill_root, registry)
    errors.extend(require_dated_changelog(skill_root))
    errors.extend(_working_tree_errors(root, name))
    version_errors, _status = check_version(root, name)
    errors.extend(version_errors)
    try:
        release = load_product_release(skill_root)
        tags = _git_tags(root, f"{name}-v*")
    except (OSError, ValueError, KeyError, ReleaseError) as exc:
        errors.append(str(exc))
        return errors
    if release.tag in tags:
        errors.append(f"tag already exists: {release.tag}")
    return errors


def main(argv: list[str] | None = None) -> int:
    registry = load_registry(ROOT / "products.toml")
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    versions = subparsers.add_parser(
        "check-versions",
        help="Fail if installed files changed since the last tag without a new version",
    )
    versions.add_argument("--product", choices=registry.names)
    check = subparsers.add_parser("check", help="Check that one product is ready to tag")
    check.add_argument("--product", choices=registry.names, required=True)
    args = parser.parse_args(argv)
    errors: list[str] = []
    if args.command == "check-versions":
        for name in (args.product,) if args.product else registry.names:
            found, status = check_version(ROOT, name)
            errors.extend(found)
            if status:
                print(status)
    else:
        errors = check_release(ROOT, args.product, registry)
    for error in errors:
        print(error, file=sys.stderr)
    return 1 if errors else 0


def _working_tree_errors(root: Path, name: str) -> list[str]:
    paths = (f"skills/{name}", *SHARED_RELEASE_PATHS)
    try:
        output = _git(root, "status", "--porcelain", "--untracked-files=all", "--", *paths)
    except ReleaseError as exc:
        return [str(exc)]
    if output.strip():
        return ["working tree is not clean for this product and shared release code"]
    return []


def _latest_baseline(root: Path, name: str) -> tuple[str, str] | None:
    """Return (version, payload hash) of the highest product tag that is behind HEAD."""
    versions = [
        version
        for tag in _git_tags(root, f"{name}-v*", "--merged", "HEAD")
        if SEMVER_RE.fullmatch(version := tag.removeprefix(f"{name}-v"))
    ]
    if not versions:
        return None
    latest = max(versions, key=_semver_tuple)
    return latest, _payload_sha256_from_tag(root, f"{name}-v{latest}", name)


def _payload_sha256_from_tag(root: Path, tag: str, name: str) -> str:
    prefix = f"skills/{name}/"
    output = _git(root, "ls-tree", "-r", "-z", f"refs/tags/{tag}", "--", prefix)
    with tempfile.TemporaryDirectory() as directory:
        dest = Path(directory) / name
        for record in (item for item in output.split("\0") if item):
            meta, path = record.split("\t", 1)
            mode, _kind, blob_oid = meta.split()
            target = dest / path.removeprefix(prefix)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(_git_bytes(root, "cat-file", "blob", blob_oid))
            if mode == "100755":
                target.chmod(0o755)
        if not dest.is_dir():
            raise ReleaseError(f"missing product {name} in tag {tag}")
        return payload_sha256(dest)


def _git_tags(root: Path, pattern: str, *options: str) -> list[str]:
    output = _git(root, "tag", "--list", *options, pattern)
    return [line for line in output.splitlines() if line]


def _semver_tuple(version: str) -> tuple[int, int, int]:
    major, minor, patch = version.split(".")
    return int(major), int(minor), int(patch)


def _git(root: Path, *arguments: str) -> str:
    return _git_bytes(root, *arguments).decode("utf-8").rstrip("\n")


def _git_bytes(root: Path, *arguments: str) -> bytes:
    completed = subprocess.run(
        ["git", "-C", str(root), *arguments],
        check=False,
        capture_output=True,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).decode("utf-8", "replace").strip()
        raise ReleaseError(detail or f"git {' '.join(arguments)} failed")
    return completed.stdout


if __name__ == "__main__":
    raise SystemExit(main())
