"""Unified command-line and dashboard entry point for OASIOS."""

from __future__ import annotations

import sys

from cli.dispatcher import main
from cli.parser import _build_parser
from core.health import (
    _cmd_backup,
    _cmd_backups,
    _cmd_health,
    _cmd_mark_abandoned,
    _find_stale_running_experiments,
    _list_db_backups,
    _parse_utc_iso,
    _resolve_db_path,
)

__all__ = [
    "_build_parser",
    "_cmd_backup",
    "_cmd_backups",
    "_cmd_health",
    "_cmd_mark_abandoned",
    "_find_stale_running_experiments",
    "_list_db_backups",
    "_parse_utc_iso",
    "_resolve_db_path",
    "main",
]

if __name__ == "__main__":
    sys.exit(main())
