from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from core.execution_manager import ExecutionManager
from core.experiment_manager import ExperimentManager
from database.database import Database
from database.repositories.evolution_repository import EvolutionRepository
from database.repositories.experiment_repository import ExperimentRepository
from database.repositories.parameter_repository import ParameterRepository
from database.repositories.scenario_repository import ScenarioRepository
from database.repositories.signal_repository import SignalRepository
from parameter_engine.evidence_generator import EvidenceParameterGenerator
from parameter_engine.parameter_mapper import ParameterMapper
from parameter_engine.parameter_validator import ParameterValidator
from parameter_engine.speculative_generator import SpeculativeParameterGenerator
from scenario_engine.scenario_generator import ScenarioGenerator


def _valid_scenario_payload(parameters: dict[str, Any], seed: int) -> dict[str, Any]:
    validator = ParameterValidator()
    mapper = ParameterMapper(validator=validator)
    spec = mapper.map_to_scenario_specification(
        parameters=parameters,
        parameter_set_id=f"pset_{seed}",
        generation_method="evidence_based",
        random_seed=seed,
    )
    spec_dict = spec if isinstance(spec, dict) else {}

    horizon_raw = spec_dict.get("target_horizon_years", 15)
    horizon = (
        max(1, min(50, int(horizon_raw)))
        if isinstance(horizon_raw, (int, float))
        else 15
    )

    raw_emergence = spec_dict.get("emergence_profile")
    if isinstance(raw_emergence, dict):
        emergence_profile = {
            "mode": str(raw_emergence.get("mode") or "gradual_ascendancy"),
            "takeoff_speed": str(raw_emergence.get("takeoff_speed") or "moderate"),
            "capability_pace": str(raw_emergence.get("capability_pace") or "steady"),
            "strategic_decisiveness": float(
                max(0.0, min(1.0, raw_emergence.get("strategic_decisiveness", 0.5)))
            ),
        }
    else:
        emergence_profile = {
            "mode": str(raw_emergence) if raw_emergence else "gradual_ascendancy",
            "takeoff_speed": "moderate",
            "capability_pace": "steady",
            "strategic_decisiveness": 0.5,
        }

    raw_tags = spec_dict.get("regime_tags")
    if (
        isinstance(raw_tags, list)
        and all(isinstance(t, str) and t for t in raw_tags)
        and raw_tags
    ):
        regime_tags = raw_tags
    else:
        regime_tags = ["evidence_based"]

    return {
        "title": f"Scenario Seed {seed}",
        "executive_summary": (
            "Structured evaluation of trajectory dynamics under specified boundary conditions "
            "with explicit operational constraints and institutional trade-offs."
        ),
        "target_horizon_years": horizon,
        "emergence_profile": emergence_profile,
        "narrative_arcs": {
            "catalyst": "Empirical scaling milestones and research automation trigger initial capability shifts.",
            "acceleration": "Iterative model training and tool-use loops accelerate deployment across sectors.",
            "inflection_point": "Institutional bottlenecks and capability thresholds reshape strategic planning.",
            "stabilization": "Oversight regimes, safety evaluations, and operational standards reach equilibrium.",
        },
        "implications": {
            "economic": "Productivity gains shift labor allocation and capital investment across industries.",
            "geopolitical": "Cross-border compute governance and technical standards shape international alignment.",
            "societal": "Public institutions adapt risk communication, education, and resilience planning.",
            "alignment": "Continuous interpretability and evaluation protocols constrain unsafe behavior.",
        },
        "wildcards": [
            "Unexpected breakthrough in formal verification reduces evaluation cost.",
        ],
        "regime_tags": regime_tags,
    }


def _make_mock_ollama() -> MagicMock:
    mock_ollama = MagicMock()
    mock_ollama.host = "http://localhost:11434"
    mock_ollama.model = "Gemma3:4b"
    mock_ollama.model_name = "Gemma3:4b"
    mock_ollama.model_version = "latest"
    mock_ollama.prompt_version = "v1"
    mock_ollama.schema_version = "v1"

    def _fake_generate_json(prompt: str, **kwargs: Any) -> dict[str, Any]:
        seed = kwargs.get("seed", 100)
        validator = ParameterValidator()
        spec_gen = SpeculativeParameterGenerator(validator=validator)
        params = spec_gen.generate_parameters(random_seed=seed)
        return _valid_scenario_payload(params, seed)

    mock_ollama.generate_json.side_effect = _fake_generate_json
    mock_ollama.generate.side_effect = lambda prompt, **kwargs: str(
        _fake_generate_json(prompt, **kwargs)
    )
    return mock_ollama


def _extract_id(record: Any) -> str:
    if isinstance(record, dict):
        for key in (
            "id",
            "experiment_id",
            "parameter_set_id",
            "scenario_id",
            "signal_id",
        ):
            if key in record and record[key] is not None:
                return str(record[key])
    return str(record)


@pytest.fixture()
def db_and_repos(tmp_path: Path):
    db_path = tmp_path / "provenance_test.db"
    db = Database(str(db_path))
    db.initialize()
    repos = {
        "experiments": ExperimentRepository(db),
        "parameters": ParameterRepository(db),
        "scenarios": ScenarioRepository(db),
        "signals": SignalRepository(db),
        "evolution": EvolutionRepository(db),
    }
    yield db, repos
    db.close()


def _seed_signals(signal_repo: SignalRepository, count: int = 3) -> list[str]:
    ids: list[str] = []
    for idx in range(count):
        sig = signal_repo.create(
            title=f"Empirical Signal {idx}",
            description=f"Summary of technical finding {idx} on model scaling and oversight.",
            source_name="arxiv",
            source_url=f"https://arxiv.org/abs/2601.0000{idx}",
            publication_date="2026-01-15",
            collection_date="2026-01-20",
            signal_type="preprint",
            classification="ai_capability" if idx % 2 == 0 else "compute_and_hardware",
            relevance_score=round(0.5 + idx * 0.1, 2),
            confidence_score=0.8,
            content=f"Full technical note {idx} on empirical capability trends.",
            metadata={"seed_index": idx, "content_hash": f"hash_prov_{idx:04d}"},
        )
        ids.append(_extract_id(sig))
    return ids


def test_scenario_repository_add_signal_idempotent_and_link_from_parameter_set(
    db_and_repos,
):
    db, repos = db_and_repos
    signal_ids = _seed_signals(repos["signals"], count=2)

    exp = repos["experiments"].create(
        name="prov_repo_test",
        generation_method="evidence_based",
        description="Provenance repository test",
        configuration={},
        random_seed=42,
    )
    exp_id = _extract_id(exp)

    params = {"ai_capability_progression": {"horizon_years": 15}}
    pset = repos["parameters"].create(
        experiment_id=exp_id,
        generation_method="evidence_based",
        parameters=params,
        generation_metadata={"source": "test"},
        random_seed=42,
    )
    pset_id = _extract_id(pset)

    scen = repos["scenarios"].create(
        experiment_id=exp_id,
        parameter_set_id=pset_id,
        generation_method="evidence_based",
        title="Test Scenario",
        summary="Test scenario summary",
        narrative="Narrative body",
        structured_data=params,
        assembled_data=params,
        model_name="test-model",
        model_version="1.0",
        prompt_version="v1",
        schema_version="v1",
        random_seed=42,
        parent_scenario_ids=None,
    )
    scen_id = _extract_id(scen)

    repos["parameters"].add_signal(
        parameter_set_id=pset_id,
        signal_id=signal_ids[0],
        influence_description="Primary evidence (weight=0.6000)",
        influence_weight=0.6,
    )
    repos["parameters"].add_signal(
        parameter_set_id=pset_id,
        signal_id=signal_ids[1],
        influence_description="Secondary evidence (weight=0.4000)",
        influence_weight=0.4,
    )

    linked_first = repos["scenarios"].link_signals_from_parameter_set(scen_id, pset_id)
    linked_second = repos["scenarios"].link_signals_from_parameter_set(scen_id, pset_id)

    assert linked_first == 2
    assert linked_second == 2

    repos["scenarios"].add_signal(
        scenario_id=scen_id,
        signal_id=signal_ids[0],
        relationship_description="Duplicate call",
    )

    rows = db.fetchall(
        "SELECT COUNT(*) AS cnt FROM scenario_signals WHERE scenario_id = ?",
        (scen_id,),
    )
    cnt = rows[0]["cnt"] if isinstance(rows[0], dict) else rows[0][0]
    assert cnt == 2


def test_execution_manager_propagates_scenario_signals_for_evidence_based_only(
    db_and_repos,
):
    db, repos = db_and_repos
    _seed_signals(repos["signals"], count=3)

    mock_ollama = _make_mock_ollama()

    exp_mgr = ExperimentManager(
        database=db,
        config=None,
        logger_manager=None,
        ollama_client=mock_ollama,
        experiment_repository=repos["experiments"],
        parameter_repository=repos["parameters"],
        scenario_repository=repos["scenarios"],
        signal_repository=repos["signals"],
        evolution_repository=repos["evolution"],
    )
    scenario_gen = ScenarioGenerator(
        database=db,
        config=None,
        logger_manager=None,
        ollama_client=mock_ollama,
        scenario_repository=repos["scenarios"],
        validation_manager=None,
    )

    validator = ParameterValidator()
    spec_gen = SpeculativeParameterGenerator(validator=validator)
    ev_gen = EvidenceParameterGenerator(
        signal_repository=repos["signals"],
        parameter_repository=repos["parameters"],
        validator=validator,
        config=None,
        logger_manager=None,
    )

    exec_mgr = ExecutionManager(
        experiment_manager=exp_mgr,
        parameter_generator=ev_gen,
        scenario_generator=scenario_gen,
        signal_repository=repos["signals"],
    )

    ev_exp = exp_mgr.create_experiment(
        name="e2e_evidence_prov",
        generation_method="evidence_based",
        description="Evidence provenance run",
        configuration={},
        random_seed=300,
    )
    ev_exp_id = _extract_id(ev_exp)
    ev_res = exec_mgr.run_experiment(ev_exp_id, scenario_count=2)
    assert ev_res.validated == 2

    spec_exec_mgr = ExecutionManager(
        experiment_manager=exp_mgr,
        parameter_generator=spec_gen,
        scenario_generator=scenario_gen,
        signal_repository=repos["signals"],
    )
    spec_exp = exp_mgr.create_experiment(
        name="e2e_speculative_prov",
        generation_method="speculative",
        description="Speculative baseline run",
        configuration={},
        random_seed=300,
    )
    spec_exp_id = _extract_id(spec_exp)
    spec_res = spec_exec_mgr.run_experiment(spec_exp_id, scenario_count=1)
    assert spec_res.validated == 1

    ev_rows = db.fetchall(
        """
        SELECT ps.id AS pset_id, s.id AS scen_id,
               (SELECT COUNT(*) FROM parameter_set_signals pss WHERE pss.parameter_set_id = ps.id) AS pss_cnt,
               (SELECT COUNT(*) FROM scenario_signals ss WHERE ss.scenario_id = s.id) AS ss_cnt
        FROM parameter_sets ps
        JOIN scenarios s ON s.parameter_set_id = ps.id
        WHERE ps.experiment_id = ?
        """,
        (ev_exp_id,),
    )
    assert len(ev_rows) == 2
    for row in ev_rows:
        pss_cnt = row["pss_cnt"] if isinstance(row, dict) else row[2]
        ss_cnt = row["ss_cnt"] if isinstance(row, dict) else row[3]
        assert pss_cnt > 0
        assert ss_cnt == pss_cnt

    spec_rows = db.fetchall(
        """
        SELECT (SELECT COUNT(*) FROM scenario_signals ss WHERE ss.scenario_id = s.id) AS ss_cnt
        FROM scenarios s
        WHERE s.experiment_id = ?
        """,
        (spec_exp_id,),
    )
    assert len(spec_rows) == 1
    spec_cnt = (
        spec_rows[0]["ss_cnt"] if isinstance(spec_rows[0], dict) else spec_rows[0][0]
    )
    assert spec_cnt == 0


def test_link_and_propagate_scenario_signals_with_excluded_records(db_and_repos):
    db, repos = db_and_repos
    sig_ids = _seed_signals(repos["signals"], count=2)

    exp_mgr = ExperimentManager(
        database=db,
        config=None,
        logger_manager=None,
        ollama_client=_make_mock_ollama(),
        experiment_repository=repos["experiments"],
        parameter_repository=repos["parameters"],
        scenario_repository=repos["scenarios"],
        signal_repository=repos["signals"],
        evolution_repository=repos["evolution"],
    )
    ExecutionManager(
        experiment_manager=exp_mgr,
        signal_repository=repos["signals"],
    )

    exp = exp_mgr.create_experiment(
        name="excluded_prov_test",
        generation_method="evidence_based",
        random_seed=404,
    )
    exp_id = _extract_id(exp)

    params = SpeculativeParameterGenerator(
        validator=ParameterValidator()
    ).generate_parameters(random_seed=404)
    pset = repos["parameters"].create(
        experiment_id=exp_id,
        generation_method="evidence_based",
        parameters=params,
        random_seed=404,
    )
    pset_id = _extract_id(pset)
    for sid in sig_ids:
        repos["parameters"].add_signal(
            parameter_set_id=pset_id,
            signal_id=sid,
            influence_description="Test influence",
            influence_weight=0.75,
        )

    scen = repos["scenarios"].create(
        experiment_id=exp_id,
        parameter_set_id=pset_id,
        generation_method="evidence_based",
        title="Excluded Scenario Provenance",
        summary="Summary",
        narrative="Narrative",
        structured_data=params,
        model_name="Gemma3:4b",
        model_version="sha256:test",
        prompt_version="v1.1",
        random_seed=404,
    )
    scen_id = _extract_id(scen)

    # Mark parameter set and scenario excluded
    with db.transaction():
        db.execute(
            "UPDATE parameter_sets SET excluded = 1, excluded_reason = 'smoke_test' WHERE id = ?",
            (pset_id,),
        )
        db.execute(
            "UPDATE scenarios SET excluded = 1, excluded_reason = 'smoke_test' WHERE id = ?",
            (scen_id,),
        )

    # Excluded records are filtered out by default repository queries
    assert repos["parameters"].get_all(include_excluded=False) == []
    assert repos["scenarios"].get_all(include_excluded=False) == []

    # Direct link_signals_from_parameter_set & ProvenanceManager propagation are idempotent
    from scenario_engine.provenance_manager import ProvenanceManager

    linked = repos["scenarios"].link_signals_from_parameter_set(scen_id, pset_id)
    assert linked == 2
    prov_mgr = ProvenanceManager(
        parameter_repository=repos["parameters"],
        scenario_repository=repos["scenarios"],
    )
    prop_res = prov_mgr.propagate_from_parameter_set(pset_id, scenario_id=scen_id)
    assert prop_res["propagated_signal_count"] == 2
    assert len(repos["scenarios"].get_signals(scen_id)) == 2
    # Excluded scenario remains hidden from active queries even after provenance propagation
    assert repos["scenarios"].get_all(include_excluded=False) == []
