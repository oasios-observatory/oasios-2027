"""Filesystem scanning."""

from __future__ import annotations

import hashlib
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from .constants import (
    EXCLUDED_DIRECTORIES,
    EXCLUDED_FILES,
    MAX_HASH_SIZE,
    MAX_SOURCE_SIZE,
    PLACEHOLDER_PATTERN,
    SOURCE_EXTENSIONS,
)


def should_exclude_directory(name: str, include_hidden: bool) -> bool:
    if name in EXCLUDED_DIRECTORIES:
        return True
    return not include_hidden and name.startswith(".")


def calculate_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def scan_filesystem(
    root: Path,
    output: Path,
    include_hidden: bool = False,
    add_issue: Any = None,
) -> tuple[list[dict], list[str]]:
    """
    Walk the project and return (files, directories).
    Never follows symlinks.
    """
    files: list[dict] = []
    directories: list[str] = []

    for current_root, dirnames, filenames in os.walk(root, followlinks=False):
        current = Path(current_root)

        # Filter directories in-place
        filtered = []
        for name in dirnames:
            candidate = current / name
            if should_exclude_directory(name, include_hidden):
                continue
            if candidate.is_symlink():
                if add_issue:
                    add_issue(
                        "symlink_directory",
                        str(candidate.relative_to(root)),
                        "Symbolic-link directory was not traversed.",
                    )
                continue
            try:
                if candidate.resolve().is_relative_to(output):
                    continue
            except (ValueError, OSError):
                pass
            filtered.append(name)
        dirnames[:] = filtered

        rel_dir = current.relative_to(root).as_posix()
        directories.append(rel_dir)

        for filename in sorted(filenames):
            if filename in EXCLUDED_FILES:
                continue
            if not include_hidden and filename.startswith("."):
                continue

            path = current / filename
            if path.suffix.lower() not in SOURCE_EXTENSIONS:
                continue

            rel = path.relative_to(root).as_posix()

            try:
                if path.is_symlink():
                    if add_issue:
                        add_issue(
                            "symlink_file",
                            rel,
                            "Symbolic-link file was not read.",
                        )
                    continue

                st = path.stat()
                record: dict[str, Any] = {
                    "path": rel,
                    "name": filename,
                    "extension": path.suffix.lower(),
                    "size_bytes": st.st_size,
                    "modified": datetime.fromtimestamp(st.st_mtime)
                    .astimezone()
                    .isoformat(),
                    "lines": None,
                    "sha256": None,
                    "implementation_status": "UNKNOWN",
                    "classification_reason": "Not yet analyzed.",
                    "confidence": "NONE",
                    "is_empty": st.st_size == 0,
                    "is_placeholder": False,
                }

                if st.st_size == 0:
                    record.update(
                        {
                            "implementation_status": "EMPTY",
                            "classification_reason": "File contains zero bytes.",
                            "confidence": "HIGH",
                            "is_placeholder": True,
                        }
                    )
                else:
                    if st.st_size <= MAX_SOURCE_SIZE:
                        try:
                            content = path.read_text(encoding="utf-8")
                            record["lines"] = len(content.splitlines())
                            record["is_placeholder"] = bool(
                                PLACEHOLDER_PATTERN.search(content)
                            )
                        except (OSError, UnicodeError) as exc:
                            if add_issue:
                                add_issue("read_error", rel, str(exc))

                    if st.st_size <= MAX_HASH_SIZE:
                        record["sha256"] = calculate_hash(path)

                files.append(record)

            except OSError as exc:
                if add_issue:
                    add_issue("filesystem", rel, str(exc))

    files.sort(key=lambda x: x["path"])
    directories.sort()
    return files, directories
