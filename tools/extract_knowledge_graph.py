"""Idempotent knowledge graph extraction script (dry-run by default; creates .bak-<timestamp> before mutating)."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.database import Database
from signal_intelligence.knowledge_graph import KnowledgeGraphService


def run_kg_extraction(
    db_path: Path,
    *,
    apply: bool = False,
    use_llm: bool = False,
    include_excluded: bool = False,
) -> dict[str, Any]:
    """Run entity mention extraction on signals in db_path (dry-run unless apply=True)."""
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    backup_path: Path | None = None
    if apply:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_path = db_path.with_name(f"{db_path.name}.bak-{ts}")
        shutil.copy2(db_path, backup_path)

    db = Database(str(db_path))
    try:
        if apply:
            db.migrate()
        else:
            # In dry-run, check whether knowledge graph tables already exist;
            # if not, extract in-memory without mutating db_path.
            has_kg = db.fetchone(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='entity_mentions'"
            )
            if has_kg is None:
                # Read signals from source DB, run dry-run against an in-memory migrated DB
                where_sql = (
                    "" if include_excluded else "WHERE COALESCE(excluded, 0) = 0"
                )
                signals = [
                    dict(r)
                    for r in db.fetchall(
                        f"SELECT id, title, description, content, source_name FROM signals {where_sql}"
                    )
                ]
                mem_db = Database(":memory:")
                mem_db.initialize()
                svc = KnowledgeGraphService(mem_db)
                summary = svc.extract_from_signals(
                    signals, dry_run=True, use_llm=use_llm
                )
                mem_db.close()
                summary["database"] = str(db_path)
                summary["backup_path"] = None
                return summary

        where_sql = "" if include_excluded else "WHERE COALESCE(excluded, 0) = 0"
        signals = [
            dict(r)
            for r in db.fetchall(
                f"SELECT id, title, description, content, source_name FROM signals {where_sql}"
            )
        ]
        svc = KnowledgeGraphService(db)
        summary = svc.extract_from_signals(
            signals,
            dry_run=not apply,
            use_llm=use_llm,
        )
        summary["database"] = str(db_path)
        summary["backup_path"] = str(backup_path) if backup_path else None
        return summary
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Extract Knowledge Graph entity mentions from signals (dry-run by default)."
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=Path("data/oasios.db"),
        help="Path to SQLite database (default: data/oasios.db).",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Preview counts without modifying the database (default).",
    )
    mode.add_argument(
        "--apply",
        action="store_true",
        help="Create a .bak-<timestamp> backup, apply migration 016 if needed, and persist mentions.",
    )
    parser.add_argument(
        "--include-excluded",
        action="store_true",
        help="Include excluded signals when extracting mentions.",
    )
    args = parser.parse_args(argv)

    summary = run_kg_extraction(
        args.db,
        apply=bool(args.apply),
        include_excluded=bool(args.include_excluded),
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
