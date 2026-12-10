"""Backfill signals.publication_date to ISO 8601 UTC (dry-run by default)."""

from __future__ import annotations

import argparse
import csv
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
from signal_intelligence.connectors.base import normalize_publication_date


def backfill_publication_dates(
    db_path: Path,
    *,
    apply: bool = False,
    csv_log_path: Path | None = None,
) -> dict[str, Any]:
    """Normalize signals.publication_date to ISO 8601 UTC.

    Dry-run by default. When ``apply=True``, creates a timestamped DB backup
    before modifying any rows and writes every ``old -> new`` change to a CSV
    file so the operation is reversible.
    """
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_path: Path | None = None
    if apply:
        backup_path = db_path.with_name(f"{db_path.name}.bak-{ts}")
        shutil.copy2(db_path, backup_path)

    effective_csv_path: Path | None = csv_log_path
    if apply and effective_csv_path is None:
        effective_csv_path = db_path.with_name(f"publication_date_backfill_{ts}.csv")

    db = Database(str(db_path))
    try:
        rows = db.fetchall("SELECT id, publication_date FROM signals ORDER BY id")
        total = len(rows)
        changes: list[tuple[str, str, str]] = []
        already_normalized = 0
        empty_count = 0
        unparseable_count = 0

        for r in rows:
            raw_val = r["publication_date"]
            old_str = "" if raw_val is None else str(raw_val)
            if not old_str.strip():
                empty_count += 1
                if raw_val is not None and old_str != "":
                    changes.append((str(r["id"]), old_str, ""))
                continue

            new_str = normalize_publication_date(old_str)
            if new_str == "":
                unparseable_count += 1
            if new_str == old_str:
                already_normalized += 1
            else:
                changes.append((str(r["id"]), old_str, new_str))

        if effective_csv_path is not None:
            effective_csv_path.parent.mkdir(parents=True, exist_ok=True)
            with effective_csv_path.open("w", encoding="utf-8", newline="") as fh:
                writer = csv.writer(fh)
                writer.writerow(["id", "old_publication_date", "new_publication_date"])
                for sig_id, old_v, new_v in changes:
                    writer.writerow([sig_id, old_v, new_v])

        updated = 0
        if apply and changes:
            with db.transaction():
                for sig_id, _old_v, new_v in changes:
                    db.execute(
                        "UPDATE signals SET publication_date = ? WHERE id = ?",
                        (new_v, sig_id),
                    )
                    updated += 1

        return {
            "dry_run": not apply,
            "database": str(db_path),
            "backup_path": str(backup_path) if backup_path else None,
            "csv_log_path": str(effective_csv_path) if effective_csv_path else None,
            "total_signals": total,
            "already_normalized": already_normalized,
            "empty_count": empty_count,
            "unparseable_count": unparseable_count,
            "will_update": len(changes),
            "updated": updated,
        }
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Backfill signals.publication_date to ISO 8601 UTC (dry-run by default)."
        )
    )
    parser.add_argument("--db", type=Path, default=Path("data/oasios.db"))
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write changes to the database (creates timestamped backup + CSV log first).",
    )
    parser.add_argument(
        "--csv-log",
        type=Path,
        default=None,
        help="Optional CSV path for logging old -> new publication_date values.",
    )
    args = parser.parse_args(argv)
    print(
        json.dumps(
            backfill_publication_dates(
                args.db,
                apply=bool(args.apply),
                csv_log_path=args.csv_log,
            ),
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
