"""Repository for append-only trend detection results and coverage-adjusted signal queries."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from database.database import Database


class TrendImmutabilityError(RuntimeError):
    """Raised when attempting to update or delete append-only trend_results rows."""


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


class TrendRepository:
    """SQLite repository for append-only trend_results and series queries."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def record_trend_result(self, result: dict[str, Any]) -> dict[str, Any]:
        tid = str(uuid.uuid4())
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO trend_results (
                    id, run_id, snapshot_id, evaluated_at, scope, series_id, method, n,
                    parameters_json, statistic, change_size, interval_low, interval_high,
                    interval_label, p_value_raw, p_value_adjusted, correction_method,
                    null_false_positive_rate, adequacy_status, adequacy_label, mdc_value,
                    below_mdc, survives_correction, status_label,
                    changepoints_json, burst_windows_json, source_events_json, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tid,
                    str(result["run_id"]),
                    result.get("snapshot_id"),
                    str(result.get("evaluated_at") or _utc_now_iso()),
                    str(result["scope"]),
                    str(result["series_id"]),
                    str(result["method"]),
                    int(result["n"]),
                    json.dumps(result.get("parameters") or {}, sort_keys=True),
                    result.get("statistic"),
                    result.get("change_size"),
                    result.get("interval_low"),
                    result.get("interval_high"),
                    str(
                        result.get("interval_label")
                        or "conditional on the model structure"
                    ),
                    result.get("p_value_raw"),
                    result.get("p_value_adjusted"),
                    str(result.get("correction_method") or "benjamini_hochberg"),
                    result.get("null_false_positive_rate"),
                    result.get("adequacy_status"),
                    result.get("adequacy_label"),
                    result.get("mdc_value"),
                    1 if result.get("below_mdc") else 0,
                    1 if result.get("survives_correction") else 0,
                    str(result["status_label"]),
                    json.dumps(result.get("changepoints") or []),
                    json.dumps(result.get("burst_windows") or []),
                    json.dumps(result.get("source_events") or []),
                    result.get("notes"),
                ),
            )
        row = self.database.fetchone("SELECT * FROM trend_results WHERE id = ?", (tid,))
        return self._deserialize(dict(row)) if row else {"id": tid}

    @staticmethod
    def _deserialize(row: dict[str, Any]) -> dict[str, Any]:
        d = dict(row)
        d["parameters"] = json.loads(d.get("parameters_json") or "{}")
        d["changepoints"] = json.loads(d.get("changepoints_json") or "[]")
        d["burst_windows"] = json.loads(d.get("burst_windows_json") or "[]")
        d["source_events"] = json.loads(d.get("source_events_json") or "[]")
        d["below_mdc"] = bool(d.get("below_mdc"))
        d["survives_correction"] = bool(d.get("survives_correction"))
        return d

    def update_trend_result(self, trend_id: str, **kwargs: Any) -> None:
        raise TrendImmutabilityError(
            "trend_results is append-only; updates are forbidden."
        )

    def delete_trend_result(self, trend_id: str) -> None:
        raise TrendImmutabilityError(
            "trend_results is append-only; deletes are forbidden."
        )

    def list_trend_results(
        self,
        *,
        scope: Optional[str] = None,
        run_id: Optional[str] = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if scope and scope != "all":
            clauses.append("scope = ?")
            params.append(scope)
        if run_id:
            clauses.append("run_id = ?")
            params.append(run_id)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(int(limit))
        try:
            rows = self.database.fetchall(
                f"SELECT * FROM trend_results {where_sql} ORDER BY evaluated_at DESC, rowid DESC LIMIT ?",
                tuple(params),
            )
        except Exception:
            return []
        return [self._deserialize(dict(r)) for r in rows]

    def get_reviewed_signal_week_rows(self) -> list[dict[str, Any]]:
        """Fetch reviewed, non-excluded signals with collection week and source for coverage-adjusted series."""
        rows = self.database.fetchall(
            """
            SELECT id, source_name, classification,
                   COALESCE(NULLIF(collection_date, ''), created_at) AS ts
            FROM signals
            WHERE COALESCE(excluded, 0) = 0
              AND review_status_at_collection = 'reviewed'
            ORDER BY ts ASC
            """
        )
        return [dict(r) for r in rows]

    def get_tool_health_fitness_rows(self) -> list[dict[str, Any]]:
        """Fetch weekly fitness rows from evolutionary_individuals for Tool Health trends."""
        try:
            rows = self.database.fetchall(
                """
                SELECT fitness, created_at
                FROM evolutionary_individuals
                WHERE fitness IS NOT NULL
                ORDER BY created_at ASC
                """
            )
            return [dict(r) for r in rows]
        except Exception:
            return []
