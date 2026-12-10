"""Build a clean OASIOS release archive from git-tracked files only."""

from __future__ import annotations

import argparse
import fnmatch
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

EXCLUDED_DIRS = frozenset({"__pycache__", ".git", ".venv", "venv"})
EXCLUDED_PATTERNS = (
    ".env",
    ".env.*",
    "*.db",
    "*.db-*",
    "*.bak-*",
    "*.pyc",
    "*.pyo",
)


def is_excluded_tracked_path(rel_path: Path) -> bool:
    """Return True if a tracked relative path must be excluded from the release zip."""
    parts = rel_path.parts
    if any(part in EXCLUDED_DIRS for part in parts):
        return True
    posix = rel_path.as_posix()
    if posix.startswith("data/snapshots/") or posix == "data/snapshots":
        return True
    if posix.startswith("data/") and rel_path.name.endswith(".db"):
        return True
    name = rel_path.name
    if name == ".env.example":
        return False
    return any(fnmatch.fnmatch(name, pat) for pat in EXCLUDED_PATTERNS)


def _git_output(args: list[str], cwd: Path) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        text=True,
        capture_output=True,
        check=True,
    )
    return proc.stdout


def make_release_archive(
    root: Path,
    output_zip: Path,
    *,
    allow_dirty: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Create a zip archive from git-tracked files only.

    Refuses to run when the working tree has uncommitted changes unless
    ``allow_dirty=True``. Excludes .env, data/*.db, backups, __pycache__,
    and data/snapshots/.
    """
    repo_root = root.resolve()
    dirty_lines = [
        line
        for line in _git_output(["status", "--porcelain"], repo_root).splitlines()
        if line.strip()
    ]
    if dirty_lines and not allow_dirty:
        raise RuntimeError(
            "Working tree has uncommitted changes. Commit or pass --allow-dirty."
        )

    tracked = [
        line.strip()
        for line in _git_output(["ls-files"], repo_root).splitlines()
        if line.strip()
    ]

    included: list[str] = []
    excluded: list[str] = []
    for rel_str in sorted(tracked):
        rel = Path(rel_str)
        if is_excluded_tracked_path(rel):
            excluded.append(rel_str)
        elif (repo_root / rel).is_file():
            included.append(rel_str)

    if not dry_run:
        output_zip.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for rel_str in included:
                zf.write(repo_root / rel_str, arcname=rel_str)

    return {
        "output": str(output_zip),
        "dry_run": dry_run,
        "allow_dirty": allow_dirty,
        "included_count": len(included),
        "excluded_count": len(excluded),
        "included": included,
        "excluded": excluded,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build a release archive from git-tracked files only."
    )
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path, default=Path("dist/oasios_release.zip"))
    parser.add_argument(
        "--allow-dirty",
        action="store_true",
        help="Allow building an archive when the git working tree is dirty.",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    try:
        res = make_release_archive(
            args.root,
            args.output,
            allow_dirty=bool(args.allow_dirty),
            dry_run=bool(args.dry_run),
        )
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(
        f"{'Would pack' if args.dry_run else 'Packed'} "
        f"{res['included_count']} tracked file(s) -> {args.output}"
    )
    if res["excluded"]:
        print(f"Excluded {res['excluded_count']} tracked file(s):")
        for item in res["excluded"]:
            print(f"  - {item}")
    else:
        print("Excluded 0 tracked files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
