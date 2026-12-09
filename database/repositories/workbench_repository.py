"""Repository for Time-Series Workbench definitions, observations, plans, runs, and forecast baselines."""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any, Optional, Sequence

from database.database import Database


def compute_definition_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(
        {
            "name": str(payload.get("name") or ""),
            "source_type": str(payload.get("source_type") or ""),
            "source_reference": str(payload.get("source_reference") or ""),
            "query_text": str(payload.get("query_text") or ""),
            "classifier_version": str(payload.get("classifier_version") or ""),
            "frequency": str(payload.get("frequency") or ""),
            "transformation": str(payload.get("transformation") or "none"),
            "time_basis": str(payload.get("time_basis") or "publication_date"),
            "mode": str(payload.get("mode") or "retrospective"),
        },
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def compute_plan_hash(plan: dict[str, Any]) -> str:
    canonical = json.dumps(
        {
            "question": str(plan.get("question") or ""),
            "series_id": str(plan.get("series_id") or ""),
            "recipe": str(plan.get("recipe") or ""),
            "parameters": plan.get("parameters") or {},
            "cutoff_date": str(plan.get("cutoff_date") or ""),
            "no_effect_criterion": str(plan.get("no_effect_criterion") or ""),
        },
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


class WorkbenchRepository:
    """Manages immutable series definitions, observations, analysis plans, and runs."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def create_series_definition(
        self,
        *,
        name: str,
        source_type: str,
        source_reference: str,
        frequency: str,
        created_by: str,
        query_text: Optional[str] = None,
        classifier_version: Optional[str] = None,
        transformation: str = "none",
        time_basis: str = "publication_date",
        mode: str = "retrospective",
        version: Optional[int] = None,
    ) -> dict[str, Any]:
        if not name.strip():
            raise ValueError("Series name is required.")
        if not created_by.strip():
            raise ValueError("created_by is required.")
        existing = self.database.fetchall(
            "SELECT MAX(version) AS max_v FROM series_definitions WHERE name = ?",
            (name.strip(),),
        )
        next_ver = (
            int(version)
            if version is not None
            else (int(existing[0]["max_v"] or 0) + 1 if existing else 1)
        )
        sid = str(uuid.uuid4())
        def_hash = compute_definition_hash(
            {
                "name": name.strip(),
                "source_type": source_type,
                "source_reference": source_reference,
                "query_text": query_text,
                "classifier_version": classifier_version,
                "frequency": frequency,
                "transformation": transformation,
                "time_basis": time_basis,
                "mode": mode,
            }
        )
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO series_definitions (
                    id, name, version, source_type, source_reference,
                    query_text, classifier_version, frequency, transformation,
                    time_basis, mode, created_by, definition_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sid,
                    name.strip(),
                    next_ver,
                    source_type,
                    source_reference,
                    query_text,
                    classifier_version,
                    frequency,
                    transformation,
                    time_basis,
                    mode,
                    created_by.strip(),
                    def_hash,
                ),
            )
        return self.get_series_definition(sid)  # type: ignore[return-value]

    def create_new_version(
        self,
        previous_series_id: str,
        *,
        created_by: str,
        **overrides: Any,
    ) -> dict[str, Any]:
        prev = self.get_series_definition(previous_series_id)
        if prev is None:
            raise ValueError(f"Unknown series_definition: {previous_series_id!r}")
        params = {
            "name": overrides.get("name", prev["name"]),
            "source_type": overrides.get("source_type", prev["source_type"]),
            "source_reference": overrides.get(
                "source_reference", prev["source_reference"]
            ),
            "query_text": overrides.get("query_text", prev["query_text"]),
            "classifier_version": overrides.get(
                "classifier_version", prev["classifier_version"]
            ),
            "frequency": overrides.get("frequency", prev["frequency"]),
            "transformation": overrides.get("transformation", prev["transformation"]),
            "time_basis": overrides.get("time_basis", prev["time_basis"]),
            "mode": overrides.get("mode", prev["mode"]),
            "created_by": created_by,
        }
        return self.create_series_definition(**params)

    def get_series_definition(self, series_id: str) -> Optional[dict[str, Any]]:
        row = self.database.fetchone(
            "SELECT * FROM series_definitions WHERE id = ?", (series_id,)
        )
        return dict(row) if row is not None else None

    def list_series_definitions(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.database.fetchall(
            "SELECT * FROM series_definitions ORDER BY name ASC, version DESC LIMIT ?",
            (int(limit),),
        )
        return [dict(r) for r in rows]

    def append_observations(
        self,
        series_id: str,
        observations: Sequence[dict[str, Any]],
    ) -> dict[str, int]:
        inserted = 0
        skipped = 0
        with self.database.transaction():
            for obs in observations:
                oid = str(uuid.uuid4())
                mode = str(obs.get("mode") or "retrospective")
                backfilled = int(
                    obs.get("backfilled", 1 if mode == "retrospective" else 0)
                )
                cur = self.database.execute(
                    """
                    INSERT OR IGNORE INTO series_observations (
                        id, series_id, period_start, period_end, observed_at,
                        value, mode, backfilled, source_url
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        oid,
                        series_id,
                        str(obs["period_start"]),
                        str(obs["period_end"]),
                        str(obs["observed_at"]),
                        float(obs["value"]),
                        mode,
                        backfilled,
                        obs.get("source_url"),
                    ),
                )
                if getattr(cur, "rowcount", 0) > 0:
                    inserted += 1
                else:
                    skipped += 1
        return {"inserted": inserted, "skipped": skipped}

    def get_observations(self, series_id: str) -> list[dict[str, Any]]:
        rows = self.database.fetchall(
            "SELECT * FROM series_observations WHERE series_id = ? ORDER BY period_start ASC, observed_at ASC",
            (series_id,),
        )
        return [dict(r) for r in rows]

    def create_plan(
        self,
        *,
        question: str,
        series_id: str,
        recipe: str,
        parameters: Optional[dict[str, Any]] = None,
        cutoff_date: Optional[str] = None,
        no_effect_criterion: str,
        created_by: str,
    ) -> dict[str, Any]:
        if not question.strip() or not no_effect_criterion.strip():
            raise ValueError(
                "question and no_effect_criterion are required for an analysis plan."
            )
        pid = str(uuid.uuid4())
        params = parameters or {}
        phash = compute_plan_hash(
            {
                "question": question.strip(),
                "series_id": series_id,
                "recipe": recipe,
                "parameters": params,
                "cutoff_date": cutoff_date,
                "no_effect_criterion": no_effect_criterion.strip(),
            }
        )
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO workbench_plans (
                    id, question, series_id, recipe, parameters_json,
                    cutoff_date, no_effect_criterion, plan_hash, created_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pid,
                    question.strip(),
                    series_id,
                    recipe,
                    json.dumps(params, sort_keys=True),
                    cutoff_date,
                    no_effect_criterion.strip(),
                    phash,
                    created_by.strip() or "unknown",
                ),
            )
        row = self.database.fetchone(
            "SELECT * FROM workbench_plans WHERE id = ?", (pid,)
        )
        return dict(row) if row is not None else {"id": pid, "plan_hash": phash}

    def get_plan(self, plan_id: str) -> Optional[dict[str, Any]]:
        row = self.database.fetchone(
            "SELECT * FROM workbench_plans WHERE id = ?", (plan_id,)
        )
        if row is None:
            return None
        d = dict(row)
        d["parameters"] = json.loads(d.get("parameters_json") or "{}")
        return d

    def list_plans(
        self, *, series_id: Optional[str] = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        if series_id:
            rows = self.database.fetchall(
                "SELECT * FROM workbench_plans WHERE series_id = ? ORDER BY created_at DESC LIMIT ?",
                (series_id, int(limit)),
            )
        else:
            rows = self.database.fetchall(
                "SELECT * FROM workbench_plans ORDER BY created_at DESC LIMIT ?",
                (int(limit),),
            )
        out = []
        for r in rows:
            d = dict(r)
            d["parameters"] = json.loads(d.get("parameters_json") or "{}")
            out.append(d)
        return out

    def record_run(
        self,
        *,
        series_id: str,
        recipe: str,
        result: dict[str, Any],
        created_by: str,
        plan_id: Optional[str] = None,
        plan_hash: Optional[str] = None,
        snapshot_id: Optional[str] = None,
        data_version: str = "live",
    ) -> dict[str, Any]:
        rid = str(uuid.uuid4())
        planned_status = (
            "planned" if (plan_id and plan_hash) else "exploratory, unplanned"
        )
        mode = str(result.get("mode") or "retrospective")
        adequacy_status = str(result.get("adequacy_status") or "insufficient")
        n_val = int(result.get("n") or 0)
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO workbench_runs (
                    id, series_id, recipe, plan_id, plan_hash, planned_status,
                    snapshot_id, data_version, mode, adequacy_status, n,
                    result_json, created_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid,
                    series_id,
                    recipe,
                    plan_id,
                    plan_hash,
                    planned_status,
                    snapshot_id,
                    data_version,
                    mode,
                    adequacy_status,
                    n_val,
                    json.dumps(result, default=str),
                    created_by.strip() or "unknown",
                ),
            )
        row = self.database.fetchone(
            "SELECT * FROM workbench_runs WHERE id = ?", (rid,)
        )
        return dict(row) if row is not None else {"id": rid}

    def list_runs(
        self, *, series_id: Optional[str] = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        if series_id:
            rows = self.database.fetchall(
                "SELECT * FROM workbench_runs WHERE series_id = ? ORDER BY created_at DESC LIMIT ?",
                (series_id, int(limit)),
            )
        else:
            rows = self.database.fetchall(
                "SELECT * FROM workbench_runs ORDER BY created_at DESC LIMIT ?",
                (int(limit),),
            )
        out = []
        for r in rows:
            d = dict(r)
            d["result"] = json.loads(d.get("result_json") or "{}")
            out.append(d)
        return out

    def record_forecast_baselines(
        self,
        *,
        series_id: str,
        baselines: Sequence[dict[str, Any]],
        workbench_run_id: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        saved: list[dict[str, Any]] = []
        with self.database.transaction():
            for b in baselines:
                bid = str(uuid.uuid4())
                self.database.execute(
                    """
                    INSERT INTO forecast_baseline_runs (
                        id, series_id, method, horizon, rmse, mae,
                        latest_forecast, n_origins, workbench_run_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        bid,
                        series_id,
                        str(b["method"]),
                        int(b.get("horizon", 1)),
                        b.get("rmse"),
                        b.get("mae"),
                        b.get("latest_forecast"),
                        int(b.get("n_origins", 0)),
                        workbench_run_id,
                    ),
                )
                saved.append({"id": bid, **b})
        return saved

    def list_forecast_baselines(
        self, *, series_id: Optional[str] = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        if series_id:
            rows = self.database.fetchall(
                "SELECT * FROM forecast_baseline_runs WHERE series_id = ? ORDER BY created_at DESC LIMIT ?",
                (series_id, int(limit)),
            )
        else:
            rows = self.database.fetchall(
                "SELECT * FROM forecast_baseline_runs ORDER BY created_at DESC LIMIT ?",
                (int(limit),),
            )
        return [dict(r) for r in rows]
