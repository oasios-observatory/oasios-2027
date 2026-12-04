"""
OASIOS — Experiment Manager
============================================================

Coordinates research experiment lifecycle, configuration,
execution tracking, and cross-repository summaries.

Responsibilities:
    - Create and configure experiments using ConfigManager defaults
    - Manage valid experiment lifecycle transitions
    - Coordinate context-managed experiment execution
    - Record lifecycle events via LoggingManager
    - Verify local Ollama readiness prior to LLM-backed runs
    - Aggregate experiment metrics across persistence repositories
    - Enforce domain-level lifecycle and deletion rules

Architectural boundaries:
    - Delegates all SQL persistence to repositories
    - Does not duplicate Parameter Engine, Scenario Engine,
      or Genetic Algorithm generation logic
"""

from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from typing import Any, Iterator, Optional

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager, logging_manager
from core.ollama_client import (
    OllamaClient,
    OllamaClientError,
    OllamaConnectionError,
    OllamaModelError,
)
from database.database import Database
from database.repositories.evolution_repository import EvolutionRepository
from database.repositories.experiment_repository import ExperimentRepository
from database.repositories.parameter_repository import ParameterRepository
from database.repositories.scenario_repository import ScenarioRepository
from database.repositories.signal_repository import SignalRepository


# ============================================================
# EXCEPTIONS
# ============================================================


class ExperimentManagerError(Exception):
    """Base exception for ExperimentManager operations."""


class ExperimentNotFoundError(ExperimentManagerError):
    """Raised when a requested experiment does not exist."""


class InvalidExperimentStateError(ExperimentManagerError):
    """Raised when an invalid lifecycle transition is attempted."""


# ============================================================
# EXPERIMENT MANAGER
# ============================================================


class ExperimentManager:
    """
    Application-level coordinator for OASIOS research experiments.

    Integrates:
        - ConfigManager
        - LoggingManager
        - Database & Repositories
        - Optional OllamaClient for runtime readiness checks
    """

    VALID_TRANSITIONS: dict[str, set[str]] = {
        "pending": {"running", "cancelled"},
        "running": {"completed", "failed", "cancelled"},
        "completed": set(),
        "failed": {"pending", "running"},
        "cancelled": {"pending"},
    }

    def __init__(
        self,
        database: Database,
        config: Optional[ConfigManager] = None,
        logger_manager: Optional[LoggingManager] = None,
        ollama_client: Optional[OllamaClient] = None,
        experiment_repository: Optional[ExperimentRepository] = None,
        parameter_repository: Optional[ParameterRepository] = None,
        scenario_repository: Optional[ScenarioRepository] = None,
        signal_repository: Optional[SignalRepository] = None,
        evolution_repository: Optional[EvolutionRepository] = None,
    ) -> None:
        if not isinstance(database, Database):
            raise TypeError(
                "database must be an instance of Database."
            )

        self.database = database
        self.config = (
            config if config is not None else ConfigManager()
        )
        self.logger_manager = (
            logger_manager
            if logger_manager is not None
            else logging_manager
        )
        self.ollama_client = ollama_client

        self.experiments = (
            experiment_repository
            if experiment_repository is not None
            else ExperimentRepository(database)
        )
        self.parameters = (
            parameter_repository
            if parameter_repository is not None
            else ParameterRepository(database)
        )
        self.scenarios = (
            scenario_repository
            if scenario_repository is not None
            else ScenarioRepository(database)
        )
        self.signals = (
            signal_repository
            if signal_repository is not None
            else SignalRepository(database)
        )
        self.evolution = (
            evolution_repository
            if evolution_repository is not None
            else EvolutionRepository(database)
        )

        self.logger = self.logger_manager.get_logger("application")

    # ========================================================
    # INTERNAL HELPERS
    # ========================================================

    def _require_experiment(
        self,
        experiment_id: str,
    ) -> dict[str, Any]:
        """Retrieve an experiment or raise ExperimentNotFoundError."""
        if not isinstance(experiment_id, str) or not experiment_id.strip():
            raise ValueError(
                "experiment_id must be a non-empty string."
            )

        experiment = self.experiments.get_by_id(experiment_id)
        if experiment is None:
            raise ExperimentNotFoundError(
                f"Experiment not found: {experiment_id}"
            )

        return experiment

    def _build_experiment_configuration(
        self,
        generation_method: str,
        configuration: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """
        Merge default experiment settings from ConfigManager with
        method-specific defaults and explicit caller overrides.
        """
        if configuration is not None and not isinstance(configuration, dict):
            raise TypeError(
                "configuration must be a dictionary or None."
            )

        merged: dict[str, Any] = {}

        # 1. Global experiment defaults (config/experiments.json -> experiments.defaults)
        global_defaults = self.config.get("experiments.defaults", {})
        if isinstance(global_defaults, dict):
            merged.update(deepcopy(global_defaults))

        # 2. Method-specific defaults (e.g., experiments.speculative)
        method_defaults = self.config.get(
            f"experiments.{generation_method}", {}
        )
        if isinstance(method_defaults, dict):
            merged.update(deepcopy(method_defaults))

        # 3. Runtime overrides
        if configuration:
            merged.update(deepcopy(configuration))

        return merged

    def _resolve_random_seed(
        self,
        random_seed: Optional[int],
    ) -> Optional[int]:
        """Resolve explicit seed or fall back to configured default seed."""
        if random_seed is not None:
            if isinstance(random_seed, bool) or not isinstance(random_seed, int):
                raise TypeError(
                    "random_seed must be an integer or None."
                )
            return random_seed

        configured_seed = self.config.get("experiments.default_seed")
        if isinstance(configured_seed, int) and not isinstance(
            configured_seed, bool
        ):
            return configured_seed

        return None

    def _validate_transition(
        self,
        current_status: str,
        target_status: str,
    ) -> None:
        """Ensure a requested experiment status transition is permitted."""
        allowed = self.VALID_TRANSITIONS.get(current_status, set())
        if target_status not in allowed:
            raise InvalidExperimentStateError(
                f"Cannot transition experiment from '{current_status}' "
                f"to '{target_status}'."
            )

    # ========================================================
    # EXPERIMENT CREATION & CONFIGURATION
    # ========================================================

    def create_experiment(
        self,
        name: str,
        generation_method: Optional[str] = None,
        description: Optional[str] = None,
        configuration: Optional[dict[str, Any]] = None,
        random_seed: Optional[int] = None,
    ) -> dict[str, Any]:
        """
        Create and persist a new experiment with merged configuration defaults.
        """
        resolved_method = (
            generation_method
            if generation_method is not None
            else self.config.get(
                "experiments.default_method",
                "speculative",
            )
        )

        merged_config = self._build_experiment_configuration(
            generation_method=resolved_method,
            configuration=configuration,
        )
        resolved_seed = self._resolve_random_seed(random_seed)

        experiment = self.experiments.create(
            name=name,
            generation_method=resolved_method,
            description=description,
            configuration=merged_config,
            random_seed=resolved_seed,
        )

        self.logger_manager.log_experiment(
            experiment_id=experiment["id"],
            event="CREATED",
            details=(
                f"name='{experiment['name']}', "
                f"method='{experiment['generation_method']}', "
                f"seed={experiment['random_seed']}"
            ),
        )

        return experiment

    def update_experiment(
        self,
        experiment_id: str,
        **updates: Any,
    ) -> dict[str, Any]:
        """
        Update metadata or configuration of a non-running experiment.
        """
        experiment = self._require_experiment(experiment_id)

        if experiment["status"] == "running":
            raise InvalidExperimentStateError(
                "Cannot modify an experiment while it is running."
            )

        updated = self.experiments.update(
            experiment_id,
            **updates,
        )

        if updated is None:
            raise ExperimentNotFoundError(
                f"Experiment not found: {experiment_id}"
            )

        self.logger_manager.log_experiment(
            experiment_id=experiment_id,
            event="UPDATED",
            details=f"fields={sorted(updates.keys())}",
        )

        return updated

    # ========================================================
    # RETRIEVAL & LISTING
    # ========================================================

    def get_experiment(
        self,
        experiment_id: str,
    ) -> dict[str, Any]:
        """Retrieve an experiment by ID or raise ExperimentNotFoundError."""
        return self._require_experiment(experiment_id)

    def list_experiments(
        self,
        status: Optional[str] = None,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """List experiments, optionally filtered by status or paginated."""
        if status is not None:
            experiments = self.experiments.get_by_status(status)
            if offset:
                experiments = experiments[offset:]
            if limit is not None:
                if limit <= 0:
                    raise ValueError("limit must be positive.")
                experiments = experiments[:limit]
            return experiments

        return self.experiments.get_all(
            limit=limit,
            offset=offset,
        )

    # ========================================================
    # LIFECYCLE MANAGEMENT
    # ========================================================

    def start_experiment(
        self,
        experiment_id: str,
    ) -> dict[str, Any]:
        """Transition an experiment into the 'running' state."""
        experiment = self._require_experiment(experiment_id)
        self._validate_transition(experiment["status"], "running")

        started = self.experiments.start(experiment_id)
        if started is None:
            raise ExperimentNotFoundError(
                f"Experiment not found: {experiment_id}"
            )

        self.logger_manager.log_experiment(
            experiment_id=experiment_id,
            event="STARTED",
            details=f"method='{started['generation_method']}'",
        )

        return started

    def complete_experiment(
        self,
        experiment_id: str,
    ) -> dict[str, Any]:
        """Transition a running experiment into the 'completed' state."""
        experiment = self._require_experiment(experiment_id)
        self._validate_transition(experiment["status"], "completed")

        completed = self.experiments.complete(experiment_id)
        if completed is None:
            raise ExperimentNotFoundError(
                f"Experiment not found: {experiment_id}"
            )

        self.logger_manager.log_experiment(
            experiment_id=experiment_id,
            event="COMPLETED",
            details=f"completed_at='{completed['completed_at']}'",
        )

        return completed

    def fail_experiment(
        self,
        experiment_id: str,
        reason: str = "",
    ) -> dict[str, Any]:
        """Transition a running experiment into the 'failed' state."""
        experiment = self._require_experiment(experiment_id)
        self._validate_transition(experiment["status"], "failed")

        failed = self.experiments.fail(experiment_id)
        if failed is None:
            raise ExperimentNotFoundError(
                f"Experiment not found: {experiment_id}"
            )

        self.logger_manager.log_experiment(
            experiment_id=experiment_id,
            event="FAILED",
            details=reason or "Execution failed.",
        )

        return failed

    def cancel_experiment(
        self,
        experiment_id: str,
        reason: str = "",
    ) -> dict[str, Any]:
        """Transition a pending or running experiment into 'cancelled'."""
        experiment = self._require_experiment(experiment_id)
        self._validate_transition(experiment["status"], "cancelled")

        cancelled = self.experiments.update_status(
            experiment_id,
            "cancelled",
        )
        if cancelled is None:
            raise ExperimentNotFoundError(
                f"Experiment not found: {experiment_id}"
            )

        self.logger_manager.log_experiment(
            experiment_id=experiment_id,
            event="CANCELLED",
            details=reason or "Experiment cancelled.",
        )

        return cancelled

    def reset_experiment(
        self,
        experiment_id: str,
    ) -> dict[str, Any]:
        """Reset a failed or cancelled experiment back to 'pending'."""
        experiment = self._require_experiment(experiment_id)
        self._validate_transition(experiment["status"], "pending")

        reset = self.experiments.update_status(
            experiment_id,
            "pending",
        )
        if reset is None:
            raise ExperimentNotFoundError(
                f"Experiment not found: {experiment_id}"
            )

        self.logger_manager.log_experiment(
            experiment_id=experiment_id,
            event="RESET",
            details="Status reset to pending.",
        )

        return reset

    @contextmanager
    def run_experiment(
        self,
        experiment_id: str,
        require_ollama: bool = False,
        model: Optional[str] = None,
    ) -> Iterator[dict[str, Any]]:
        """
        Context manager for executing an experiment safely.

        Automatically:
            1. Optionally verifies Ollama server and model availability.
            2. Marks the experiment as 'running'.
            3. Measures total execution duration via LoggingManager.
            4. Marks the experiment as 'completed' on clean exit.
            5. Marks the experiment as 'failed' and re-raises on error.
        """
        if require_ollama:
            self.verify_runtime(model=model)

        experiment = self.start_experiment(experiment_id)

        try:
            with self.logger_manager.track_execution(
                operation=f"experiment:{experiment_id}",
                logger_name="experiments",
            ):
                yield experiment

        except Exception as exc:
            self.fail_experiment(
                experiment_id,
                reason=f"{type(exc).__name__}: {exc}",
            )
            raise

        else:
            self.complete_experiment(experiment_id)

    # ========================================================
    # RUNTIME & INFRASTRUCTURE VERIFICATION
    # ========================================================

    def verify_runtime(
        self,
        model: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Verify local Ollama server connectivity and model availability.

        Raises:
            ExperimentManagerError: If OllamaClient is not configured.
            OllamaConnectionError: If Ollama server is unreachable.
            OllamaModelError: If requested model is not installed.
        """
        if self.ollama_client is None:
            raise ExperimentManagerError(
                "OllamaClient is not configured on ExperimentManager."
            )

        target_model = model or self.ollama_client.model

        self.ollama_client.require_connection()
        self.ollama_client.require_model(target_model)

        self.logger.info(
            "Runtime verified | HOST=%s | MODEL=%s",
            self.ollama_client.host,
            target_model,
        )

        return {
            "ollama_host": self.ollama_client.host,
            "model": target_model,
            "available": True,
        }

    # ========================================================
    # REPORTING & DELETION
    # ========================================================

    def get_experiment_summary(
        self,
        experiment_id: str,
    ) -> dict[str, Any]:
        """
        Aggregate cross-repository counts and status metrics for an experiment.
        """
        experiment = self._require_experiment(experiment_id)

        parameter_count = self.parameters.count(
            experiment_id=experiment_id
        )
        total_scenarios = self.scenarios.count(
            experiment_id=experiment_id
        )
        validated_scenarios = self.scenarios.count(
            experiment_id=experiment_id,
            status="validated",
        )
        draft_scenarios = self.scenarios.count(
            experiment_id=experiment_id,
            status="draft",
        )
        rejected_scenarios = self.scenarios.count(
            experiment_id=experiment_id,
            status="rejected",
        )
        generation_count = self.evolution.count_generations(
            experiment_id=experiment_id
        )
        latest_generation = self.evolution.get_latest_generation(
            experiment_id=experiment_id
        )

        return {
            "experiment": experiment,
            "counts": {
                "parameter_sets": parameter_count,
                "scenarios_total": total_scenarios,
                "scenarios_validated": validated_scenarios,
                "scenarios_draft": draft_scenarios,
                "scenarios_rejected": rejected_scenarios,
                "evolutionary_generations": generation_count,
            },
            "latest_generation": latest_generation,
        }

    def delete_experiment(
        self,
        experiment_id: str,
        force: bool = False,
    ) -> bool:
        """
        Delete an experiment.

        Running experiments cannot be deleted unless force=True.
        Associated parameter sets, scenarios, and generations cascade
        automatically via SQLite foreign keys.
        """
        experiment = self._require_experiment(experiment_id)

        if experiment["status"] == "running" and not force:
            raise InvalidExperimentStateError(
                "Cannot delete a running experiment without force=True."
            )

        deleted = self.experiments.delete(experiment_id)

        if deleted:
            self.logger_manager.log_experiment(
                experiment_id=experiment_id,
                event="DELETED",
                details=f"force={force}",
            )

        return deleted
