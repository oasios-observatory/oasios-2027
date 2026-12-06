"""Repository for human review triggers and scheduled scenario releases."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from database.database import Database

_NON_HUMAN_REVIEWERS = frozenset(
    {"", "auto", "llm", "system", "unknown", "unreviewed_import"}
)


class TriggerValidationError(ValueError):
    """Raised when a trigger decision violates human-review requirements."""


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


class TriggerRepository:
    """SQLite repository for review_triggers and scenario_releases."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def create_trigger_from_trend(
        self, trend_result: dict[str, Any]
    ) -> Optional[dict[str, Any]]:
        """Create an open trigger ONLY when a trend survives correction and is not insufficient or below MDC."""
        if str(trend_result.get("adequacy_status") or "") == "insufficient":
            return None
        if str(trend_result.get("status_label") or "") == "insufficient_data":
            return None
        if (
            bool(trend_result.get("below_mdc"))
            or str(trend_result.get("status_label") or "") == "below_detectable_change"
        ):
            return None
        if not bool(trend_result.get("survives_correction")):
            return None

        source_id = str(trend_result["id"])
        existing = self.database.fetchone(
            "SELECT * FROM review_triggers WHERE source_type = 'trend' AND source_id = ? AND status = 'open'",
            (source_id,),
        )
        if existing is not None:
            return dict(existing)

        tid = str(uuid.uuid4())
        summary = (
            f"Trend surviving BH correction on '{trend_result.get('series_id')}' "
            f"(slope={trend_result.get('statistic')}, p_adj={trend_result.get('p_value_adjusted')})"
        )
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO review_triggers (
                    id, source_type, source_id, created_at, snapshot_id,
                    summary, interval_low, interval_high, adequacy_status, mdc_value, status
                ) VALUES (?, 'trend', ?, ?, ?, ?, ?, ?, ?, ?, 'open')
                """,
                (
                    tid,
                    source_id,
                    _utc_now_iso(),
                    trend_result.get("snapshot_id"),
                    summary,
                    trend_result.get("interval_low"),
                    trend_result.get("interval_high"),
                    trend_result.get("adequacy_status"),
                    trend_result.get("mdc_value"),
                ),
            )
        row = self.database.fetchone(
            "SELECT * FROM review_triggers WHERE id = ?", (tid,)
        )
        return dict(row) if row else None

    def create_trigger_from_signpost(
        self,
        signpost: dict[str, Any],
        prev_status: Optional[dict[str, Any]],
        new_status: dict[str, Any],
    ) -> Optional[dict[str, Any]]:
        """Create an open trigger when a signpost changes status (never for insufficient_data)."""
        new_st = str(new_status.get("status") or "")
        if (
            new_st == "insufficient_data"
            or str(new_status.get("adequacy_status") or "") == "insufficient"
        ):
            return None
        prev_st = str((prev_status or {}).get("status") or "")
        if prev_st == new_st:
            return None

        source_id = str(new_status.get("id") or signpost["id"])
        existing = self.database.fetchone(
            "SELECT * FROM review_triggers WHERE source_type = 'signpost' AND source_id = ? AND status = 'open'",
            (source_id,),
        )
        if existing is not None:
            return dict(existing)

        tid = str(uuid.uuid4())
        summary = (
            f"Signpost '{signpost.get('signpost_key')}' ({signpost.get('archetype_id')}) "
            f"changed status: {prev_st or 'none'} -> {new_st} (value={new_status.get('evidence_value')})"
        )
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO review_triggers (
                    id, source_type, source_id, created_at, snapshot_id,
                    summary, interval_low, interval_high, adequacy_status, mdc_value, status
                ) VALUES (?, 'signpost', ?, ?, ?, ?, ?, ?, ?, ?, 'open')
                """,
                (
                    tid,
                    source_id,
                    _utc_now_iso(),
                    new_status.get("snapshot_id"),
                    summary,
                    new_status.get("interval_low"),
                    new_status.get("interval_high"),
                    new_status.get("adequacy_status"),
                    None,
                ),
            )
        row = self.database.fetchone(
            "SELECT * FROM review_triggers WHERE id = ?", (tid,)
        )
        return dict(row) if row else None

    def list_triggers(self, *, status: str = "open") -> list[dict[str, Any]]:
        try:
            if status and status != "all":
                rows = self.database.fetchall(
                    "SELECT * FROM review_triggers WHERE status = ? ORDER BY created_at DESC",
                    (status,),
                )
            else:
                rows = self.database.fetchall(
                    "SELECT * FROM review_triggers ORDER BY created_at DESC"
                )
            return [dict(r) for r in rows]
        except Exception:
            return []

    def get_trigger(self, trigger_id: str) -> Optional[dict[str, Any]]:
        row = self.database.fetchone(
            "SELECT * FROM review_triggers WHERE id = ?", (trigger_id,)
        )
        return dict(row) if row is not None else None

    def decide_trigger(
        self,
        trigger_id: str,
        *,
        decision: str,
        reviewer: str,
        note: str,
    ) -> dict[str, Any]:
        if decision not in ("accepted", "dismissed"):
            raise TriggerValidationError(f"Invalid trigger decision {decision!r}.")
        clean_rev = str(reviewer or "").strip()
        if clean_rev.lower() in _NON_HUMAN_REVIEWERS or len(clean_rev) < 2:
            raise TriggerValidationError("A named human reviewer is required.")
        clean_note = str(note or "").strip()
        if len(clean_note) < 3:
            raise TriggerValidationError("A non-empty decision_note is required.")
        existing = self.get_trigger(trigger_id)
        if existing is None:
            raise TriggerValidationError(f"Unknown trigger_id: {trigger_id!r}")

        with self.database.transaction():
            self.database.execute(
                """
                UPDATE review_triggers
                SET status = ?, reviewer = ?, decided_at = ?, decision_note = ?
                WHERE id = ?
                """,
                (decision, clean_rev, _utc_now_iso(), clean_note, trigger_id),
            )
        row = self.get_trigger(trigger_id)
        assert row is not None
        return row

    def sync_triggers_from_results(self) -> dict[str, int]:
        """Scan stored trend_results and signpost_status to create open triggers for eligible changes."""
        created_trends = 0
        for t in self.database.fetchall(
            "SELECT * FROM trend_results ORDER BY evaluated_at ASC, rowid ASC"
        ):
            d = dict(t)
            d["below_mdc"] = bool(d.get("below_mdc"))
            d["survives_correction"] = bool(d.get("survives_correction"))
            if self.create_trigger_from_trend(d) is not None:
                created_trends += 1

        created_sps = 0
        for sp in self.database.fetchall(
            "SELECT * FROM signposts WHERE status = 'active'"
        ):
            sp_d = dict(sp)
            hist = [
                dict(r)
                for r in self.database.fetchall(
                    "SELECT * FROM signpost_status WHERE signpost_id = ? ORDER BY evaluated_at ASC, rowid ASC",
                    (sp_d["id"],),
                )
            ]
            if not hist:
                continue
            prev = hist[-2] if len(hist) >= 2 else None
            if self.create_trigger_from_signpost(sp_d, prev, hist[-1]) is not None:
                created_sps += 1
        return {"trend_triggers": created_trends, "signpost_triggers": created_sps}

    def count_scenarios_in_month(self, year_month: Optional[str] = None) -> int:
        ym = year_month or datetime.now(timezone.utc).strftime("%Y-%m")
        try:
            row = self.database.fetchone(
                "SELECT COALESCE(SUM(scenario_count), 0) AS total FROM scenario_releases WHERE dry_run = 0 AND substr(created_at, 1, 7) = ?",
                (ym,),
            )
            return int(row["total"]) if row else 0
        except Exception:
            return 0

    def record_release(self, payload: dict[str, Any]) -> dict[str, Any]:
        rid = str(payload.get("release_id") or uuid.uuid4())
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO scenario_releases (
                    release_id, created_at, cadence, snapshot_id,
                    model_name, model_digest, influence_model_version,
                    consistency_matrix_version, prompt_version,
                    config_json, experiment_ids_json, parameter_sets_json,
                    scenario_count, dry_run
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid,
                    str(payload.get("created_at") or _utc_now_iso()),
                    str(payload["cadence"]),
                    str(payload["snapshot_id"]),
                    str(payload["model_name"]),
                    str(payload["model_digest"]),
                    str(payload["influence_model_version"]),
                    payload.get("consistency_matrix_version"),
                    str(payload["prompt_version"]),
                    json.dumps(payload.get("config") or {}, sort_keys=True),
                    json.dumps(payload.get("experiment_ids") or []),
                    json.dumps(payload.get("parameter_sets") or [], sort_keys=True),
                    int(payload.get("scenario_count") or 0),
                    1 if payload.get("dry_run") else 0,
                ),
            )
        row = self.get_release(rid)
        assert row is not None
        return row

    @staticmethod
    def _deserialize_release(row: dict[str, Any]) -> dict[str, Any]:
        d = dict(row)
        d["config"] = json.loads(d.get("config_json") or "{}")
        d["experiment_ids"] = json.loads(d.get("experiment_ids_json") or "[]")
        d["parameter_sets"] = json.loads(d.get("parameter_sets_json") or "[]")
        d["dry_run"] = bool(d.get("dry_run"))
        return d

    def get_release(self, release_id: str) -> Optional[dict[str, Any]]:
        row = self.database.fetchone(
            "SELECT * FROM scenario_releases WHERE release_id = ?", (release_id,)
        )
        return self._deserialize_release(dict(row)) if row is not None else None

    def list_releases(self) -> list[dict[str, Any]]:
        try:
            rows = self.database.fetchall(
                "SELECT * FROM scenario_releases ORDER BY created_at DESC, rowid DESC"
            )
            return [self._deserialize_release(dict(r)) for r in rows]
        except Exception:
            return []
