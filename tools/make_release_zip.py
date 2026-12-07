"""Build a clean OASIOS release zip excluding .env, test DBs, backups, images, and logs."""

from __future__ import annotations

import argparse
import fnmatch
import zipfile
from pathlib import Path

EXCLUDED_DIRS = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        "logs",
        "output",
        "htmlcov",
    }
)

EXCLUDED_PATTERNS = (
    ".env",
    ".env.*",
    "*.test.db",
    "*.bak-*",
    "*.png",
    "*.jpg",
    "*.jpeg",
    "*.gif",
    "*.webp",
    "*.log",
    "*.pyc",
    "*.pyo",
)


def is_excluded(rel_path: Path) -> bool:
    for part in rel_path.parts:
        if part in EXCLUDED_DIRS:
            return True
    name = rel_path.name
    return any(fnmatch.fnmatch(name, pat) for pat in EXCLUDED_PATTERNS)


def make_release_zip(
    root: Path,
    output_zip: Path,
    *,
    dry_run: bool = False,
) -> list[str]:
    included: list[str] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        if is_excluded(rel):
            continue
        included.append(str(rel))

    if not dry_run:
        output_zip.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for rel_str in included:
                zf.write(root / rel_str, arcname=rel_str)
    return included


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create a clean OASIOS release zip.")
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path, default=Path("dist/oasios_release.zip"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    files = make_release_zip(args.root.resolve(), args.output, dry_run=args.dry_run)
    print(
        f"{'Would pack' if args.dry_run else 'Packed'} {len(files)} files -> {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
