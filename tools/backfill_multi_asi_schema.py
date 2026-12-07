"""Idempotent legacy Multi-ASI backfill script (dry-run by default; creates .bak-<timestamp> before mutating)."""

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
from parameter_engine.multi_asi import legacy_multi_asi_backfill


def backfill_multi_asi_schema(db_path: Path, *, apply: bool = False) -> dict[str, Any]:
    """Backfill legacy v1.0 parameter_sets with multi_asi_json=not_specified without guessing."""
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
        cols = {r["name"] for r in db.fetchall("PRAGMA table_info(parameter_sets)")}
        has_cols = "schema_version" in cols and "multi_asi_json" in cols
        if not has_cols:
            total = db.fetchone("SELECT COUNT(*) AS c FROM parameter_sets")["c"]
            return {
                "dry_run": not apply,
                "database": str(db_path),
                "backup_path": str(backup_path) if backup_path else None,
                "total_parameter_sets": int(total),
                "will_backfill": int(total),
                "already_backfilled": 0,
            }

        rows = db.fetchall(
            "SELECT id, schema_version, multi_asi_json FROM parameter_sets"
        )
        default_json = json.dumps(
            legacy_multi_asi_backfill(), sort_keys=True, ensure_ascii=False
        )
        will_update = 0
        already = 0
        for r in rows:
            if r["multi_asi_json"]:
                already += 1
            else:
                will_update += 1
                if apply:
                    with db.transaction():
                        db.execute(
                            "UPDATE parameter_sets SET multi_asi_json = ? WHERE id = ? AND multi_asi_json IS NULL",
                            (default_json, r["id"]),
                        )

        return {
            "dry_run": not apply,
            "database": str(db_path),
            "backup_path": str(backup_path) if backup_path else None,
            "total_parameter_sets": len(rows),
            "will_backfill": will_update,
            "already_backfilled": already,
        }
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Backfill legacy parameter_sets with multi_asi not_specified (dry-run by default)."
    )
    parser.add_argument("--db", type=Path, default=Path("data/oasios.db"))
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    print(
        json.dumps(backfill_multi_asi_schema(args.db, apply=bool(args.apply)), indent=2)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
