"""
Unit and integration tests for genetic execution orchestration in ExecutionManager
and CLI argument forwarding in run_experiment.py.
"""

from __future__ import annotations

import json
from typing import Any, cast
from unittest.mock import MagicMock, patch

import pytest

from core.config_manager import ConfigManager
from core.execution_manager import (
    OUTCOME_ERROR,
    OUTCOME_REJECTED,
    ExecutionAbortedError,
    ExecutionManager,
)
from core.experiment_manager import ExperimentManager
from core.logging_manager import LoggingManager
from database.database import Database
from genetic_algorithm.evolution_manager import EvolutionManager
from parameter_engine.genetic_generator import GeneticParameterGenerator
from scenario_engine.scenario_generator import (
    ScenarioGenerationError,
    ScenarioGenerator,
)


def _persist_stub_scenario(
    exp_mgr: ExperimentManager,
    *,
    experiment_id: str,
    parameter_set_id: str,
    seed: int | None,
) -> dict[str, Any]:
    import inspect

    title = f"Genetic Scenario {seed}"
    summary = "Deterministic test summary for genetic execution."
    narrative_text = (
        "Catalyst: Compute scaling accelerates. Acceleration: Distributed training scales. "
        "Inflection: Autonomous capability thresholds emerge. Stabilization: Governance regimes adapt."
    )
    payload = {
        "title": title,
        "summary": summary,
        "generation_method": "genetic",
        "random_seed": seed,
        "narrative_arcs": {
            "catalyst": "Catalyst text.",
            "acceleration": "Acceleration text.",
            "inflection_point": "Inflection text.",
            "stabilization": "Stabilization text.",
        },
        "implications": {
            "economic": "Economic text.",
            "geopolitical": "Geopolitical text.",
            "societal": "Societal text.",
            "alignment": "Alignment text.",
        },
        "wildcards": ["Wildcard A"],
    }

    sig = inspect.signature(exp_mgr.scenarios.create)
    accepted = set(sig.parameters.keys())
    kwargs: dict[str, Any] = {}

    for key, val in {
        "experiment_id": experiment_id,
        "parameter_set_id": parameter_set_id,
        "generation_method": "genetic",
        "random_seed": seed,
        "title": title,
        "summary": summary,
        "content": narrative_text if "content" in accepted else payload,
        "narrative": narrative_text,
        "scenario_data": payload,
        "assembled_data": {"scenario": payload},
        "status": "validated",
        "validation_status": "validated",
    }.items():
        if key in accepted:
            kwargs[key] = val

    return exp_mgr.scenarios.create(**kwargs)


class _StubScenarioGenerator:
    """Deterministic stub avoiding Ollama calls while exercising repository persistence."""

    def __init__(
        self, experiment_manager: ExperimentManager, fail_mode: str | None = None
    ) -> None:
        self.experiment_manager = experiment_manager
        self.fail_mode = fail_mode
        self.calls: list[dict[str, Any]] = []

    def generate_scenario_from_parameters(
        self,
        *,
        parameters: dict[str, Any],
        experiment_id: str,
        parameter_set_id: str,
        random_seed: int | None = None,
        max_correction_attempts: int | None = None,
    ) -> dict[str, Any]:
        self.calls.append(
            {
                "parameters": parameters,
                "experiment_id": experiment_id,
                "parameter_set_id": parameter_set_id,
                "random_seed": random_seed,
                "max_correction_attempts": max_correction_attempts,
            }
        )
        if self.fail_mode == "reject":
            raise ScenarioGenerationError(
                "Simulated validation rejection",
                scenario_id=f"rej-{random_seed}",
                validation_errors=["SEMANTIC_ERROR: simulated failure"],
            )
        if self.fail_mode == "error":
            raise RuntimeError("Simulated runtime failure")

        return _persist_stub_scenario(
            self.experiment_manager,
            experiment_id=experiment_id,
            parameter_set_id=parameter_set_id,
            seed=random_seed,
        )


@pytest.fixture
def runtime_env(tmp_path):
    db_path = tmp_path / "test_genetic_exec.db"
    db = Database(database_path=str(db_path))
    db.initialize()

    config = ConfigManager()
    logger_mgr = LoggingManager()
    ollama = MagicMock()
    ollama.model = config.get("ollama.model", "Gemma3:4b")

    exp_mgr = ExperimentManager(
        database=db,
        config=config,
        logger_manager=logger_mgr,
        ollama_client=ollama,
    )
    yield exp_mgr, config, logger_mgr
    db.close()


def _as_scenario_generator(stub: _StubScenarioGenerator) -> ScenarioGenerator:
    return cast(ScenarioGenerator, stub)


def test_genetic_execution_persists_ranked_provenance_and_scenarios(runtime_env):
    exp_mgr, config, logger_mgr = runtime_env
    stub_scenario_gen = _StubScenarioGenerator(exp_mgr)
    evo_mgr = EvolutionManager(config=config, logger_manager=logger_mgr)

    executor = ExecutionManager(
        experiment_manager=exp_mgr,
        scenario_generator=_as_scenario_generator(stub_scenario_gen),
        evolution_manager=evo_mgr,
    )

    exp = exp_mgr.create_experiment(
        name="Genetic unit integration test",
        generation_method="genetic",
        random_seed=200,
    )

    outcome = executor.run_experiment(
        exp["id"],
        scenario_count=2,
        require_ollama=False,
        population_size=6,
        generations=2,
    )

    assert isinstance(executor.parameter_generator, GeneticParameterGenerator)
    assert outcome.validated == 2
    assert outcome.rejected == 0
    assert outcome.errors == 0
    assert [r.seed for r in outcome.results] == [200, 201]
    assert [c["random_seed"] for c in stub_scenario_gen.calls] == [200, 201]

    all_param_sets = exp_mgr.parameters.get_by_experiment(exp["id"])
    assert len(all_param_sets) == 14

    candidate_sets = []
    lineage_sets = []
    for row in all_param_sets:
        meta = row["generation_metadata"]
        if isinstance(meta, str):
            meta = json.loads(meta)
        if meta.get("stage") == "evolution_population":
            lineage_sets.append(row)
        else:
            candidate_sets.append(row)

    assert len(lineage_sets) == 12
    assert len(candidate_sets) == 2

    generations = exp_mgr.evolution.get_generations_by_experiment(exp["id"])
    assert len(generations) == 2
    individuals = []
    for gen in generations:
        individuals.extend(exp_mgr.evolution.get_individuals_by_generation(gen["id"]))
    assert len(individuals) == 12

    for idx, ps in enumerate(
        sorted(candidate_sets, key=lambda row: row["random_seed"])
    ):
        assert ps["generation_method"] == "genetic"
        assert ps["random_seed"] == 200 + idx
        meta = ps["generation_metadata"]
        if isinstance(meta, str):
            meta = json.loads(meta)
        assert meta["generator_class"] == "GeneticParameterGenerator"
        assert meta["evolution_generations"] == 2
        assert meta["population_size"] == 6
        assert len(meta["persisted_generation_ids"]) == 2
        assert meta["persisted_individual_count"] == 12
        assert isinstance(meta["best_fitness"], float)
        assert len(meta["top_fitness_scores"]) == 2
        assert meta["top_fitness_scores"][0] >= meta["top_fitness_scores"][1]
        assert meta["candidate_fitness_score"] == meta["top_fitness_scores"][idx]
        assert exp_mgr.parameters.get_signals(ps["id"]) == []


def test_genetic_pool_preparation_is_deterministic_for_identical_seed(runtime_env):
    exp_mgr, config, logger_mgr = runtime_env
    executor = ExecutionManager(
        experiment_manager=exp_mgr,
        scenario_generator=_as_scenario_generator(_StubScenarioGenerator(exp_mgr)),
        evolution_manager=EvolutionManager(config=config, logger_manager=logger_mgr),
    )

    pool_a = executor._prepare_genetic_pool(
        base_seed=200,
        scenario_count=2,
        genetic_options={"population_size": 6, "generations": 2},
    )
    pool_b = executor._prepare_genetic_pool(
        base_seed=200,
        scenario_count=2,
        genetic_options={"population_size": 6, "generations": 2},
    )

    assert pool_a[0] == pool_b[0]
    assert pool_a[1] == pool_b[1]
    assert pool_a[2] == pool_b[2]
    assert pool_a[1] == sorted(pool_a[1], reverse=True)


def test_genetic_execution_handles_rejections_and_aborts_on_consecutive_errors(
    runtime_env,
):
    exp_mgr, config, logger_mgr = runtime_env

    # 1. Validation rejections are recorded as OUTCOME_REJECTED without aborting
    reject_exec = ExecutionManager(
        experiment_manager=exp_mgr,
        scenario_generator=_as_scenario_generator(
            _StubScenarioGenerator(exp_mgr, fail_mode="reject")
        ),
        evolution_manager=EvolutionManager(config=config, logger_manager=logger_mgr),
    )
    exp_reject = exp_mgr.create_experiment(
        name="Genetic rejection test",
        generation_method="genetic",
        random_seed=300,
    )
    reject_outcome = reject_exec.run_experiment(
        exp_reject["id"],
        scenario_count=2,
        require_ollama=False,
        population_size=4,
        generations=1,
    )
    assert reject_outcome.validated == 0
    assert reject_outcome.rejected == 2
    assert all(r.outcome == OUTCOME_REJECTED for r in reject_outcome.results)

    # 2. Repeated runtime errors abort after max_consecutive_errors
    error_exec = ExecutionManager(
        experiment_manager=exp_mgr,
        scenario_generator=_as_scenario_generator(
            _StubScenarioGenerator(exp_mgr, fail_mode="error")
        ),
        evolution_manager=EvolutionManager(config=config, logger_manager=logger_mgr),
    )
    exp_error = exp_mgr.create_experiment(
        name="Genetic abort test",
        generation_method="genetic",
        random_seed=400,
    )
    with pytest.raises(ExecutionAbortedError) as exc_info:
        error_exec.run_experiment(
            exp_error["id"],
            scenario_count=4,
            require_ollama=False,
            max_consecutive_errors=2,
            population_size=4,
            generations=1,
        )
    assert len(exc_info.value.results) == 2
    assert all(r.outcome == OUTCOME_ERROR for r in exc_info.value.results)


def test_run_experiment_cli_forwards_genetic_flags(tmp_path):
    import run_experiment

    db_path = tmp_path / "cli_genetic.db"
    captured: dict[str, Any] = {}

    def fake_run_experiment(_self, experiment_id, scenario_count, **kwargs):
        captured["experiment_id"] = experiment_id
        captured["scenario_count"] = scenario_count
        captured.update(kwargs)
        result = MagicMock()
        result.validated = 1
        result.rejected = 0
        result.errors = 0
        result.total_duration_seconds = 0.1
        result.experiment_summary = {
            "counts": {
                "parameter_sets": 1,
                "scenarios_total": 1,
                "scenarios_validated": 1,
                "scenarios_rejected": 0,
            }
        }
        return result

    argv = [
        "run_experiment.py",
        "--name",
        "CLI genetic check",
        "--method",
        "genetic",
        "--count",
        "2",
        "--seed",
        "200",
        "--population-size",
        "8",
        "--generations",
        "3",
        "--db",
        str(db_path),
    ]

    patch_target = patch.object(ExecutionManager, "run_experiment", fake_run_experiment)
    with patch("sys.argv", argv):
        with patch_target:
            rc = run_experiment.main()

    assert rc == 0
    assert captured["scenario_count"] == 2
    assert captured["population_size"] == 8
    assert captured["generations"] == 3


def test_genetic_run_persists_generations_individuals_and_parent_ids(runtime_env):
    exp_mgr, config, logger_mgr = runtime_env
    stub_scenario_gen = _StubScenarioGenerator(exp_mgr)
    evo_mgr = EvolutionManager(config=config, logger_manager=logger_mgr)

    executor = ExecutionManager(
        experiment_manager=exp_mgr,
        scenario_generator=_as_scenario_generator(stub_scenario_gen),
        evolution_manager=evo_mgr,
    )

    exp = exp_mgr.create_experiment(
        name="Genetic lineage regression test",
        generation_method="genetic",
        random_seed=205,
    )

    outcome = executor.run_experiment(
        exp["id"],
        scenario_count=1,
        population_size=6,
        generations=2,
        require_ollama=False,
    )
    assert outcome.validated == 1

    gens = exp_mgr.evolution.get_generations_by_experiment(exp["id"])
    assert len(gens) == 2

    gen0_inds = exp_mgr.evolution.get_individuals_by_generation(gens[0]["id"])
    gen1_inds = exp_mgr.evolution.get_individuals_by_generation(gens[1]["id"])
    assert len(gen0_inds) == 6
    assert len(gen1_inds) == 6

    gen0_ids = {str(ind["id"]) for ind in gen0_inds}
    assert all(ind.get("id") for ind in gen0_inds + gen1_inds)
    # Generation 1 individuals must reference Generation 0 parent IDs
    has_parent = False
    for ind in gen1_inds:
        p1 = ind.get("parent_1_id")
        p2 = ind.get("parent_2_id")
        if p1 is not None:
            assert str(p1) in gen0_ids
            has_parent = True
        if p2 is not None:
            assert str(p2) in gen0_ids
    assert has_parent
