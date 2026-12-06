"""Repository for gathering complete release provenance payloads for open export."""

from __future__ import annotations

import json
from typing import Any

from database.database import Database


class ProvenanceExportRepository:
    """Read-only SQL repository assembling release artifacts, signals, indicators, and hypotheses."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def load_release_bundle_inputs(self, release_id: str) -> dict[str, Any]:
        """Gather release, snapshot, scenarios, parameter sets, validation results, signals, indicators, and hypotheses."""
        rel_row = self.database.fetchone(
            "SELECT * FROM scenario_releases WHERE release_id = ?", (release_id,)
        )
        if rel_row is None:
            raise ValueError(f"Unknown release_id: {release_id!r}")
        release = dict(rel_row)
        release["config"] = json.loads(release.get("config_json") or "{}")
        release["experiment_ids"] = json.loads(
            release.get("experiment_ids_json") or "[]"
        )
        release["parameter_sets_meta"] = json.loads(
            release.get("parameter_sets_json") or "[]"
        )

        snapshot_id = str(release.get("snapshot_id") or "")
        snap_row = self.database.fetchone(
            "SELECT * FROM corpus_snapshots WHERE id = ?", (snapshot_id,)
        )
        snapshot = dict(snap_row) if snap_row is not None else None

        exp_ids = [str(e) for e in release["experiment_ids"]]
        # Also include any experiments explicitly tagged with release_id
        tagged_exps = self.database.fetchall(
            "SELECT id FROM experiments WHERE release_id = ?", (release_id,)
        )
        for r in tagged_exps:
            if str(r["id"]) not in exp_ids:
                exp_ids.append(str(r["id"]))

        scenarios: list[dict[str, Any]] = []
        parameter_sets: list[dict[str, Any]] = []
        validation_results: list[dict[str, Any]] = []
        parameter_set_signals: list[dict[str, Any]] = []
        scenario_signals: list[dict[str, Any]] = []

        if exp_ids:
            ph = ",".join("?" for _ in exp_ids)
            scenarios = [
                dict(r)
                for r in self.database.fetchall(
                    f"SELECT * FROM scenarios WHERE experiment_id IN ({ph}) AND COALESCE(excluded, 0) = 0 ORDER BY created_at ASC",
                    tuple(exp_ids),
                )
            ]
            parameter_sets = [
                dict(r)
                for r in self.database.fetchall(
                    f"SELECT * FROM parameter_sets WHERE experiment_id IN ({ph}) AND COALESCE(excluded, 0) = 0 ORDER BY created_at ASC",
                    tuple(exp_ids),
                )
            ]

        scen_ids = [str(s["id"]) for s in scenarios]
        if scen_ids:
            ph = ",".join("?" for _ in scen_ids)
            validation_results = [
                dict(r)
                for r in self.database.fetchall(
                    f"SELECT * FROM validation_results WHERE scenario_id IN ({ph}) ORDER BY created_at ASC",
                    tuple(scen_ids),
                )
            ]
            scenario_signals = [
                dict(r)
                for r in self.database.fetchall(
                    f"SELECT * FROM scenario_signals WHERE scenario_id IN ({ph})",
                    tuple(scen_ids),
                )
            ]

        ps_ids = [str(p["id"]) for p in parameter_sets]
        if ps_ids:
            ph = ",".join("?" for _ in ps_ids)
            parameter_set_signals = [
                dict(r)
                for r in self.database.fetchall(
                    f"SELECT * FROM parameter_set_signals WHERE parameter_set_id IN ({ph})",
                    tuple(ps_ids),
                )
            ]

        sig_ids = sorted(
            {str(r["signal_id"]) for r in scenario_signals}
            | {str(r["signal_id"]) for r in parameter_set_signals}
        )
        signals: list[dict[str, Any]] = []
        if sig_ids:
            ph = ",".join("?" for _ in sig_ids)
            signals = [
                dict(r)
                for r in self.database.fetchall(
                    f"SELECT * FROM signals WHERE id IN ({ph}) ORDER BY created_at ASC",
                    tuple(sig_ids),
                )
            ]

        source_registry = {
            str(r["source_id"]).strip().lower(): dict(r)
            for r in self.database.fetchall("SELECT * FROM source_registry")
        }

        indicators = [
            dict(r)
            for r in self.database.fetchall("SELECT * FROM indicators ORDER BY id")
        ]
        indicator_observations = [
            dict(r)
            for r in self.database.fetchall(
                "SELECT * FROM indicator_observations ORDER BY indicator_id, observed_at ASC"
            )
        ]
        indicator_adequacy = [
            dict(r)
            for r in self.database.fetchall(
                "SELECT * FROM indicator_adequacy ORDER BY indicator_id, evaluated_at ASC"
            )
        ]

        # All versions of causal hypotheses + links
        hypotheses = [
            dict(r)
            for r in self.database.fetchall(
                "SELECT * FROM causal_hypotheses ORDER BY hypothesis_key, version ASC"
            )
        ]
        hypothesis_links = [
            dict(r)
            for r in self.database.fetchall(
                "SELECT * FROM hypothesis_links ORDER BY hypothesis_id, created_at ASC"
            )
        ]

        return {
            "release": release,
            "snapshot": snapshot,
            "scenarios": scenarios,
            "parameter_sets": parameter_sets,
            "validation_results": validation_results,
            "signals": signals,
            "parameter_set_signals": parameter_set_signals,
            "scenario_signals": scenario_signals,
            "source_registry": source_registry,
            "indicators": indicators,
            "indicator_observations": indicator_observations,
            "indicator_adequacy": indicator_adequacy,
            "hypotheses": hypotheses,
            "hypothesis_links": hypothesis_links,
        }
