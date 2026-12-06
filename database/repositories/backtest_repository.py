"""Repository for OASIOS Backtesting (as-of observation loading, leakage guard, and run storage)."""

from __future__ import annotations

import json
import uuid
from typing import Any, Optional, Sequence

from database.database import Database


class BacktestLeakageError(RuntimeError):
    """Raised when an as-of backtest read encounters a record with fetched_at after as_of_date."""


def as_of_cutoff_iso(as_of_date: str) -> str:
    """Return inclusive end-of-day UTC ISO timestamp for an ISO date or timestamp."""
    clean = str(as_of_date or "").strip()
    if len(clean) == 10:
        return f"{clean}T23:59:59.999999Z"
    return clean


def assert_no_future_leakage(rows: Sequence[dict[str, Any]], as_of_date: str) -> None:
    """Fail immediately if any observation has fetched_at after as_of_date."""
    cutoff = as_of_cutoff_iso(as_of_date)
    for row in rows:
        fetched = str(row.get("fetched_at") or "").strip()
        if not fetched:
            raise BacktestLeakageError(
                f"Observation {row.get('id')!r} is missing fetched_at timestamp."
            )
        # Normalize date-only fetched_at or ISO timestamp comparison
        fetched_cmp = f"{fetched}T00:00:00.000000Z" if len(fetched) == 10 else fetched
        if fetched_cmp > cutoff:
            raise BacktestLeakageError(
                f"Future data leakage detected: observation {row.get('id')!r} has "
                f"fetched_at={fetched!r} > as_of={cutoff!r}."
            )


class BacktestRepository:
    """SQLite repository for as-of indicator queries, leakage checks, and backtest runs."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def load_as_of_observations(
        self,
        indicator_id: str,
        *,
        as_of_date: str,
        include_backfilled: bool = False,
        snapshot_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Load indicator_observations known at as_of_date using fetched_at (not observed_at).
        Excludes backfilled=1 rows unless include_backfilled=True, and enforces leakage guard.
        """
        cutoff = as_of_cutoff_iso(as_of_date)
        clauses = ["indicator_id = ?", "fetched_at <= ?"]
        params: list[Any] = [indicator_id, cutoff]
        if snapshot_id is not None:
            clauses.append("(snapshot_id IS NULL OR snapshot_id = ?)")
            params.append(snapshot_id)

        all_as_of = [
            dict(r)
            for r in self.database.fetchall(
                f"""
                SELECT * FROM indicator_observations
                WHERE {' AND '.join(clauses)}
                ORDER BY fetched_at ASC, observed_at ASC, id ASC
                """,
                tuple(params),
            )
        ]

        assert_no_future_leakage(all_as_of, as_of_date)

        if include_backfilled:
            return {
                "observations": all_as_of,
                "excluded_backfilled": 0,
            }

        kept: list[dict[str, Any]] = []
        excluded_backfilled = 0
        for row in all_as_of:
            if int(row.get("backfilled") or 0) == 1:
                excluded_backfilled += 1
            else:
                kept.append(row)

        return {
            "observations": kept,
            "excluded_backfilled": excluded_backfilled,
        }

    def load_future_observations(
        self,
        indicator_id: str,
        *,
        after_date: str,
        horizon_end_date: str,
    ) -> list[dict[str, Any]]:
        """Load observations occurring in (after_date, horizon_end_date] for outcome comparison."""
        rows = self.database.fetchall(
            """
            SELECT * FROM indicator_observations
            WHERE indicator_id = ?
              AND substr(observed_at, 1, 10) > ?
              AND substr(observed_at, 1, 10) <= ?
            ORDER BY observed_at ASC, fetched_at ASC, id ASC
            """,
            (indicator_id, after_date[:10], horizon_end_date[:10]),
        )
        return [dict(r) for r in rows]

    def save_backtest_run(
        self,
        *,
        plan_hash: str,
        plan: dict[str, Any],
        snapshot_id: Optional[str],
        as_of_dates: Sequence[str],
        horizon_days: int,
        excluded_backfilled_count: int,
        summary: dict[str, Any],
        outcomes: Sequence[dict[str, Any]],
        run_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Persist a backtest run and its per-item outcome rows."""
        bid = str(run_id or uuid.uuid4()).strip()
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO backtest_runs (
                    id, plan_hash, plan_json, snapshot_id, as_of_dates_json,
                    horizon_days, excluded_backfilled_count, summary_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    bid,
                    plan_hash,
                    json.dumps(plan, sort_keys=True, ensure_ascii=False),
                    snapshot_id,
                    json.dumps(list(as_of_dates), ensure_ascii=False),
                    int(horizon_days),
                    int(excluded_backfilled_count),
                    json.dumps(summary, sort_keys=True, ensure_ascii=False),
                ),
            )
            for item in outcomes:
                oid = str(item.get("id") or uuid.uuid4())
                self.database.execute(
                    """
                    INSERT INTO backtest_outcomes (
                        id, backtest_run_id, as_of_date, item_type, item_id,
                        indicator_id, flagged, status_label, adequacy_status,
                        outcome, later_observed_count, details_json
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        oid,
                        bid,
                        str(item["as_of_date"]),
                        str(item["item_type"]),
                        str(item["item_id"]),
                        str(item["indicator_id"]),
                        1 if item.get("flagged") else 0,
                        str(item.get("status_label") or ""),
                        item.get("adequacy_status"),
                        str(item["outcome"]),
                        int(item.get("later_observed_count") or 0),
                        json.dumps(
                            item.get("details") or {},
                            sort_keys=True,
                            ensure_ascii=False,
                        ),
                    ),
                )
        loaded = self.get_backtest_run(bid)
        assert loaded is not None
        return loaded

    def get_backtest_run(self, run_id: str) -> Optional[dict[str, Any]]:
        """Retrieve a persisted backtest run with its outcome rows."""
        row = self.database.fetchone(
            "SELECT * FROM backtest_runs WHERE id = ?", (run_id,)
        )
        if row is None:
            return None
        d = dict(row)
        d["plan"] = json.loads(d.get("plan_json") or "{}")
        d["as_of_dates"] = json.loads(d.get("as_of_dates_json") or "[]")
        d["summary"] = json.loads(d.get("summary_json") or "{}")
        out_rows = self.database.fetchall(
            "SELECT * FROM backtest_outcomes WHERE backtest_run_id = ? ORDER BY as_of_date, item_type, item_id",
            (run_id,),
        )
        outcomes: list[dict[str, Any]] = []
        for o in out_rows:
            od = dict(o)
            od["flagged"] = bool(od.get("flagged"))
            od["details"] = json.loads(od.get("details_json") or "{}")
            outcomes.append(od)
        d["outcomes"] = outcomes
        return d

    def list_backtest_runs(self, *, limit: int = 20) -> list[dict[str, Any]]:
        """List recent backtest runs."""
        rows = self.database.fetchall(
            "SELECT * FROM backtest_runs ORDER BY created_at DESC LIMIT ?",
            (int(limit),),
        )
        results: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["as_of_dates"] = json.loads(d.get("as_of_dates_json") or "[]")
            d["summary"] = json.loads(d.get("summary_json") or "{}")
            results.append(d)
        return results
