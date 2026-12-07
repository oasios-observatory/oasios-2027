"""Repository for scheduled collection runs, weekly coverage, source events, and alerts."""

from __future__ import annotations

import json
import statistics
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from database.database import Database


def _now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _iso_week_from_date(date_str: str) -> str:
    raw = str(date_str or "").strip()
    if len(raw) >= 10:
        try:
            dt = datetime.fromisoformat(raw[:10])
            return dt.strftime("%Y-W%W")
        except ValueError:
            pass
    return ""


class CollectionRepository:
    """Encapsulates SQLite persistence for collection_runs, source_events, collection_alerts, and source_coverage."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def record_collection_run(
        self,
        *,
        source_id: str,
        started_at: str,
        ended_at: Optional[str] = None,
        items_fetched: int = 0,
        items_kept: int = 0,
        items_rejected: int = 0,
        rejection_reasons: Optional[dict[str, int]] = None,
        duplicates_count: int = 0,
        rate_limit_events: int = 0,
        error_text: Optional[str] = None,
        review_status_at_run: str = "reviewed",
        access_class_at_run: str = "OPEN",
        run_id: Optional[str] = None,
    ) -> dict[str, Any]:
        rid = run_id or str(uuid.uuid4())
        end_ts = ended_at or _now_iso()
        reasons_json = json.dumps(rejection_reasons or {}, ensure_ascii=False)
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO collection_runs (
                    run_id, source_id, started_at, ended_at,
                    items_fetched, items_kept, items_rejected, rejection_reasons_json,
                    duplicates_count, rate_limit_events, error_text,
                    review_status_at_run, access_class_at_run
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid,
                    str(source_id).strip().lower(),
                    started_at,
                    end_ts,
                    int(items_fetched),
                    int(items_kept),
                    int(items_rejected),
                    reasons_json,
                    int(duplicates_count),
                    int(rate_limit_events),
                    error_text,
                    str(review_status_at_run),
                    str(access_class_at_run),
                ),
            )
        return self.get_collection_run(rid) or {"run_id": rid, "source_id": source_id}

    def get_collection_run(self, run_id: str) -> Optional[dict[str, Any]]:
        row = self.database.fetchone(
            "SELECT * FROM collection_runs WHERE run_id = ?", (run_id,)
        )
        if row is None:
            return None
        d = dict(row)
        d["rejection_reasons"] = json.loads(d.get("rejection_reasons_json") or "{}")
        return d

    def get_collection_runs(
        self,
        *,
        source_id: Optional[str] = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        if source_id:
            rows = self.database.fetchall(
                "SELECT * FROM collection_runs WHERE source_id = ? ORDER BY started_at DESC LIMIT ?",
                (str(source_id).strip().lower(), int(limit)),
            )
        else:
            rows = self.database.fetchall(
                "SELECT * FROM collection_runs ORDER BY started_at DESC LIMIT ?",
                (int(limit),),
            )
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["rejection_reasons"] = json.loads(d.get("rejection_reasons_json") or "{}")
            out.append(d)
        return out

    def record_source_event(
        self,
        *,
        source_id: str,
        event_type: str,
        event_date: str,
        description: str,
        metadata: Optional[dict[str, Any]] = None,
        event_id: Optional[str] = None,
    ) -> dict[str, Any]:
        eid = event_id or str(uuid.uuid4())
        meta_json = json.dumps(metadata or {}, ensure_ascii=False)
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO source_events (
                    event_id, source_id, event_type, event_date, description, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    eid,
                    str(source_id).strip().lower(),
                    event_type,
                    event_date,
                    description,
                    meta_json,
                ),
            )
        row = self.database.fetchone(
            "SELECT * FROM source_events WHERE event_id = ?", (eid,)
        )
        return dict(row) if row else {"event_id": eid, "source_id": source_id}

    def get_source_events(
        self, *, source_id: Optional[str] = None
    ) -> list[dict[str, Any]]:
        if source_id:
            rows = self.database.fetchall(
                "SELECT * FROM source_events WHERE source_id = ? ORDER BY event_date DESC",
                (str(source_id).strip().lower(),),
            )
        else:
            rows = self.database.fetchall(
                "SELECT * FROM source_events ORDER BY event_date DESC"
            )
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["metadata"] = json.loads(d.get("metadata_json") or "{}")
            d["iso_week"] = _iso_week_from_date(str(d.get("event_date") or ""))
            out.append(d)
        return out

    def create_alert(
        self,
        *,
        source_id: str,
        alert_type: str,
        message: str,
        run_id: Optional[str] = None,
        severity: str = "warning",
        details: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        aid = str(uuid.uuid4())
        details_json = json.dumps(details or {}, ensure_ascii=False)
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO collection_alerts (
                    alert_id, run_id, source_id, alert_type, severity, status, message, details_json
                ) VALUES (?, ?, ?, ?, ?, 'open', ?, ?)
                """,
                (
                    aid,
                    run_id,
                    str(source_id).strip().lower(),
                    alert_type,
                    severity,
                    message,
                    details_json,
                ),
            )
        row = self.database.fetchone(
            "SELECT * FROM collection_alerts WHERE alert_id = ?", (aid,)
        )
        return dict(row) if row else {"alert_id": aid}

    def get_alerts(
        self,
        *,
        status: Optional[str] = "open",
        source_id: Optional[str] = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status and status != "all":
            clauses.append("status = ?")
            params.append(status)
        if source_id:
            clauses.append("source_id = ?")
            params.append(str(source_id).strip().lower())
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(int(limit))
        rows = self.database.fetchall(
            f"SELECT * FROM collection_alerts {where_sql} ORDER BY created_at DESC LIMIT ?",
            tuple(params),
        )
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["details"] = json.loads(d.get("details_json") or "{}")
            out.append(d)
        return out

    def resolve_alert(self, alert_id: str) -> bool:
        with self.database.transaction():
            cur = self.database.execute(
                "UPDATE collection_alerts SET status = 'resolved', resolved_at = ? WHERE alert_id = ?",
                (_now_iso(), alert_id),
            )
            return int(cur.rowcount) > 0

    def get_weekly_coverage(
        self,
        *,
        weeks: int = 8,
        anomaly_factor: float = 2.0,
    ) -> list[dict[str, Any]]:
        """Return weekly source coverage with trailing 4-week median, anomaly flags, and source_events."""
        rows = self.database.fetchall(
            """
            SELECT source_id, iso_week, run_count, items_fetched, items_kept,
                   items_rejected, duplicates_count, rate_limit_events
            FROM source_coverage
            ORDER BY source_id ASC, iso_week ASC
            """
        )
        events = self.get_source_events()
        events_by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for ev in events:
            key = (str(ev["source_id"]), str(ev.get("iso_week") or ""))
            events_by_key.setdefault(key, []).append(
                {
                    "event_id": ev["event_id"],
                    "event_type": ev["event_type"],
                    "event_date": ev["event_date"],
                    "description": ev["description"],
                }
            )

        by_source: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            d = dict(r)
            by_source.setdefault(str(d["source_id"]), []).append(d)

        results: list[dict[str, Any]] = []
        for src, src_rows in sorted(by_source.items()):
            # Keep all weeks for median calculation, then slice trailing `weeks`
            history_kept: list[int] = []
            enriched_rows: list[dict[str, Any]] = []
            for item in src_rows:
                kept = int(item["items_kept"] or 0)
                trailing = history_kept[-4:]
                trailing_med = float(statistics.median(trailing)) if trailing else None

                anomaly = False
                anomaly_reason: Optional[str] = None
                if kept == 0:
                    anomaly = True
                    anomaly_reason = "zero_items_kept"
                elif trailing_med is not None and trailing_med > 0.0:
                    if kept > trailing_med * anomaly_factor:
                        anomaly = True
                        anomaly_reason = (
                            f"spike ({kept} > {trailing_med:.1f} * {anomaly_factor})"
                        )
                    elif kept < trailing_med / anomaly_factor:
                        anomaly = True
                        anomaly_reason = (
                            f"drop ({kept} < {trailing_med:.1f} / {anomaly_factor})"
                        )

                ev_list = events_by_key.get((src, str(item["iso_week"])), [])
                enriched_rows.append(
                    {
                        **item,
                        "trailing_4w_median": (
                            round(trailing_med, 2) if trailing_med is not None else None
                        ),
                        "anomaly_flag": anomaly,
                        "anomaly_reason": anomaly_reason,
                        "events": ev_list,
                        "event_note": (
                            "; ".join(
                                f"[{e['event_type']}] {e['description']}"
                                for e in ev_list
                            )
                            if ev_list
                            else None
                        ),
                    }
                )
                history_kept.append(kept)

            results.extend(enriched_rows[-weeks:] if weeks > 0 else enriched_rows)

        results.sort(key=lambda r: (r["iso_week"], r["source_id"]), reverse=True)
        return results

    def list_source_registry(self) -> list[dict[str, Any]]:
        """Return all rows from source_registry ordered by source_id."""
        rows = self.database.fetchall(
            "SELECT * FROM source_registry ORDER BY source_id ASC"
        )
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["reviewed"] = bool(d.get("reviewed"))
            d["metadata_allowed"] = bool(d.get("metadata_allowed"))
            d["full_text_allowed"] = bool(d.get("full_text_allowed"))
            out.append(d)
        return out
