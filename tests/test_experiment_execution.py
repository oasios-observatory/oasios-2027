"""
OASIOS Experiment Execution Integration Tests.

Covers ExecutionManager running speculative and evidence-based workflows
through the real ExperimentManager, repositories, ScenarioGenerator and
Validation System. Only Ollama (and narrative text) is mocked.

Tests:
- Lifecycle: pending -> running -> completed / failed / cancelled
- Per-scenario seeds and parameter-set provenance
- Evidence-based parameter generation and signal provenance linking
- Rejected scenarios as results, errors as aborts
- Interrupt handling, resume via start_index, argument validation
"""

import copy
from pathlib import Path
from typing import Optional
from unittest.mock import MagicMock

import pytest

import database.database as database_module
from core.config_manager import ConfigManager
from core.execution_manager import (
    ExecutionAbortedError,
    ExecutionManager,
    ExecutionManagerError,
)
from core.experiment_manager import (
    ExperimentManager,
    ExperimentNotFoundError,
    InvalidExperimentStateError,
)
from core.logging_manager import LoggingManager
from core.ollama_client import OllamaConnectionError
from database.database import Database
from database.repositories.parameter_repository import ParameterRepository
from database.repositories.scenario_repository import ScenarioRepository
from database.repositories.signal_repository import SignalRepository
from parameter_engine.parameter_mapper import ParameterMapper
from parameter_engine.speculative_generator import SpeculativeParameterGenerator
from scenario_engine.narrative_generator import NarrativeGenerationError


def make_payload(spec: dict) -> dict:
    """A scenario that is valid for the given parameter specification."""
    return {
        "title": "Recursive Singularity Takeoff",
        "executive_summary": (
            "A rapid recursive self-improvement cycle leads to autonomous "
            "ASI emergence within one decade."
        ),
        "target_horizon_years": spec["target_horizon_years"],
        "emergence_profile": dict(spec["emergence_profile"]),
        "narrative_arcs": {
            "catalyst": "Algorithmic breakthrough in automated theorem proving.",
            "acceleration": "Hardware scaling combined with large efficiency gains.",
            "inflection_point": "Self-modifying code rewrites spread across datacenters.",
            "stabilization": "Planetary resource allocation settles into a new equilibrium.",
        },
        "implications": {
            "economic": "Cognitive labor is almost entirely automated within years.",
            "geopolitical": "Competing blocs race for frontier compute access.",
            "societal": "Populations adapt slowly to delegated cognitive governance.",
            "alignment": "Oversight relies on partial interpretability and audits.",
        },
        "wildcards": [
            "Extraterrestrial signal detection",
            "Global quantum cryptography break",
        ],
        "regime_tags": list(spec["regime_tags"]),
    }


class RecordingGenerator(SpeculativeParameterGenerator):
    """Real parameter generator that remembers what it produced."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.calls = []

    def generate_parameters(self, random_seed=None, **kwargs):
        parameters = super().generate_parameters(random_seed=random_seed, **kwargs)
        self.calls.append((random_seed, copy.deepcopy(parameters)))
        return parameters


# ======================================================================
# FIXTURES
# ======================================================================


@pytest.fixture
def database(tmp_path: Path):
    if database_module.__file__ is None:
        raise RuntimeError("database.database module has no __file__ attribute.")
    schema_path = Path(database_module.__file__).resolve().parent / "schema.sql"
    db = Database(
        database_path=str(tmp_path / "test_execution.db"),
        schema_path=str(schema_path),
    )
    db.initialize()
    yield db
    db.close()


@pytest.fixture
def logger_manager(tmp_path: Path):
    lm = LoggingManager(
        log_directory=tmp_path / "logs", log_level="DEBUG", console_logging=False
    )
    yield lm
    lm.close()


@pytest.fixture
def config() -> ConfigManager:
    return ConfigManager(load_environment=False)


@pytest.fixture
def ollama() -> MagicMock:
    client = MagicMock()
    client.model = "Gemma3:4b"
    return client


@pytest.fixture
def experiments(database, config, logger_manager, ollama) -> ExperimentManager:
    return ExperimentManager(
        database=database,
        config=config,
        logger_manager=logger_manager,
        ollama_client=ollama,
    )


@pytest.fixture
def recorder(config, logger_manager) -> RecordingGenerator:
    return RecordingGenerator(config=config, logger_manager=logger_manager)


@pytest.fixture
def executor(experiments, recorder) -> ExecutionManager:
    manager = ExecutionManager(experiments, parameter_generator=recorder)

    def narrative(
        prompt_context, schema=None, experiment_id=None, temperature=None, seed=None
    ):
        manager.narrative_seeds.append(seed)
        if not recorder.calls:
            raise AssertionError(
                "No parameter generation call recorded before narrative call."
            )
        _, parameters = recorder.calls[-1]
        spec = ParameterMapper().map_to_scenario_specification(parameters)
        return manager.narrative_behaviour(len(recorder.calls) - 1, make_payload(spec))

    manager.narrative_seeds = []
    manager.narrative_behaviour = lambda index, payload: payload
    manager.scenario_generator.narrative_generator = MagicMock()
    manager.scenario_generator.narrative_generator.generate_narrative.side_effect = (
        narrative
    )
    return manager


@pytest.fixture
def experiment(experiments) -> dict:
    return experiments.create_experiment(
        name="Execution test", generation_method="speculative", random_seed=100
    )


def status_of(experiments: ExperimentManager, experiment: dict) -> str:
    return experiments.get_experiment(str(experiment["id"]))["status"]


def with_placeholder(payload: dict) -> dict:
    bad = copy.deepcopy(payload)
    bad["narrative_arcs"]["catalyst"] = "Lorem ipsum dolor sit amet here."
    return bad


# ======================================================================
# TESTS
# ======================================================================


class TestExecution:
    def test_runs_all_scenarios_inside_the_lifecycle(
        self, executor, experiments, experiment, ollama
    ):
        result = executor.run_speculative_experiment(str(experiment["id"]), 3)

        assert status_of(experiments, experiment) == "completed"
        assert (result.validated, result.rejected, result.errors) == (3, 0, 0)
        assert [r.seed for r in result.results] == [100, 101, 102]
        assert [r.index for r in result.results] == [0, 1, 2]
        counts = result.experiment_summary["counts"]
        assert counts["parameter_sets"] == 3
        assert counts["scenarios_total"] == 3
        assert counts["scenarios_validated"] == 3
        ollama.require_connection.assert_called_once()
        ollama.generate_json.assert_not_called()  # nothing needed correction

    def test_parameter_sets_record_seed_and_provenance(
        self, executor, experiments, experiment, database
    ):
        executor.run_speculative_experiment(str(experiment["id"]), 2)

        sets = ParameterRepository(database).get_by_experiment(str(experiment["id"]))
        by_index = {s["generation_metadata"]["index"]: s for s in sets}

        assert sorted(by_index) == [0, 1]
        for index, parameter_set in by_index.items():
            metadata = parameter_set["generation_metadata"]
            assert parameter_set["random_seed"] == 100 + index
            assert metadata["random_seed"] == 100 + index
            assert metadata["generator_class"] == "RecordingGenerator"
            assert metadata["generator_version"] == "0.1.0"

    def test_each_scenario_links_to_its_own_parameter_set(
        self, executor, experiment, database
    ):
        result = executor.run_speculative_experiment(str(experiment["id"]), 3)
        repository = ScenarioRepository(database)

        linked = {
            repository.get_by_id(str(r.scenario_id))["parameter_set_id"]
            for r in result.results
        }
        assert linked == {r.parameter_set_id for r in result.results}
        assert len(linked) == 3

    def test_each_scenario_generates_its_narrative_with_its_own_seed(
        self, executor, experiment
    ):
        executor.run_speculative_experiment(str(experiment["id"]), 3)
        assert executor.narrative_seeds == [100, 101, 102]

    def test_model_is_unloaded_once_before_the_first_scenario(
        self, executor, experiment, ollama
    ):
        executor.run_speculative_experiment(str(experiment["id"]), 3)
        ollama.ensure_cold_start.assert_called_once()

    def test_a_failed_unload_does_not_stop_the_run(
        self, executor, experiments, experiment, ollama
    ):
        ollama.ensure_cold_start.side_effect = RuntimeError("cannot unload")

        result = executor.run_speculative_experiment(str(experiment["id"]), 2)

        assert result.validated == 2
        assert status_of(experiments, experiment) == "completed"

    def test_on_start_is_called_before_each_scenario_with_its_seed(
        self, executor, experiment
    ):
        events = []
        executor.run_speculative_experiment(
            str(experiment["id"]),
            2,
            on_start=lambda index, seed: events.append(("start", index, seed)),
            on_result=lambda result: events.append(
                ("result", result.index, result.seed)
            ),
        )
        assert events == [
            ("start", 0, 100),
            ("result", 0, 100),
            ("start", 1, 101),
            ("result", 1, 101),
        ]

    def test_on_result_is_called_in_order(self, executor, experiment):
        seen = []
        executor.run_speculative_experiment(
            str(experiment["id"]), 3, on_result=lambda r: seen.append(r.index)
        )
        assert seen == [0, 1, 2]

    def test_start_index_continues_the_seed_sequence(self, executor, experiment):
        result = executor.run_speculative_experiment(
            str(experiment["id"]), 2, start_index=2
        )
        assert [r.index for r in result.results] == [2, 3]
        assert [r.seed for r in result.results] == [102, 103]

    def test_max_correction_attempts_is_passed_through(
        self, executor, experiment, ollama
    ):
        executor.narrative_behaviour = lambda i, p: with_placeholder(p)

        result = executor.run_speculative_experiment(
            str(experiment["id"]), 1, max_correction_attempts=0
        )

        assert result.rejected == 1
        ollama.generate_json.assert_not_called()


class TestEvidenceExecution:
    def test_evidence_based_experiment_persists_parameters_and_signal_links(
        self, experiments, database, ollama
    ):
        sig_repo = SignalRepository(database)
        param_repo = ParameterRepository(database)

        high_sig = sig_repo.create(
            title="Formal alignment verification milestone",
            classification="alignment_safety",
            source_name="arxiv",
            relevance_score=0.92,
            confidence_score=0.88,
            content="Verified safety bounds for autonomous agents.",
        )
        low_sig = sig_repo.create(
            title="Low relevance background item",
            classification="economic_labor",
            source_name="feeds",
            relevance_score=0.15,
            confidence_score=0.5,
            content="Minor background report.",
        )

        ev_exp = experiments.create_experiment(
            name="Evidence test",
            generation_method="evidence_based",
            random_seed=200,
        )
        ev_exp_id = str(ev_exp["id"])

        generated_params = []
        narrative_seeds: list[Optional[int]] = []
        manager = ExecutionManager(experiments, signal_repository=sig_repo)

        def narrative(
            prompt_context, schema=None, experiment_id=None, temperature=None, seed=None
        ):
            narrative_seeds.append(seed)
            spec = ParameterMapper().map_to_scenario_specification(generated_params[-1])
            return make_payload(spec)

        ev_gen = manager._resolve_parameter_generator("evidence_based")
        orig_generate = ev_gen.generate_parameters

        def wrapped_generate(*args, **kwargs):
            params = orig_generate(*args, **kwargs)
            generated_params.append(copy.deepcopy(params))
            return params

        ev_gen.generate_parameters = wrapped_generate
        manager._injected_parameter_generator = ev_gen
        manager.scenario_generator.narrative_generator = MagicMock()
        manager.scenario_generator.narrative_generator.generate_narrative.side_effect = (
            narrative
        )

        result = manager.run_experiment(
            ev_exp_id,
            2,
            min_relevance=0.5,
            classification="alignment_safety",
        )

        assert status_of(experiments, ev_exp) == "completed"
        assert (result.validated, result.rejected, result.errors) == (2, 0, 0)
        assert [r.seed for r in result.results] == [200, 201]
        assert narrative_seeds == [200, 201]

        param_sets = param_repo.get_by_experiment(ev_exp_id)
        assert len(param_sets) == 2
        for pset in param_sets:
            assert pset["generation_method"] == "evidence_based"
            assert (
                pset["generation_metadata"]["generator_class"]
                == "EvidenceParameterGenerator"
            )
            assert pset["generation_metadata"]["influencing_signal_ids"] == [
                high_sig["id"]
            ]

            linked = param_repo.get_signals(str(pset["id"]))
            linked_ids = {row["id"] for row in linked}
            assert linked_ids == {high_sig["id"]}
            assert low_sig["id"] not in linked_ids
            assert linked[0]["influence_weight"] is not None

        ollama.require_connection.assert_called_once()


class TestOutcomes:
    def test_rejected_scenarios_are_results_not_failures(
        self, executor, experiments, experiment, ollama
    ):
        executor.narrative_behaviour = lambda i, p: with_placeholder(p) if i == 1 else p

        def corrector_output(**kwargs):
            _, parameters = executor.parameter_generator.calls[-1]
            spec = ParameterMapper().map_to_scenario_specification(parameters)
            return with_placeholder(make_payload(spec))

        ollama.generate_json.side_effect = corrector_output

        result = executor.run_speculative_experiment(str(experiment["id"]), 3)

        assert status_of(experiments, experiment) == "completed"
        assert (result.validated, result.rejected, result.errors) == (2, 1, 0)
        rejected = result.results[1]
        assert rejected.outcome == "rejected"
        assert rejected.scenario_id is not None
        assert "PLACEHOLDER_TEXT" in str(rejected.error)
        assert ollama.generate_json.call_count == 2
        counts = result.experiment_summary["counts"]
        assert counts["scenarios_rejected"] == 1
        assert counts["scenarios_validated"] == 2

    def test_repeated_errors_abort_and_fail_the_experiment(
        self, executor, experiments, experiment, database
    ):
        def explode(index, payload):
            raise NarrativeGenerationError("ollama unavailable")

        executor.narrative_behaviour = explode

        with pytest.raises(ExecutionAbortedError) as info:
            executor.run_speculative_experiment(
                str(experiment["id"]), 5, max_consecutive_errors=2
            )

        assert len(info.value.results) == 2
        assert all(r.outcome == "error" for r in info.value.results)
        assert "ollama unavailable" in str(info.value)
        assert status_of(experiments, experiment) == "failed"
        assert (
            ParameterRepository(database).count(experiment_id=str(experiment["id"]))
            == 0
        )
        assert (
            ScenarioRepository(database).count(experiment_id=str(experiment["id"])) == 0
        )

    def test_isolated_errors_do_not_abort(self, executor, experiments, experiment):
        def flaky(index, payload):
            if index in (0, 2):
                raise NarrativeGenerationError("transient")
            return payload

        executor.narrative_behaviour = flaky

        result = executor.run_speculative_experiment(
            str(experiment["id"]), 4, max_consecutive_errors=2
        )

        assert status_of(experiments, experiment) == "completed"
        assert (result.validated, result.errors) == (2, 2)
        assert str(result.results[0].error).startswith("NarrativeGenerationError")

    def test_ctrl_c_cancels_and_keeps_completed_work(
        self, executor, experiments, experiment, database
    ):
        def interrupt(index, payload):
            if index == 1:
                raise KeyboardInterrupt
            return payload

        executor.narrative_behaviour = interrupt

        with pytest.raises(KeyboardInterrupt):
            executor.run_speculative_experiment(str(experiment["id"]), 3)

        assert status_of(experiments, experiment) == "cancelled"
        repository = ScenarioRepository(database)
        assert (
            repository.count(experiment_id=str(experiment["id"]), status="validated")
            == 1
        )


class TestGuards:
    def test_a_model_that_differs_from_the_clients_is_refused(
        self, executor, experiments, experiment
    ):
        """Generation uses the client's model, so a different one must not be silently accepted."""
        with pytest.raises(ExecutionManagerError, match="differs"):
            executor.run_speculative_experiment(
                str(experiment["id"]), 1, model="some-other-model:8b"
            )
        assert status_of(experiments, experiment) == "pending"

    def test_the_clients_own_model_is_accepted(self, executor, experiment, ollama):
        result = executor.run_speculative_experiment(
            str(experiment["id"]), 1, model=ollama.model
        )
        assert result.validated == 1

    def test_unknown_experiment(self, executor):
        with pytest.raises(ExperimentNotFoundError):
            executor.run_speculative_experiment("missing", 1)

    def test_only_speculative_experiments_are_supported(self, executor, experiments):
        other = experiments.create_experiment(
            name="Other", generation_method="evidence_based"
        )
        with pytest.raises(ExecutionManagerError, match="speculative"):
            executor.run_speculative_experiment(str(other["id"]), 1)
        assert status_of(experiments, other) == "pending"

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"scenario_count": 0},
            {"scenario_count": -1},
            {"scenario_count": True},
            {"scenario_count": 1, "start_index": -1},
            {"scenario_count": 1, "max_consecutive_errors": 0},
        ],
    )
    def test_invalid_arguments_leave_the_experiment_untouched(
        self, executor, experiments, experiment, kwargs
    ):
        with pytest.raises(ValueError):
            executor.run_speculative_experiment(str(experiment["id"]), **kwargs)
        assert status_of(experiments, experiment) == "pending"

    def test_unreachable_ollama_stops_before_starting(
        self, executor, experiments, experiment, ollama, database
    ):
        ollama.require_connection.side_effect = OllamaConnectionError("down")

        with pytest.raises(OllamaConnectionError):
            executor.run_speculative_experiment(str(experiment["id"]), 2)

        assert status_of(experiments, experiment) == "pending"
        assert (
            ParameterRepository(database).count(experiment_id=str(experiment["id"]))
            == 0
        )

    def test_completed_experiment_cannot_be_rerun(
        self, executor, experiments, experiment
    ):
        executor.run_speculative_experiment(str(experiment["id"]), 1)
        with pytest.raises(InvalidExperimentStateError):
            executor.run_speculative_experiment(str(experiment["id"]), 1)
        assert status_of(experiments, experiment) == "completed"

    def test_requires_an_experiment_manager(self):
        with pytest.raises(TypeError):
            ExecutionManager(MagicMock())
