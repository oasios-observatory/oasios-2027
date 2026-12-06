"""Unit and integration tests for tools/cli_orchestrator.py."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from core.config_manager import ConfigManager
from database.database import Database
from database.repositories.evolution_repository import EvolutionRepository
from database.repositories.experiment_repository import ExperimentRepository
from database.repositories.parameter_repository import ParameterRepository
from database.repositories.scenario_repository import ScenarioRepository
from database.repositories.signal_repository import SignalRepository
from parameter_engine.speculative_generator import SpeculativeParameterGenerator
from tools import cli_orchestrator


@pytest.fixture
def temp_orch_db(tmp_path: Path):
    saved_env = dict(os.environ)
    db_path = tmp_path / "orch_test.db"
    db = Database(str(db_path))
    db.initialize()

    exp_repo = ExperimentRepository(db)
    param_repo = ParameterRepository(db)
    scen_repo = ScenarioRepository(db)
    sig_repo = SignalRepository(db)
    evo_repo = EvolutionRepository(db)

    exp = exp_repo.create(
        name="orch-test-exp",
        generation_method="speculative",
        random_seed=200,
    )
    gen = SpeculativeParameterGenerator(config=ConfigManager(load_environment=False))
    params = gen.generate_parameters(random_seed=200)
    pset = param_repo.create(
        experiment_id=exp["id"],
        generation_method="speculative",
        parameters=params,
        random_seed=200,
    )
    scen_repo.create(
        experiment_id=exp["id"],
        parameter_set_id=pset["id"],
        title="Test Orchestrator Scenario",
        summary="Summary text for orchestrator testing.",
        narrative="Catalyst and stabilization narrative.",
        assembled_data={
            "scenario": {
                "title": "Test Orchestrator Scenario",
                "executive_summary": "Summary text for orchestrator testing.",
            }
        },
        generation_method="speculative",
        random_seed=200,
    )
    yield db_path, {
        "db": db,
        "experiments": exp_repo,
        "parameters": param_repo,
        "scenarios": scen_repo,
        "signals": sig_repo,
        "evolution": evo_repo,
    }
    db.close()
    os.environ.clear()
    os.environ.update(saved_env)


def test_persisting_parameter_generator_persists_with_experiment_id(temp_orch_db):
    _, repos = temp_orch_db
    exp = repos["experiments"].create(
        name="persisting-adapter-test",
        generation_method="speculative",
        random_seed=42,
    )
    delegate = SpeculativeParameterGenerator(
        config=ConfigManager(load_environment=False),
        parameter_repository=repos["parameters"],
    )
    adapter = cli_orchestrator._PersistingParameterGenerator(
        delegate=delegate,
        parameter_repository=repos["parameters"],
        generation_method="speculative",
    )

    rec = adapter.generate_parameters(
        random_seed=42,
        experiment_id=exp["id"],
        scenario_index=0,
    )
    assert isinstance(rec, dict)
    assert "id" in rec
    assert rec["experiment_id"] == exp["id"]

    # Without experiment_id, falls back to returning {"parameters": raw}
    raw_only = adapter.generate_parameters(random_seed=43)
    assert "id" not in raw_only
    assert "ai_capability_progression" in raw_only["parameters"]


def test_cmd_read_scenarios_outputs_json_counts(temp_orch_db, monkeypatch):
    db_path, _ = temp_orch_db
    printed: list[str] = []
    monkeypatch.setattr(
        "builtins.print", lambda *a, **k: printed.append(" ".join(str(x) for x in a))
    )

    args = argparse.Namespace(db_path=str(db_path), use_temp=False, limit=5)
    cli_orchestrator.cmd_read_scenarios(args)

    payload = json.loads(printed[-1])
    assert payload["step"] == "read-scenarios"
    assert payload["experiment_count"] == 1
    assert payload["scenario_count"] == 1
    assert payload["sample"][0]["title"] == "Test Orchestrator Scenario"


def test_cmd_analyze_scenarios_and_compare_cohorts(temp_orch_db, monkeypatch):
    db_path, _ = temp_orch_db
    printed: list[str] = []
    monkeypatch.setattr(
        "builtins.print", lambda *a, **k: printed.append(" ".join(str(x) for x in a))
    )

    args_analyze = argparse.Namespace(
        db_path=str(db_path),
        use_temp=False,
        seed=None,
        cold_only=None,
        baseline_method="speculative",
    )
    cli_orchestrator.cmd_analyze_scenarios(args_analyze)
    json_blocks = [p for p in printed if p.lstrip().startswith("{")]
    assert json_blocks
    analyze_payload = json.loads(json_blocks[0])
    assert analyze_payload["step"] == "analyze-scenarios"
    assert analyze_payload["diversity_records"] == 1
    assert analyze_payload["novelty_scored"] == 1

    printed.clear()
    args_compare = argparse.Namespace(
        db_path=str(db_path),
        use_temp=False,
        cohort_by="generation_method",
        baseline_cohort="speculative",
        seed=None,
        cold_only=None,
    )
    cli_orchestrator.cmd_compare_cohorts(args_compare)
    json_blocks = [p for p in printed if p.lstrip().startswith("{")]
    assert json_blocks
    compare_payload = json.loads(json_blocks[-1])
    assert compare_payload["step"] == "compare-cohorts"
    assert "speculative" in compare_payload["result"]["cohorts"]


def test_cmd_generate_runs_through_execution_manager(tmp_path: Path, monkeypatch):
    saved_env = dict(os.environ)
    db_path = tmp_path / "gen_test.db"
    printed: list[str] = []
    monkeypatch.setattr(
        "builtins.print", lambda *a, **k: printed.append(" ".join(str(x) for x in a))
    )

    monkeypatch.setattr(
        cli_orchestrator, "ConfigManager", lambda: ConfigManager(load_environment=False)
    )
    fake_res = SimpleNamespace(validated=1, rejected=0, errors=0, results=[])
    with patch.object(
        cli_orchestrator.ExecutionManager, "run_experiment", return_value=fake_res
    ) as mock_run:
        args = argparse.Namespace(
            db_path=str(db_path),
            use_temp=False,
            methods="speculative",
            seeds="200",
            count=1,
            scenario_count=1,
            cold=False,
            require_ollama=False,
        )
        cli_orchestrator.cmd_generate(args)

    mock_run.assert_called_once()
    payload = json.loads(printed[-1])
    assert payload["step"] == "generate"
    assert payload["runs"][0]["method"] == "speculative"
    assert payload["runs"][0]["seed"] == 200
    assert payload["runs"][0]["validated"] == 1
    os.environ.clear()
    os.environ.update(saved_env)
