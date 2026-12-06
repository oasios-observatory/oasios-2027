"""Experiment and database integrity audit & stale-run cleanup.

Safety contract:
- Defaults to --dry-run; pass --apply to mark stale running experiments as failed.
- Never deletes data.
- Copies <db_path> to <db_path>.bak-<timestamp> before mutating.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from database.database import Database


def _parse_iso_utc(raw: Any) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def collect_integrity_summary(
    db: Database,
    *,
    stale_hours: float = 12.0,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Inspect experiment statuses, stale runs, orphan parameter sets, and empty genetic runs."""
    now = now_utc or datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=stale_hours)

    status_rows = db.fetchall(
        "SELECT status, COUNT(*) AS cnt FROM experiments GROUP BY status ORDER BY status"
    )
    experiments_by_status = {str(r["status"]): int(r["cnt"]) for r in status_rows}

    running_rows = db.fetchall(
        "SELECT id, name, generation_method, created_at, updated_at, started_at FROM experiments WHERE status = 'running'"
    )
    stale_running: list[dict[str, Any]] = []
    for r in running_rows:
        ts_candidates = [
            t
            for t in (
                _parse_iso_utc(r["updated_at"]),
                _parse_iso_utc(r["started_at"]),
                _parse_iso_utc(r["created_at"]),
            )
            if t is not None
        ]
        ts = max(ts_candidates) if ts_candidates else None
        if ts is not None and ts < cutoff:
            stale_running.append(
                {
                    "id": str(r["id"]),
                    "name": str(r["name"] or ""),
                    "generation_method": str(r["generation_method"] or ""),
                    "started_at": r["started_at"] or r["created_at"],
                }
            )

    pending_cancelled_rows = db.fetchall(
        """
        SELECT id, name, generation_method, status, created_at
        FROM experiments
        WHERE status IN ('pending', 'cancelled')
        ORDER BY created_at DESC
        """
    )
    pending_or_cancelled = [
        {
            "id": str(r["id"]),
            "name": str(r["name"] or ""),
            "generation_method": str(r["generation_method"] or ""),
            "status": str(r["status"]),
            "created_at": str(r["created_at"] or ""),
        }
        for r in pending_cancelled_rows
    ]

    orphan_pset_rows = db.fetchall(
        """
        SELECT ps.id, ps.experiment_id, ps.generation_method, ps.created_at
        FROM parameter_sets ps
        LEFT JOIN scenarios s ON s.parameter_set_id = ps.id
        WHERE COALESCE(ps.excluded, 0) = 0
          AND s.id IS NULL
        ORDER BY ps.created_at DESC
        """
    )
    parameter_sets_without_scenarios = [
        {
            "id": str(r["id"]),
            "experiment_id": str(r["experiment_id"] or ""),
            "generation_method": str(r["generation_method"] or ""),
        }
        for r in orphan_pset_rows
    ]

    empty_genetic_rows = db.fetchall(
        """
        SELECT e.id, e.name, e.status, e.created_at
        FROM experiments e
        LEFT JOIN evolutionary_generations g ON g.experiment_id = e.id
        WHERE e.generation_method = 'genetic'
          AND g.id IS NULL
        ORDER BY e.created_at DESC
        """
    )
    genetic_without_generations = [
        {
            "id": str(r["id"]),
            "name": str(r["name"] or ""),
            "status": str(r["status"] or ""),
        }
        for r in empty_genetic_rows
    ]

    return {
        "experiments_by_status": experiments_by_status,
        "stale_hours_threshold": stale_hours,
        "stale_running_count": len(stale_running),
        "stale_running_experiments": stale_running,
        "pending_or_cancelled_count": len(pending_or_cancelled),
        "pending_or_cancelled_experiments": pending_or_cancelled,
        "parameter_sets_without_scenarios_count": len(parameter_sets_without_scenarios),
        "parameter_sets_without_scenarios": parameter_sets_without_scenarios,
        "genetic_without_generations_count": len(genetic_without_generations),
        "genetic_without_generations": genetic_without_generations,
    }


def _backup_database(db_path: Path) -> Path:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    bak = db_path.with_name(f"{db_path.name}.bak-{ts}")
    shutil.copy2(db_path, bak)
    return bak


def run_integrity_cleanup(
    db_path: Path,
    *,
    stale_hours: float = 12.0,
    cancel_pending: bool = False,
    apply: bool = False,
) -> dict[str, Any]:
    """Report integrity issues and optionally mark stale running experiments failed and/or cancel pending ones."""
    db_path = Path(db_path)
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    db = Database(db_path)
    db.initialize()
    try:
        summary = collect_integrity_summary(db, stale_hours=stale_hours)
        pending_ids = [
            item["id"]
            for item in summary["pending_or_cancelled_experiments"]
            if item.get("status") == "pending"
        ]
        summary["db_path"] = str(db_path)
        summary["mode"] = "apply" if apply else "dry_run"
        summary["backup_path"] = None
        summary["marked_failed_count"] = 0
        summary["pending_to_cancel_count"] = len(pending_ids)
        summary["cancelled_pending_count"] = 0

        stale_ids = [item["id"] for item in summary["stale_running_experiments"]]
        need_mutate = bool(stale_ids) or bool(cancel_pending and pending_ids)
        if apply and need_mutate:
            bak = _backup_database(db_path)
            summary["backup_path"] = str(bak)
            now_iso = (
                datetime.now(timezone.utc)
                .isoformat(timespec="milliseconds")
                .replace("+00:00", "Z")
            )
            with db.transaction():
                if stale_ids:
                    ph = ",".join("?" for _ in stale_ids)
                    cur = db.execute(
                        f"""
                        UPDATE experiments
                        SET status = 'failed', completed_at = COALESCE(completed_at, ?)
                        WHERE id IN ({ph}) AND status = 'running'
                        """,
                        (now_iso, *stale_ids),
                    )
                    summary["marked_failed_count"] = int(cur.rowcount)
                if cancel_pending and pending_ids:
                    ph_p = ",".join("?" for _ in pending_ids)
                    cur_p = db.execute(
                        f"""
                        UPDATE experiments
                        SET status = 'cancelled', completed_at = COALESCE(completed_at, ?)
                        WHERE id IN ({ph_p}) AND status = 'pending'
                        """,
                        (now_iso, *pending_ids),
                    )
                    summary["cancelled_pending_count"] = int(cur_p.rowcount)
        return summary
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Audit database integrity and mark stale running / pending experiments."
    )
    parser.add_argument(
        "--db-path",
        "--db",
        dest="db_path",
        default="data/oasios.db",
        help="Path to SQLite database.",
    )
    parser.add_argument(
        "--stale-hours",
        type=float,
        default=12.0,
        help="Hours after which running experiments are stale.",
    )
    parser.add_argument(
        "--cancel-pending",
        action="store_true",
        default=False,
        help="Mark pending experiments as cancelled when --apply is set.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        default=False,
        help="Apply status updates (creates .bak-<timestamp> backup first).",
    )
    args = parser.parse_args()

    res = run_integrity_cleanup(
        Path(args.db_path),
        stale_hours=args.stale_hours,
        cancel_pending=args.cancel_pending,
        apply=args.apply,
    )
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
