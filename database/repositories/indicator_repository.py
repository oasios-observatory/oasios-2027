"""Repository for world indicators, append-only observations, and freshness checks."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional


from database.database import Database
from database.repositories.collection_repository import CollectionRepository
from signal_intelligence.connectors.source_registry import (
    SourceAccessError,
    SourceRegistry,
)


class IndicatorImmutabilityError(RuntimeError):
    """Raised when attempting to update or delete append-only indicator observations."""


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def compute_observation_hash(
    *,
    indicator_id: str,
    observed_at: str,
    period_start: str,
    period_end: str,
    value: float,
    source_url: str,
) -> str:
    canonical = {
        "indicator_id": str(indicator_id).strip(),
        "observed_at": str(observed_at).strip(),
        "period_start": str(period_start).strip(),
        "period_end": str(period_end).strip(),
        "value": float(value),
        "source_url": str(source_url).strip(),
    }
    encoded = json.dumps(
        canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


class IndicatorRepository:
    """SQLite repository for world indicators and append-only indicator observations."""

    def __init__(self, database: Database) -> None:
        self.database = database

    @staticmethod
    def _parse_indicators_yaml(text: str) -> list[dict[str, Any]]:
        try:
            import yaml  # type: ignore

            raw = yaml.safe_load(text) or {}
            return list(raw.get("indicators") or [])
        except ImportError:
            pass
        items: list[dict[str, Any]] = []
        current: Optional[dict[str, Any]] = None
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or line == "indicators:":
                continue
            if line.startswith("- "):
                if current is not None:
                    items.append(current)
                current = {}
                line = line[2:].strip()
            if current is None or ":" not in line:
                continue
            k, v = line.split(":", 1)
            k = k.strip()
            v = v.strip()
            if (v.startswith('"') and v.endswith('"')) or (
                v.startswith("'") and v.endswith("'")
            ):
                v = v[1:-1]
            if v.lower() == "true":
                val: Any = True
            elif v.lower() == "false":
                val = False
            else:
                val = v
            current[k] = val
        if current is not None:
            items.append(current)
        return items

    def sync_from_config(
        self,
        config_path: str | Path = Path("config/indicators.yaml"),
        *,
        registry: Optional[SourceRegistry] = None,
    ) -> list[dict[str, Any]]:
        """Synchronize indicator definitions from YAML config, enforcing registry review status."""
        path = Path(config_path)
        if not path.exists():
            return self.list_indicators()
        items = self._parse_indicators_yaml(path.read_text(encoding="utf-8"))
        reg = registry or SourceRegistry()
        reg.sync_to_database(self.database)

        for item in items:
            ind_id = str(item["id"]).strip()
            src_id = str(item["source_id"]).strip().lower()
            try:
                reg.assert_allowed(
                    src_id, allow_conditional_if_reviewed=False, allow_unreviewed=False
                )
                if str(item.get("defined_by") or "").strip().lower() == "pending":
                    status = "blocked_until_reviewed"
                    item["active"] = False
                    blocked_reason = item.get("blocked_reason") or (
                        "Candidate indicator awaiting human completion (defined_by: pending)."
                    )
                else:
                    status = str(item.get("status") or "active")
                    if status == "blocked_until_reviewed":
                        status = "active"
                    blocked_reason = (
                        item.get("blocked_reason") if status != "active" else None
                    )
            except SourceAccessError as exc:
                status = "blocked_until_reviewed"
                blocked_reason = str(exc)

            with self.database.transaction():
                self.database.execute(
                    """
                    INSERT INTO indicators (
                        id, name, definition, unit, source_id, update_frequency,
                        expected_next_update, direction_note, licence_note,
                        active, status, blocked_reason
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        name = excluded.name,
                        definition = excluded.definition,
                        unit = excluded.unit,
                        source_id = excluded.source_id,
                        update_frequency = excluded.update_frequency,
                        expected_next_update = excluded.expected_next_update,
                        direction_note = excluded.direction_note,
                        licence_note = excluded.licence_note,
                        active = excluded.active,
                        status = excluded.status,
                        blocked_reason = excluded.blocked_reason
                    """,
                    (
                        ind_id,
                        str(item["name"]),
                        str(item["definition"]),
                        str(item["unit"]),
                        src_id,
                        str(item.get("update_frequency") or "monthly"),
                        item.get("expected_next_update"),
                        str(item.get("direction_note") or ""),
                        str(item.get("licence_note") or ""),
                        1 if bool(item.get("active", True)) else 0,
                        status,
                        blocked_reason,
                    ),
                )
        return self.list_indicators()

    def register_indicator(
        self,
        *,
        indicator_id: str,
        name: str,
        definition: str,
        unit: str,
        source_id: str,
        update_frequency: str,
        expected_next_update: Optional[str],
        direction_note: str,
        licence_note: str,
        active: bool = True,
        registry: Optional[SourceRegistry] = None,
    ) -> dict[str, Any]:
        """Register or update an indicator definition in SQLite."""
        reg = registry or SourceRegistry()
        src_key = str(source_id).strip().lower()
        try:
            reg.assert_allowed(
                src_key, allow_conditional_if_reviewed=False, allow_unreviewed=False
            )
            status = "active" if active else "inactive"
            blocked_reason = None
        except SourceAccessError as exc:
            status = "blocked_until_reviewed"
            blocked_reason = str(exc)

        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO indicators (
                    id, name, definition, unit, source_id, update_frequency,
                    expected_next_update, direction_note, licence_note,
                    active, status, blocked_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    definition = excluded.definition,
                    unit = excluded.unit,
                    source_id = excluded.source_id,
                    update_frequency = excluded.update_frequency,
                    expected_next_update = excluded.expected_next_update,
                    direction_note = excluded.direction_note,
                    licence_note = excluded.licence_note,
                    active = excluded.active,
                    status = excluded.status,
                    blocked_reason = excluded.blocked_reason
                """,
                (
                    indicator_id,
                    name,
                    definition,
                    unit,
                    src_key,
                    update_frequency,
                    expected_next_update,
                    direction_note,
                    licence_note,
                    1 if active else 0,
                    status,
                    blocked_reason,
                ),
            )
        row = self.get_indicator(indicator_id)
        assert row is not None
        return row

    def list_indicators(self, *, active_only: bool = False) -> list[dict[str, Any]]:
        where = "WHERE active = 1" if active_only else ""
        rows = self.database.fetchall(
            f"SELECT * FROM indicators {where} ORDER BY id ASC"
        )
        return [dict(r) for r in rows]

    def get_indicator(self, indicator_id: str) -> Optional[dict[str, Any]]:
        row = self.database.fetchone(
            "SELECT * FROM indicators WHERE id = ?", (indicator_id,)
        )
        return dict(row) if row is not None else None

    def append_observation(
        self,
        *,
        indicator_id: str,
        observed_at: str,
        period_start: str,
        period_end: str,
        value: float,
        source_url: str,
        snapshot_id: Optional[str] = None,
        backfilled: int = 0,
        source_published_at: Optional[str] = None,
    ) -> dict[str, Any]:
        """Append a new observation; identical observations deduplicate, revisions append a new row."""
        c_hash = compute_observation_hash(
            indicator_id=indicator_id,
            observed_at=observed_at,
            period_start=period_start,
            period_end=period_end,
            value=float(value),
            source_url=source_url,
        )
        existing = self.database.fetchone(
            """
            SELECT * FROM indicator_observations
            WHERE indicator_id = ? AND period_start = ? AND period_end = ? AND content_hash = ?
            """,
            (indicator_id, period_start, period_end, c_hash),
        )
        if existing is not None:
            d = dict(existing)
            d["created"] = False
            return d

        oid = str(uuid.uuid4())
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO indicator_observations (
                    id, indicator_id, observed_at, period_start, period_end,
                    value, source_url, snapshot_id, fetched_at, content_hash,
                    backfilled, source_published_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    oid,
                    indicator_id,
                    observed_at,
                    period_start,
                    period_end,
                    float(value),
                    source_url,
                    snapshot_id,
                    _utc_now_iso(),
                    c_hash,
                    1 if int(backfilled or 0) else 0,
                    source_published_at,
                ),
            )
        row = self.database.fetchone(
            "SELECT * FROM indicator_observations WHERE id = ?", (oid,)
        )
        d = dict(row) if row is not None else {"id": oid}
        d["created"] = True
        return d

    def update_observation(self, observation_id: str, **kwargs: Any) -> None:
        """Forbidden: indicator_observations is append-only."""
        raise IndicatorImmutabilityError(
            "indicator_observations is append-only; revised values must be appended as new rows."
        )

    def delete_observation(self, observation_id: str) -> None:
        """Forbidden: indicator_observations is append-only."""
        raise IndicatorImmutabilityError(
            "indicator_observations is append-only; observations cannot be deleted."
        )

    def get_observations(self, indicator_id: str) -> list[dict[str, Any]]:
        rows = self.database.fetchall(
            """
            SELECT * FROM indicator_observations
            WHERE indicator_id = ?
            ORDER BY observed_at ASC, fetched_at ASC, rowid ASC
            """,
            (indicator_id,),
        )
        return [dict(r) for r in rows]

    def get_latest_observation(self, indicator_id: str) -> Optional[dict[str, Any]]:
        row = self.database.fetchone(
            """
            SELECT * FROM indicator_observations
            WHERE indicator_id = ?
            ORDER BY observed_at DESC, fetched_at DESC, rowid DESC
            LIMIT 1
            """,
            (indicator_id,),
        )
        return dict(row) if row is not None else None

    def get_indicator_summary(
        self, *, as_of_date: Optional[date] = None, grace_days: int = 7
    ) -> list[dict[str, Any]]:
        today = as_of_date or datetime.now(timezone.utc).date()
        out: list[dict[str, Any]] = []
        for ind in self.list_indicators():
            obs = self.get_observations(str(ind["id"]))
            latest = obs[-1] if obs else None
            expected_raw = ind.get("expected_next_update")
            if ind.get("status") == "blocked_until_reviewed":
                freshness = "blocked_until_reviewed"
            elif not obs:
                if (
                    expected_raw
                    and date.fromisoformat(str(expected_raw)[:10])
                    + timedelta(days=grace_days)
                    < today
                ):
                    freshness = "stale"
                else:
                    freshness = "no_observations"
            elif expected_raw:
                exp_dt = date.fromisoformat(str(expected_raw)[:10])
                latest_dt = date.fromisoformat(str(latest["observed_at"])[:10])
                if exp_dt + timedelta(days=grace_days) < today and latest_dt < exp_dt:
                    freshness = "stale"
                else:
                    freshness = "ok"
            else:
                freshness = "ok"

            out.append(
                {
                    **ind,
                    "observation_count": len(obs),
                    "latest_value": latest["value"] if latest else None,
                    "latest_observed_at": latest["observed_at"] if latest else None,
                    "freshness": freshness,
                    "adequacy": self.get_latest_adequacy(str(ind["id"])),
                    "series": [
                        {"observed_at": o["observed_at"], "value": o["value"]}
                        for o in obs
                    ],
                }
            )
        return out

    def check_freshness(
        self,
        *,
        as_of_date: Optional[date] = None,
        grace_days: int = 7,
    ) -> list[dict[str, Any]]:
        """Create collection_alerts rows for active reviewed indicators that missed their expected update + grace period."""
        today = as_of_date or datetime.now(timezone.utc).date()
        col_repo = CollectionRepository(self.database)
        open_alerts = col_repo.get_alerts(status="open")
        existing_stale = {
            (
                str(a["source_id"]),
                str((a.get("details") or {}).get("indicator_id") or ""),
            )
            for a in open_alerts
            if a.get("alert_type") == "indicator_stale"
        }

        alerts_created: list[dict[str, Any]] = []
        for item in self.get_indicator_summary(as_of_date=today, grace_days=grace_days):
            if item.get("status") != "active" or item.get("freshness") != "stale":
                continue
            key = (str(item["source_id"]), str(item["id"]))
            if key in existing_stale:
                continue
            alert = col_repo.create_alert(
                source_id=str(item["source_id"]),
                alert_type="indicator_stale",
                severity="warning",
                message=(
                    f"Indicator '{item['id']}' missed expected update {item.get('expected_next_update')} "
                    f"(grace={grace_days}d, as_of={today.isoformat()})."
                ),
                details={
                    "indicator_id": item["id"],
                    "expected_next_update": item.get("expected_next_update"),
                    "latest_observed_at": item.get("latest_observed_at"),
                    "grace_days": grace_days,
                },
            )
            alerts_created.append(alert)
        return alerts_created

    def record_adequacy_evaluation(self, evaluation: dict[str, Any]) -> dict[str, Any]:
        """Append an indicator adequacy evaluation row (append-only)."""
        aid = str(uuid.uuid4())
        reasons_json = json.dumps(
            list(evaluation.get("reasons") or []), ensure_ascii=False
        )
        thresholds_json = json.dumps(
            dict(evaluation.get("thresholds") or {}), sort_keys=True, ensure_ascii=False
        )
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO indicator_adequacy (
                    id, indicator_id, evaluated_at, snapshot_id,
                    n_observations, n_realtime, n_backfilled,
                    history_start, history_days, expected_interval_days, median_interval_days,
                    missing_rate, revision_rate,
                    seasonality_period, seasonality_strength, seasonality_status,
                    noise_level, mdc_value, mdc_unit, mdc_per,
                    mdc_method, mdc_alpha, mdc_power, mdc_runs, mdc_seed,
                    adequacy_status, reasons_json, thresholds_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    aid,
                    str(evaluation["indicator_id"]),
                    str(evaluation.get("evaluated_at") or _utc_now_iso()),
                    evaluation.get("snapshot_id"),
                    int(evaluation["n_observations"]),
                    int(evaluation.get("n_realtime") or 0),
                    int(evaluation.get("n_backfilled") or 0),
                    evaluation.get("history_start"),
                    int(evaluation.get("history_days") or 0),
                    float(evaluation["expected_interval_days"]),
                    evaluation.get("median_interval_days"),
                    float(evaluation.get("missing_rate") or 0.0),
                    float(evaluation.get("revision_rate") or 0.0),
                    evaluation.get("seasonality_period"),
                    evaluation.get("seasonality_strength"),
                    str(evaluation.get("seasonality_status") or "not testable"),
                    evaluation.get("noise_level"),
                    evaluation.get("mdc_value"),
                    evaluation.get("mdc_unit"),
                    str(evaluation.get("mdc_per") or "per year"),
                    str(evaluation["mdc_method"]),
                    float(evaluation["mdc_alpha"]),
                    float(evaluation["mdc_power"]),
                    int(evaluation["mdc_runs"]),
                    int(evaluation["mdc_seed"]),
                    str(evaluation["adequacy_status"]),
                    reasons_json,
                    thresholds_json,
                ),
            )
        row = self.database.fetchone(
            "SELECT * FROM indicator_adequacy WHERE id = ?", (aid,)
        )
        return self._deserialize_adequacy(dict(row)) if row else {"id": aid}

    @staticmethod
    def _deserialize_adequacy(row: dict[str, Any]) -> dict[str, Any]:
        d = dict(row)
        d["reasons"] = json.loads(d.get("reasons_json") or "[]")
        d["thresholds"] = json.loads(d.get("thresholds_json") or "{}")
        return d

    def get_adequacy_history(self, indicator_id: str) -> list[dict[str, Any]]:
        try:
            rows = self.database.fetchall(
                "SELECT * FROM indicator_adequacy WHERE indicator_id = ? ORDER BY evaluated_at ASC, rowid ASC",
                (indicator_id,),
            )
        except Exception:
            return []
        return [self._deserialize_adequacy(dict(r)) for r in rows]

    def get_latest_adequacy(self, indicator_id: str) -> Optional[dict[str, Any]]:
        try:
            row = self.database.fetchone(
                "SELECT * FROM indicator_adequacy WHERE indicator_id = ? ORDER BY evaluated_at DESC, rowid DESC LIMIT 1",
                (indicator_id,),
            )
        except Exception:
            return None
        return self._deserialize_adequacy(dict(row)) if row is not None else None
