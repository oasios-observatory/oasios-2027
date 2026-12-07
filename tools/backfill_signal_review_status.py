"""Backfill missing signals.review_status_at_collection and report unclassified counts (dry-run by default)."""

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


def backfill_signal_review_status(
    db_path: Path,
    *,
    registry_path: Path = Path("config/source_registry.json"),
    apply: bool = False,
) -> dict[str, Any]:
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    reg_sources: dict[str, Any] = {}
    if registry_path.exists():
        reg_sources = (
            json.loads(registry_path.read_text(encoding="utf-8")).get("sources") or {}
        )

    backup_path: Path | None = None
    if apply:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_path = db_path.with_name(f"{db_path.name}.bak-{ts}")
        shutil.copy2(db_path, backup_path)

    db = Database(str(db_path))
    try:
        rows = db.fetchall(
            "SELECT id, source_name, classification, review_status_at_collection FROM signals"
        )
        total = len(rows)
        missing = [
            r for r in rows if not str(r["review_status_at_collection"] or "").strip()
        ]
        unclassified = sum(
            1
            for r in rows
            if not str(r["classification"] or "").strip()
            or str(r["classification"]).strip().lower() == "unclassified"
        )

        updated = 0
        if apply and missing:
            with db.transaction():
                for r in missing:
                    src = str(r["source_name"] or "").strip().lower()
                    entry = reg_sources.get(src) or {}
                    status_val = (
                        "reviewed"
                        if entry.get("reviewed")
                        else ("unreviewed" if src in reg_sources else "legacy_pre_gate")
                    )
                    db.execute(
                        "UPDATE signals SET review_status_at_collection = ? WHERE id = ?",
                        (status_val, r["id"]),
                    )
                    updated += 1

        return {
            "dry_run": not apply,
            "database": str(db_path),
            "backup_path": str(backup_path) if backup_path else None,
            "total_signals": total,
            "will_backfill": len(missing),
            "updated": updated,
            "already_populated": total - len(missing),
            "unclassified_count": unclassified,
            "unclassified_share": round(unclassified / max(1, total), 4),
        }
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Backfill missing review_status_at_collection on signals (dry-run by default)."
    )
    parser.add_argument("--db", type=Path, default=Path("data/oasios.db"))
    parser.add_argument(
        "--registry", type=Path, default=Path("config/source_registry.json")
    )
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    print(
        json.dumps(
            backfill_signal_review_status(
                args.db, registry_path=args.registry, apply=bool(args.apply)
            ),
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
