"""Clean smoke_test signals and exclude linked parameter_sets/scenarios.

Safety contract:
- Defaults to --dry-run; pass --apply to mutate.
- Copies <db_path> to <db_path>.bak-<timestamp> before mutating.
- Idempotent across repeated runs.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from database.database import Database


def _backup_database(db_path: Path) -> Path:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    bak = db_path.with_name(f"{db_path.name}.bak-{ts}")
    shutil.copy2(db_path, bak)
    return bak


def clean_smoke_test_data(
    db_path: Path,
    *,
    apply: bool = False,
) -> dict[str, Any]:
    """Identify or clean smoke_test signals and exclude linked parameter sets / scenarios."""
    db_path = Path(db_path)
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    db = Database(db_path)
    db.initialize()

    try:
        smoke_rows = db.fetchall(
            """
            SELECT id, title, source_name
            FROM signals
            WHERE LOWER(COALESCE(source_name, '')) = 'smoke_test'
               OR LOWER(COALESCE(title, '')) LIKE '%smoke_test%'
               OR LOWER(COALESCE(title, '')) LIKE '%smoke test%'
            """
        )
        smoke_ids = [str(r["id"]) for r in smoke_rows]

        linked_pset_ids: set[str] = set()
        linked_scen_ids: set[str] = set()
        if smoke_ids:
            placeholders = ",".join("?" for _ in smoke_ids)
            for row in db.fetchall(
                f"SELECT DISTINCT parameter_set_id FROM parameter_set_signals WHERE signal_id IN ({placeholders})",
                tuple(smoke_ids),
            ):
                linked_pset_ids.add(str(row["parameter_set_id"]))
            for row in db.fetchall(
                f"SELECT DISTINCT scenario_id FROM scenario_signals WHERE signal_id IN ({placeholders})",
                tuple(smoke_ids),
            ):
                linked_scen_ids.add(str(row["scenario_id"]))
            if linked_pset_ids:
                ps_ph = ",".join("?" for _ in linked_pset_ids)
                for row in db.fetchall(
                    f"SELECT DISTINCT id FROM scenarios WHERE parameter_set_id IN ({ps_ph})",
                    tuple(sorted(linked_pset_ids)),
                ):
                    linked_scen_ids.add(str(row["id"]))

        summary = {
            "db_path": str(db_path),
            "mode": "apply" if apply else "dry_run",
            "smoke_test_signals_found": len(smoke_ids),
            "smoke_test_signals": [
                {
                    "id": str(r["id"]),
                    "title": str(r["title"] or ""),
                    "source_name": str(r["source_name"] or ""),
                }
                for r in smoke_rows
            ],
            "parameter_sets_to_exclude": len(linked_pset_ids),
            "excluded_parameter_set_ids": sorted(linked_pset_ids),
            "scenarios_to_exclude": len(linked_scen_ids),
            "excluded_scenario_ids": sorted(linked_scen_ids),
            "backup_path": None,
        }

        if not apply or not smoke_ids:
            return summary

        bak = _backup_database(db_path)
        summary["backup_path"] = str(bak)

        with db.transaction():
            if linked_pset_ids:
                ps_ph = ",".join("?" for _ in linked_pset_ids)
                db.execute(
                    f"""
                    UPDATE parameter_sets
                    SET excluded = 1, excluded_reason = 'smoke_test_linked'
                    WHERE id IN ({ps_ph}) AND COALESCE(excluded, 0) = 0
                    """,
                    tuple(sorted(linked_pset_ids)),
                )
            if linked_scen_ids:
                sc_ph = ",".join("?" for _ in linked_scen_ids)
                db.execute(
                    f"""
                    UPDATE scenarios
                    SET excluded = 1, excluded_reason = 'smoke_test_linked'
                    WHERE id IN ({sc_ph}) AND COALESCE(excluded, 0) = 0
                    """,
                    tuple(sorted(linked_scen_ids)),
                )
            sig_ph = ",".join("?" for _ in smoke_ids)
            db.execute(
                f"DELETE FROM parameter_set_signals WHERE signal_id IN ({sig_ph})",
                tuple(smoke_ids),
            )
            db.execute(
                f"DELETE FROM scenario_signals WHERE signal_id IN ({sig_ph})",
                tuple(smoke_ids),
            )
            db.execute(
                f"DELETE FROM signals WHERE id IN ({sig_ph})",
                tuple(smoke_ids),
            )

        return summary
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Clean smoke_test signals and exclude linked artifacts."
    )
    parser.add_argument(
        "--db-path", default="data/oasios.db", help="Path to SQLite database."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        default=False,
        help="Apply mutations (default is --dry-run).",
    )
    args = parser.parse_args()

    res = clean_smoke_test_data(Path(args.db_path), apply=args.apply)
    import json

    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
