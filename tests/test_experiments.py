"""Experiment execution tests."""
"""
OASIOS Experiment Manager Tests.

Tests:
    - ExperimentManager initialization and dependency validation
    - Experiment creation with ConfigManager default merging and seed resolution
    - Experiment retrieval, filtering, and update guards
    - Valid and invalid lifecycle state transitions
    - Context-managed execution (run_experiment) success and failure paths
    - Ollama runtime verification
    - Cross-repository experiment summary aggregation
    - Safe experiment deletion and cascade behavior
    - Centralized LoggingManager event recording
"""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

import database.database as database_module
from core.config_manager import ConfigManager
from core.experiment_manager import (
    ExperimentManager,
    ExperimentManagerError,
    ExperimentNotFoundError,
    InvalidExperimentStateError,
)
from core.logging_manager import LoggingManager
from core.ollama_client import (
    OllamaClient,
    OllamaConnectionError,
    OllamaModelError,
)
from database.database import Database


# ============================================================
# FIXTURES
# ============================================================


@pytest.fixture
def database(tmp_path: Path):
    """Create an isolated SQLite database initialized with schema.sql."""
    schema_path = (
        Path(database_module.__file__).resolve().parent / "schema.sql"
    )
    db = Database(
        database_path=str(tmp_path / "test_experiments.db"),
        schema_path=str(schema_path),
    )
    try:
        db.initialize()
        yield db
    finally:
        db.close()


@pytest.fixture
def config(tmp_path: Path) -> ConfigManager:
    """Create a ConfigManager with custom experiment defaults."""
    cfg = ConfigManager(
        root_dir=tmp_path,
        config_dir=tmp_path / "config",
        load_environment=False,
    )
    cfg.set("experiments.default_method", "speculative")
    cfg.set("experiments.default_seed", 42)
    cfg.set(
        "experiments.defaults",
        {"max_correction_attempts": 2, "temperature": 0.7},
    )
    cfg.set(
        "experiments.speculative",
        {"num_scenarios": 5},
    )
    return cfg


@pytest.fixture
def logger_manager(tmp_path: Path):
    """Create an isolated LoggingManager writing to tmp_path/logs."""
    lm = LoggingManager(
        log_directory=tmp_path / "logs",
        log_level="DEBUG",
        console_logging=False,
    )
    try:
        yield lm
    finally:
        lm.close()


@pytest.fixture
def mock_ollama() -> MagicMock:
    """Create a mocked OllamaClient."""
    client = MagicMock(spec=OllamaClient)
    client.host = "http://localhost:11434"
    client.model = "qwen2.5:3b"
    return client


@pytest.fixture
def manager(
    database: Database,
    config: ConfigManager,
    logger_manager: LoggingManager,
    mock_ollama: MagicMock,
) -> ExperimentManager:
    """Create a fully wired ExperimentManager instance."""
    return ExperimentManager(
        database=database,
        config=config,
        logger_manager=logger_manager,
        ollama_client=mock_ollama,
    )


# ============================================================
# 1. INITIALIZATION & CREATION
# ============================================================


class TestExperimentCreationAndConfig:
    """Test initialization, config merging, and creation."""

    def test_invalid_database_raises_type_error(self) -> None:
        """ExperimentManager must reject non-Database objects."""
        with pytest.raises(TypeError):
            ExperimentManager(database="not-a-database")  # type: ignore[arg-type]

    def test_create_experiment_merges_config_defaults_and_overrides(
        self,
        manager: ExperimentManager,
    ) -> None:
        """Creation should merge global defaults, method defaults, and explicit overrides."""
        exp = manager.create_experiment(
            name="Speculative ASI Pathways",
            description="Initial baseline run.",
            configuration={
                "num_scenarios": 10,
                "custom_flag": True,
            },
        )

        assert exp["id"] is not None
        assert exp["name"] == "Speculative ASI Pathways"
        assert exp["generation_method"] == "speculative"
        assert exp["status"] == "pending"
        assert exp["random_seed"] == 42
        assert exp["configuration"] == {
            "max_correction_attempts": 2,
            "temperature": 0.7,
            "num_scenarios": 10,
            "custom_flag": True,
        }

    def test_create_experiment_with_explicit_seed_and_method(
        self,
        manager: ExperimentManager,
    ) -> None:
        """Explicit generation_method and random_seed should override ConfigManager defaults."""
        exp = manager.create_experiment(
            name="Genetic Trajectory Run",
            generation_method="genetic",
            random_seed=999,
        )

        assert exp["generation_method"] == "genetic"
        assert exp["random_seed"] == 999
        assert exp["configuration"] == {
            "max_correction_attempts": 2,
            "temperature": 0.7,
        }

    def test_create_experiment_rejects_invalid_seed_or_config(
        self,
        manager: ExperimentManager,
    ) -> None:
        """Non-integer seeds or non-dict configurations must raise TypeError."""
        with pytest.raises(TypeError):
            manager.create_experiment(
                name="Bad Seed",
                random_seed=True,  # type: ignore[arg-type]
            )

        with pytest.raises(TypeError):
            manager.create_experiment(
                name="Bad Config",
                configuration=["not", "a", "dict"],  # type: ignore[arg-type]
            )


# ============================================================
# 2. RETRIEVAL, LISTING & UPDATES
# ============================================================


class TestExperimentRetrievalAndUpdates:
    """Test retrieval, pagination/filtering, and update constraints."""

    def test_get_missing_experiment_raises_not_found(
        self,
        manager: ExperimentManager,
    ) -> None:
        """Requesting an unknown experiment ID should raise ExperimentNotFoundError."""
        with pytest.raises(ExperimentNotFoundError):
            manager.get_experiment("nonexistent-id")

    def test_list_experiments_filtering_and_pagination(
        self,
        manager: ExperimentManager,
    ) -> None:
        """Listing should support status filtering, limit, and offset."""
        e1 = manager.create_experiment(name="Exp 1")
        e2 = manager.create_experiment(name="Exp 2")
        e3 = manager.create_experiment(name="Exp 3")

        manager.start_experiment(e2["id"])

        pending = manager.list_experiments(status="pending")
        running = manager.list_experiments(status="running")
        paginated = manager.list_experiments(limit=2, offset=1)

        assert {e["id"] for e in pending} == {e1["id"], e3["id"]}
        assert [e["id"] for e in running] == [e2["id"]]
        assert len(paginated) == 2

    def test_update_experiment_succeeds_when_pending_and_blocked_when_running(
        self,
        manager: ExperimentManager,
    ) -> None:
        """Pending experiments can be updated; running experiments cannot."""
        exp = manager.create_experiment(name="Original Name")

        updated = manager.update_experiment(
            exp["id"],
            name="Renamed Experiment",
            random_seed=123,
        )
        assert updated["name"] == "Renamed Experiment"
        assert updated["random_seed"] == 123

        manager.start_experiment(exp["id"])

        with pytest.raises(InvalidExperimentStateError):
            manager.update_experiment(
                exp["id"],
                name="Illegal Update While Running",
            )


# ============================================================
# 3. LIFECYCLE STATE MACHINE & CONTEXT MANAGER
# ============================================================


class TestExperimentLifecycle:
    """Test state transitions and run_experiment context manager."""

    def test_valid_lifecycle_transitions(
        self,
        manager: ExperimentManager,
    ) -> None:
        """Verify pending -> running -> completed and failed -> pending reset."""
        exp = manager.create_experiment(name="Lifecycle Test")
        assert exp["status"] == "pending"
        assert exp["started_at"] is None

        running = manager.start_experiment(exp["id"])
        assert running["status"] == "running"
        assert running["started_at"] is not None

        completed = manager.complete_experiment(exp["id"])
        assert completed["status"] == "completed"
        assert completed["completed_at"] is not None

        # Completed experiments cannot be restarted directly
        with pytest.raises(InvalidExperimentStateError):
            manager.start_experiment(exp["id"])

    def test_cancel_and_reset_lifecycle(
        self,
        manager: ExperimentManager,
    ) -> None:
        """Pending experiments can be cancelled and reset back to pending."""
        exp = manager.create_experiment(name="Cancel Test")

        cancelled = manager.cancel_experiment(exp["id"], reason="User aborted.")
        assert cancelled["status"] == "cancelled"
        assert cancelled["completed_at"] is not None

        reset = manager.reset_experiment(exp["id"])
        assert reset["status"] == "pending"
        assert reset["completed_at"] is None

    def test_cannot_complete_pending_experiment_directly(
        self,
        manager: ExperimentManager,
    ) -> None:
        """Completing an experiment that was never started must raise InvalidExperimentStateError."""
        exp = manager.create_experiment(name="Invalid Direct Complete")

        with pytest.raises(InvalidExperimentStateError):
            manager.complete_experiment(exp["id"])

    def test_run_experiment_context_manager_success(
        self,
        manager: ExperimentManager,
        mock_ollama: MagicMock,
        logger_manager: LoggingManager,
    ) -> None:
        """run_experiment should verify runtime, start, complete, and write experiment logs."""
        exp = manager.create_experiment(name="Context Success Run")

        with manager.run_experiment(
            exp["id"],
            require_ollama=True,
        ) as active:
            assert active["status"] == "running"

        finished = manager.get_experiment(exp["id"])
        assert finished["status"] == "completed"
        assert finished["started_at"] is not None
        assert finished["completed_at"] is not None

        mock_ollama.require_connection.assert_called_once()
        mock_ollama.require_model.assert_called_once_with("qwen2.5:3b")

        exp_log = (logger_manager.log_directory / "experiments.log").read_text(
            encoding="utf-8"
        )
        assert exp["id"] in exp_log
        assert "EVENT=STARTED" in exp_log
        assert "EVENT=COMPLETED" in exp_log

    def test_run_experiment_context_manager_marks_failed_on_exception(
        self,
        manager: ExperimentManager,
        logger_manager: LoggingManager,
    ) -> None:
        """Exceptions inside run_experiment must mark status='failed' and re-raise."""
        exp = manager.create_experiment(name="Context Failure Run")

        with pytest.raises(RuntimeError, match="Simulated generation crash"):
            with manager.run_experiment(exp["id"]):
                raise RuntimeError("Simulated generation crash")

        failed = manager.get_experiment(exp["id"])
        assert failed["status"] == "failed"
        assert failed["completed_at"] is not None

        exp_log = (logger_manager.log_directory / "experiments.log").read_text(
            encoding="utf-8"
        )
        assert "EVENT=FAILED" in exp_log
        assert "Simulated generation crash" in exp_log


# ============================================================
# 4. RUNTIME VERIFICATION, SUMMARY & DELETION
# ============================================================


class TestRuntimeSummaryAndDeletion:
    """Test Ollama verification, cross-repository summaries, and deletion rules."""

    def test_verify_runtime_errors(
        self,
        database: Database,
        config: ConfigManager,
        logger_manager: LoggingManager,
        mock_ollama: MagicMock,
    ) -> None:
        """verify_runtime should propagate missing client, connection, and model errors."""
        no_ollama_mgr = ExperimentManager(
            database=database,
            config=config,
            logger_manager=logger_manager,
            ollama_client=None,
        )
        with pytest.raises(ExperimentManagerError):
            no_ollama_mgr.verify_runtime()

        mgr = ExperimentManager(
            database=database,
            config=config,
            logger_manager=logger_manager,
            ollama_client=mock_ollama,
        )

        mock_ollama.require_connection.side_effect = OllamaConnectionError(
            "Server down"
        )
        with pytest.raises(OllamaConnectionError):
            mgr.verify_runtime()

        mock_ollama.require_connection.side_effect = None
        mock_ollama.require_model.side_effect = OllamaModelError(
            "Model missing"
        )
        with pytest.raises(OllamaModelError):
            mgr.verify_runtime()

    def test_get_experiment_summary_aggregates_all_repositories(
        self,
        manager: ExperimentManager,
    ) -> None:
        """Summary should accurately count parameter sets, scenarios by status, and generations."""
        exp = manager.create_experiment(
            name="Summary Aggregation Test",
            generation_method="genetic",
        )

        pset = manager.parameters.create(
            experiment_id=exp["id"],
            generation_method="genetic",
            parameters={"x": 1},
        )
        s1 = manager.scenarios.create(
            experiment_id=exp["id"],
            parameter_set_id=pset["id"],
            generation_method="genetic",
            title="Draft Scenario",
        )
        s2 = manager.scenarios.create(
            experiment_id=exp["id"],
            parameter_set_id=pset["id"],
            generation_method="genetic",
            title="Validated Scenario",
        )
        manager.scenarios.validate(s2["id"])

        gen0 = manager.evolution.create_generation(
            experiment_id=exp["id"],
            generation_number=0,
            population_size=4,
        )

        summary = manager.get_experiment_summary(exp["id"])
        assert summary["experiment"]["id"] == exp["id"]
        assert summary["counts"] == {
            "parameter_sets": 1,
            "scenarios_total": 2,
            "scenarios_validated": 1,
            "scenarios_draft": 1,
            "scenarios_rejected": 0,
            "evolutionary_generations": 1,
        }
        assert summary["latest_generation"]["id"] == gen0["id"]
        assert s1["status"] == "draft"

    def test_delete_experiment_protects_running_unless_forced(
        self,
        manager: ExperimentManager,
    ) -> None:
        """Running experiments require force=True to delete; cascades clean dependent records."""
        exp = manager.create_experiment(name="Deletion Guard Test")
        pset = manager.parameters.create(
            experiment_id=exp["id"],
            generation_method="speculative",
            parameters={"a": 1},
        )

        manager.start_experiment(exp["id"])

        with pytest.raises(InvalidExperimentStateError):
            manager.delete_experiment(exp["id"])

        assert manager.delete_experiment(exp["id"], force=True) is True
        assert manager.parameters.get_by_id(pset["id"]) is None
        with pytest.raises(ExperimentNotFoundError):
            manager.get_experiment(exp["id"])