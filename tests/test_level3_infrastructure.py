"""Tests for Level 3 Infrastructure improvements (Items 11, 12, 14, 15)."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.statistical_runner import (
    bootstrap_ci,
    cohens_d,
    estimate_required_seeds,
    permutation_test,
    run_statistical_comparison,
)
from core.config_manager import ConfigManager
from core.execution_manager import ExecutionManager
from core.experiment_manager import ExperimentManager
from core.llm_provider import (
    OllamaProvider,
    OpenAICompatibleProvider,
    create_llm_provider,
)
from database.database import Database
from database.repositories.experiment_repository import ExperimentRepository
from database.repositories.parameter_repository import ParameterRepository
from database.repositories.scenario_repository import ScenarioRepository
from database.repositories.signal_repository import SignalRepository
from parameter_engine.speculative_generator import SpeculativeParameterGenerator


def test_database_migrations_upgrade_in_place_without_data_loss(tmp_path):
    db_file = tmp_path / "legacy.db"
    # Create legacy database using base schema.sql without schema_migrations or run_checkpoints
    conn = sqlite3.connect(str(db_file))
    schema_sql = (ROOT / "database" / "schema.sql").read_text(encoding="utf-8")
    conn.executescript(schema_sql)
    conn.execute(
        "INSERT INTO experiments (id, name, generation_method, status, random_seed) VALUES (?, ?, ?, ?, ?)",
        ("exp-legacy-1", "Legacy Exp", "speculative", "completed", 200),
    )
    conn.commit()
    conn.close()

    db = Database(database_path=str(db_file))
    try:
        applied = db.migrate()
        assert 1 in applied and 2 in applied
        assert db.get_schema_version() >= 2
        row = db.fetchone(
            "SELECT name FROM experiments WHERE id = ?", ("exp-legacy-1",)
        )
        assert row is not None and row["name"] == "Legacy Exp"
        # Idempotent re-run applies nothing
        assert db.migrate() == []
    finally:
        db.close()


def test_transactional_rollback_and_checkpoint_resume(tmp_path):
    db = Database(database_path=str(tmp_path / "tx_resume.db"))
    db.initialize()
    try:
        exp_mgr = ExperimentManager(database=db)
        exp = exp_mgr.create_experiment(
            name="Resumable Run",
            generation_method="speculative",
            random_seed=200,
        )
        exp_id = str(exp["id"])

        call_counter = {"count": 0}

        class FlakyScenarioGenerator:
            def generate_scenario_from_parameters(
                self,
                parameters,
                experiment_id,
                parameter_set_id,
                random_seed=None,
                **kwargs,
            ):
                call_counter["count"] += 1
                if call_counter["count"] == 2:
                    raise RuntimeError("Simulated mid-run crash")
                return ScenarioRepository(db).create(
                    experiment_id=experiment_id,
                    parameter_set_id=parameter_set_id,
                    generation_method="speculative",
                    title=f"Scenario seed {random_seed}",
                    summary="Valid summary.",
                    narrative="Valid narrative.",
                    structured_data=parameters,
                    model_name="Gemma3:4b",
                    model_version="sha256:test",
                    prompt_version="v1.1",
                    random_seed=random_seed,
                )

        exec_mgr = ExecutionManager(
            experiment_manager=exp_mgr,
            scenario_generator=FlakyScenarioGenerator(),
        )

        # First run: index 0 succeeds, index 1 crashes (rolls back parameter_set) and aborts
        try:
            exec_mgr.run_experiment(
                exp_id,
                scenario_count=3,
                require_ollama=False,
                max_consecutive_errors=1,
            )
            assert False, "Expected abort on simulated crash"
        except Exception:
            pass
        # No orphaned parameter_sets: parameter_sets count equals scenarios count (1)
        assert ParameterRepository(db).count(experiment_id=exp_id) == 1
        assert ScenarioRepository(db).count(experiment_id=exp_id) == 1

        # Restart/resume: skips index 0, completes indices 1 and 2 -> total 3 scenarios, 0 duplicates
        res2 = exec_mgr.run_experiment(
            exp_id,
            scenario_count=3,
            require_ollama=False,
        )
        assert [r.index for r in res2.results] == [1, 2]
        assert ParameterRepository(db).count(experiment_id=exp_id) == 3
        assert ScenarioRepository(db).count(experiment_id=exp_id) == 3
    finally:
        db.close()


def test_statistical_experiment_runner_and_sample_size():
    lo, hi = bootstrap_ci([10.0, 12.0, 14.0, 16.0])
    assert lo <= 13.0 <= hi
    assert cohens_d([10.0, 11.0, 12.0], [20.0, 21.0, 22.0]) > 2.0
    assert permutation_test([10.0, 11.0, 12.0], [20.0, 21.0, 22.0]) < 0.2
    assert estimate_required_seeds(2.0, 2.0, 1.0) >= 2

    db = Database(database_path=":memory:")
    db.initialize()
    try:
        exps = ExperimentRepository(db)
        params = ParameterRepository(db)
        sigs = SignalRepository(db)
        scens = ScenarioRepository(db)
        for method, base_h in [("speculative", 20), ("evidence_based", 11)]:
            exp = exps.create(
                name=f"stat-{method}", generation_method=method, random_seed=200
            )
            for idx in range(3):
                p = SpeculativeParameterGenerator().generate_parameters(
                    random_seed=200 + idx
                )
                p["ai_capability_progression"]["horizon_years"] = base_h + idx
                params.create(
                    experiment_id=exp["id"],
                    generation_method=method,
                    parameters=p,
                    random_seed=200 + idx,
                )
        report = run_statistical_comparison(
            exps, params, sigs, scens, baseline_method="speculative"
        )
        assert "speculative" in report["methods"]
        assert "evidence_based" in report["methods"]
        comp = report["comparisons_vs_baseline"]["evidence_based_vs_speculative"]
        assert "ai_capability_progression.horizon_years" in comp
        assert (
            comp["ai_capability_progression.horizon_years"]["estimated_seeds_needed"]
            >= 2
        )
    finally:
        db.close()


def test_llm_provider_abstraction_and_budget():
    cfg = ConfigManager()
    default_provider = create_llm_provider(config=cfg)
    assert isinstance(default_provider, OllamaProvider)

    vllm_provider = create_llm_provider(
        config=cfg,
        provider="vllm",
        base_url="http://localhost:8000/v1",
        model="Gemma3:4b",
        max_tokens_budget=100,
    )
    assert isinstance(vllm_provider, OpenAICompatibleProvider)
    assert vllm_provider.get_model_digest() == "vllm:Gemma3:4b"

    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.raise_for_status = lambda: None
    fake_resp.json.return_value = {
        "choices": [{"message": {"content": json.dumps({"ok": True})}}],
        "usage": {"prompt_tokens": 40, "completion_tokens": 60, "total_tokens": 100},
    }
    vllm_provider._session.post = MagicMock(return_value=fake_resp)
    out = vllm_provider.generate_json("Test prompt")
    assert out == {"ok": True}

    # Budget is now exhausted (100 >= 100), so next call raises LLMProviderError
    try:
        vllm_provider.generate("Another prompt")
        assert False, "Expected budget error"
    except Exception as exc:
        assert "Token budget exceeded" in str(exc)
    vllm_provider.close()
