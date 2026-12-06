"""Repository for wild-card perturbation runs and archetype robustness profiles."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from database.database import Database


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


class WildcardRepository:
    """SQLite repository for wildcard_runs."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def record_wildcard_run(self, payload: dict[str, Any]) -> dict[str, Any]:
        wid = str(uuid.uuid4())
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO wildcard_runs (
                    id, run_id, created_at, wildcard_id, scenario_id, parameter_set_id,
                    archetype_id, original_parameters_json, perturbed_parameters_json,
                    matrix_version, validator_valid, validator_errors_json,
                    coherence_status, broken_pairs_json, conditional_pairs_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    wid,
                    str(payload["run_id"]),
                    str(payload.get("created_at") or _utc_now_iso()),
                    str(payload["wildcard_id"]),
                    payload.get("scenario_id"),
                    payload.get("parameter_set_id"),
                    str(payload["archetype_id"]),
                    json.dumps(payload["original_parameters"], sort_keys=True),
                    json.dumps(payload["perturbed_parameters"], sort_keys=True),
                    str(payload["matrix_version"]),
                    1 if payload.get("validator_valid", True) else 0,
                    json.dumps(payload.get("validator_errors") or []),
                    str(payload["coherence_status"]),
                    json.dumps(payload.get("broken_pairs") or []),
                    json.dumps(payload.get("conditional_pairs") or []),
                ),
            )
        row = self.database.fetchone("SELECT * FROM wildcard_runs WHERE id = ?", (wid,))
        return self._deserialize(dict(row)) if row else {"id": wid}

    @staticmethod
    def _deserialize(row: dict[str, Any]) -> dict[str, Any]:
        d = dict(row)
        d["original_parameters"] = json.loads(d.get("original_parameters_json") or "{}")
        d["perturbed_parameters"] = json.loads(
            d.get("perturbed_parameters_json") or "{}"
        )
        d["validator_errors"] = json.loads(d.get("validator_errors_json") or "[]")
        d["broken_pairs"] = json.loads(d.get("broken_pairs_json") or "[]")
        d["conditional_pairs"] = json.loads(d.get("conditional_pairs_json") or "[]")
        d["validator_valid"] = bool(d.get("validator_valid"))
        return d

    def list_wildcard_runs(
        self, *, run_id: Optional[str] = None, limit: int = 500
    ) -> list[dict[str, Any]]:
        try:
            if run_id:
                rows = self.database.fetchall(
                    "SELECT * FROM wildcard_runs WHERE run_id = ? ORDER BY archetype_id ASC, wildcard_id ASC LIMIT ?",
                    (run_id, int(limit)),
                )
            else:
                rows = self.database.fetchall(
                    "SELECT * FROM wildcard_runs ORDER BY created_at DESC, rowid DESC LIMIT ?",
                    (int(limit),),
                )
            return [self._deserialize(dict(r)) for r in rows]
        except Exception:
            return []
