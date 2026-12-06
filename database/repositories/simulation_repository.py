"""Repository for OASIOS Quantitative Simulation Runs & Hypothesis Parameter Links."""

from __future__ import annotations

import json
import uuid
from typing import Any, Optional, Sequence

from database.database import Database


class SimulationRepository:
    """SQLite repository for simulation_runs and simulation_parameter hypothesis links."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def save_simulation_run(
        self,
        *,
        model_name: str,
        model_version: str,
        config_hash: str,
        random_seed: int,
        parameters: dict[str, Any],
        trajectory: dict[str, Any],
        scenario_id: Optional[str] = None,
        calibrated: bool = False,
        indicator_comparison: Optional[dict[str, Any]] = None,
        unlinked_parameters: Optional[Sequence[str]] = None,
        missing_source_notes: Optional[Sequence[str]] = None,
        run_id: Optional[str] = None,
    ) -> dict[str, Any]:
        rid = str(run_id or uuid.uuid4()).strip()
        cal_int = 1 if calibrated else 0
        cal_label = "calibrated" if calibrated else "uncalibrated"
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO simulation_runs (
                    id, scenario_id, model_name, model_version, config_hash,
                    random_seed, calibrated, calibration_label, parameters_json,
                    trajectory_json, indicator_comparison_json,
                    unlinked_parameters_json, missing_source_notes_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid,
                    scenario_id,
                    str(model_name),
                    str(model_version),
                    str(config_hash),
                    int(random_seed),
                    cal_int,
                    cal_label,
                    json.dumps(parameters, sort_keys=True, ensure_ascii=False),
                    json.dumps(trajectory, sort_keys=True, ensure_ascii=False),
                    json.dumps(
                        indicator_comparison or {}, sort_keys=True, ensure_ascii=False
                    ),
                    json.dumps(list(unlinked_parameters or []), ensure_ascii=False),
                    json.dumps(list(missing_source_notes or []), ensure_ascii=False),
                ),
            )
        row = self.get_simulation_run(rid)
        assert row is not None
        return row

    def get_simulation_run(self, run_id: str) -> Optional[dict[str, Any]]:
        row = self.database.fetchone(
            "SELECT * FROM simulation_runs WHERE id = ?", (run_id,)
        )
        if row is None:
            return None
        d = dict(row)
        d["calibrated"] = bool(d.get("calibrated"))
        d["parameters"] = json.loads(d.get("parameters_json") or "{}")
        d["trajectory"] = json.loads(d.get("trajectory_json") or "{}")
        d["indicator_comparison"] = json.loads(
            d.get("indicator_comparison_json") or "{}"
        )
        d["unlinked_parameters"] = json.loads(d.get("unlinked_parameters_json") or "[]")
        d["missing_source_notes"] = json.loads(
            d.get("missing_source_notes_json") or "[]"
        )
        return d

    def list_simulation_runs(
        self,
        *,
        scenario_id: Optional[str] = None,
        model_name: Optional[str] = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if scenario_id:
            clauses.append("scenario_id = ?")
            params.append(scenario_id)
        if model_name:
            clauses.append("model_name = ?")
            params.append(model_name)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(int(limit))
        rows = self.database.fetchall(
            f"SELECT * FROM simulation_runs {where_sql} ORDER BY created_at DESC LIMIT ?",
            tuple(params),
        )
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["calibrated"] = bool(d.get("calibrated"))
            d["parameters"] = json.loads(d.get("parameters_json") or "{}")
            d["unlinked_parameters"] = json.loads(
                d.get("unlinked_parameters_json") or "[]"
            )
            d["missing_source_notes"] = json.loads(
                d.get("missing_source_notes_json") or "[]"
            )
            out.append(d)
        return out

    def get_simulation_parameter_links(self) -> list[dict[str, Any]]:
        """Return causal hypothesis links with linked_type='simulation_parameter'."""
        rows = self.database.fetchall(
            """
            SELECT hl.id AS link_id, hl.hypothesis_id, hl.linked_ref AS parameter_name,
                   hl.note, ch.hypothesis_key, ch.title, ch.status, ch.direction
            FROM hypothesis_links hl
            JOIN causal_hypotheses ch ON ch.id = hl.hypothesis_id
            WHERE hl.linked_type = 'simulation_parameter'
            ORDER BY hl.linked_ref, ch.version DESC
            """
        )
        return [dict(r) for r in rows]
