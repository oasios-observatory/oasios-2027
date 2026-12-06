"""Deterministic replay verification for fixed-seed, pinned-model, --cold runs."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.database import Database
from database.repositories.experiment_repository import ExperimentRepository
from database.repositories.parameter_repository import ParameterRepository
from database.repositories.scenario_repository import ScenarioRepository
from parameter_engine.speculative_generator import SpeculativeParameterGenerator
from scenario_engine.scenario_generator import ScenarioGenerator


def compute_scenario_replay_hash(record: dict[str, Any]) -> str:
    """Compute canonical SHA-256 hash of a scenario's deterministic outputs."""
    prov = (record.get("assembled_data") or {}).get("provenance") or {}
    payload = {
        "structured_data": record.get("structured_data"),
        "title": record.get("title"),
        "summary": record.get("summary"),
        "narrative": record.get("narrative"),
        "model_version": record.get("model_version"),
        "prompt_hash": prov.get("prompt_hash"),
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def diff_replay_records(expected: dict[str, Any], actual: dict[str, Any]) -> list[str]:
    """Return list of field names that drifted between two replay runs."""
    drifted: list[str] = []
    for key in ("structured_data", "title", "summary", "narrative", "model_version"):
        if expected.get(key) != actual.get(key):
            drifted.append(key)
    p_exp = ((expected.get("assembled_data") or {}).get("provenance") or {}).get(
        "prompt_hash"
    )
    p_act = ((actual.get("assembled_data") or {}).get("provenance") or {}).get(
        "prompt_hash"
    )
    if p_exp != p_act:
        drifted.append("provenance.prompt_hash")
    return drifted


def test_deterministic_replay_fixed_seed_and_cold(tmp_path):
    class DeterministicColdOllama:
        model = "Gemma3:4b"
        temperature = 0.0
        keep_alive = 0

        def get_model_digest(self, model=None):
            return "sha256:pinned-replay-digest"

        def generate_json(self, **kwargs):
            seed = kwargs.get("seed")
            return {
                "title": f"Deterministic Replay Seed {seed}",
                "executive_summary": f"Reproducible summary for seed {seed} under pinned cold-start execution.",
                "narrative_arcs": {
                    "catalyst": "Research labs coordinate benchmark evaluations across frontier compute clusters.",
                    "acceleration": "Automated engineering pipelines accelerate efficiency under deterministic controls.",
                    "inflection_point": "International oversight treaties verify compute thresholds globally.",
                    "stabilization": "Aligned superintelligence integrates into institutional governance reliably.",
                },
                "implications": {
                    "geopolitical": "Multipolar verification treaties prevent destabilizing arms races.",
                    "economic": "Public compute dividends distribute productivity gains broadly.",
                    "societal": "Human agency remains central across public decision workflows.",
                    "alignment": "Verified corrigibility bounds deception risk.",
                },
                "wildcards": [
                    "Interpretability breakthrough reduces oversight latency.",
                    "Supply bottleneck moderates frontier hardware scaling.",
                ],
            }

    hashes = []
    records = []
    for idx in range(2):
        db = Database(database_path=str(tmp_path / f"replay_{idx}.db"))
        db.initialize()
        try:
            exps = ExperimentRepository(db)
            params_repo = ParameterRepository(db)
            scen_repo = ScenarioRepository(db)
            exp = exps.create(
                name="replay", generation_method="speculative", random_seed=200
            )
            pset = SpeculativeParameterGenerator(
                parameter_repository=params_repo
            ).generate_and_persist(
                experiment_id=exp["id"],
                random_seed=200,
            )
            sg = ScenarioGenerator(
                database=db,
                ollama_client=DeterministicColdOllama(),
                scenario_repository=scen_repo,
            )
            rec = sg.generate_scenario_from_parameters(
                parameters=pset["parameters"],
                experiment_id=exp["id"],
                parameter_set_id=pset["id"],
                random_seed=200,
            )
            records.append(rec)
            hashes.append(compute_scenario_replay_hash(rec))
        finally:
            db.close()

    assert (
        hashes[0] == hashes[1]
    ), f"Replay drifted: {diff_replay_records(records[0], records[1])}"
