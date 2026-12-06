"""Shared constants."""

from __future__ import annotations

import re

VERSION = "0.2.0"

MAX_SOURCE_SIZE = 2 * 1024 * 1024
MAX_HASH_SIZE = 50 * 1024 * 1024

# Retained for compatibility with existing integrations.
MAX_CONTEXT_MODULES = 200

SOURCE_EXTENSIONS = {
    ".py",
    ".json",
    ".toml",
    ".yaml",
    ".yml",
    ".md",
    ".txt",
    ".ini",
    ".cfg",
    ".sql",
}

EXCLUDED_DIRECTORIES = {
    ".git",
    ".idea",
    ".vscode",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "site-packages",
    "build",
    "dist",
    "backups",
    ".tox",
    ".nox",
    "htmlcov",
    ".coverage",
    ".pyactx",
}

EXCLUDED_FILES = {".env"}

PLACEHOLDER_PATTERN = re.compile(
    r"\b(TODO|FIXME|XXX|HACK|IMPLEMENT|NOT IMPLEMENTED|" r"PLACEHOLDER|COMING SOON)\b",
    re.IGNORECASE,
)

TEST_FILE_PATTERN = re.compile(r"(^test_.*\.py$|.*_test\.py$)")
