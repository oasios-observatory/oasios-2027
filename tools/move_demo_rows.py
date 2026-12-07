"""Move demo rows (backtest_runs, backtest_outcomes, wildcard_runs) to a demo DB (dry-run by default)."""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.database import Database


def _copy_table_rows(
    src: sqlite3.Connection, dst: sqlite3.Connection, table: str
) -> int:
    exists_src = src.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone()
    if not exists_src:
        return 0
    rows = src.execute(f"SELECT * FROM {table}").fetchall()
    if not rows:
        return 0
    cols = [d[0] for d in src.execute(f"SELECT * FROM {table} LIMIT 0").description]
    placeholders = ", ".join(["?"] * len(cols))
    col_list = ", ".join(cols)
    dst.executemany(
        f"INSERT OR IGNORE INTO {table} ({col_list}) VALUES ({placeholders})",
        [tuple(r[c] for c in cols) for r in rows],
    )
    return len(rows)


def move_demo_rows(
    prod_db_path: Path,
    *,
    demo_db_path: Path = Path("data/oasios_demo.db"),
    apply: bool = False,
) -> dict[str, Any]:
    if not prod_db_path.exists():
        raise FileNotFoundError(f"Database not found: {prod_db_path}")

    backup_path: Path | None = None
    if apply:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_path = prod_db_path.with_name(f"{prod_db_path.name}.bak-{ts}")
        shutil.copy2(prod_db_path, backup_path)

    src_db = Database(str(prod_db_path))
    try:
        counts: dict[str, int] = {}
        for tbl in ("backtest_outcomes", "backtest_runs", "wildcard_runs"):
            row = src_db.fetchone(
                "SELECT 1 AS ok FROM sqlite_master WHERE type='table' AND name=?",
                (tbl,),
            )
            if row:
                counts[tbl] = int(
                    src_db.fetchone(f"SELECT COUNT(*) AS c FROM {tbl}")["c"]
                )
            else:
                counts[tbl] = 0

        if not apply:
            return {
                "dry_run": True,
                "prod_db": str(prod_db_path),
                "demo_db": str(demo_db_path),
                "backup_path": None,
                "rows_to_move": counts,
            }

        demo_db_path.parent.mkdir(parents=True, exist_ok=True)
        demo_db = Database(str(demo_db_path))
        demo_db.initialize()
        moved: dict[str, int] = {}
        try:
            sconn = sqlite3.connect(str(prod_db_path))
            sconn.row_factory = sqlite3.Row
            dconn = sqlite3.connect(str(demo_db_path))
            dconn.row_factory = sqlite3.Row
            try:
                for tbl in ("backtest_runs", "backtest_outcomes", "wildcard_runs"):
                    moved[tbl] = _copy_table_rows(sconn, dconn, tbl)
                dconn.commit()
                for tbl in ("backtest_outcomes", "backtest_runs", "wildcard_runs"):
                    if counts[tbl] > 0:
                        sconn.execute(f"DELETE FROM {tbl}")
                sconn.commit()
            finally:
                sconn.close()
                dconn.close()
        finally:
            demo_db.close()

        return {
            "dry_run": False,
            "prod_db": str(prod_db_path),
            "demo_db": str(demo_db_path),
            "backup_path": str(backup_path) if backup_path else None,
            "rows_moved": moved,
        }
    finally:
        src_db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Move demo backtest/wildcard rows out of production DB into a demo DB."
    )
    parser.add_argument("--db", type=Path, default=Path("data/oasios.db"))
    parser.add_argument("--demo-db", type=Path, default=Path("data/oasios_demo.db"))
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    print(
        json.dumps(
            move_demo_rows(args.db, demo_db_path=args.demo_db, apply=bool(args.apply)),
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
