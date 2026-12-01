"""
OASIOS — Execution Manager
============================================================

Coordinates the execution of speculative, evidence-based, and genetic
experiments:

    for each scenario:
        parameter generation -> parameter persistence (and signal provenance)
        -> scenario generation, validation, correction and persistence

Responsibilities:
- Run the generation workflow inside ``ExperimentManager.run_experiment``
      so lifecycle state (running / completed / failed) stays consistent.
- Derive one reproducible seed per scenario from the experiment seed.
- Record per-parameter-set provenance (generator, version, seed, index,
      and influencing signals for evidence-based runs, or evolutionary
      metrics for genetic runs).
- Propagate evidence signal provenance from parameter sets to scenarios.
- Keep going when a scenario is rejected by validation (a rejected
      scenario is a result, not a failure) and abort when Ollama or the
      generators fail repeatedly.
- Cancel the experiment cleanly on Ctrl-C, keeping completed work.

Architectural boundaries:
- Experiment lifecycle rules stay in ExperimentManager.
- Parameter generation and evolution stay in ``parameter_engine/`` and
      ``genetic_algorithm/``.
- Scenario generation, validation and correction stay in
      ``scenario_engine/`` and ``validation/``.
- All SQL stays in repositories.

Limitations:
- Supports ``speculative``, ``evidence_based``, and ``genetic`` generation
      methods.
- A failure after a parameter set is stored (for example an Ollama error)
      leaves that parameter set without a scenario.
- Re-running a failed or cancelled experiment does not skip finished work;
      use ``start_index`` to continue after the last completed scenario.
"""

from __future__ import annotations

import copy
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from core.experiment_manager import ExperimentManager
from database.repositories.signal_repository import SignalRepository
from genetic_algorithm.evolution_manager import EvolutionManager, EvolutionRunResult
from parameter_engine.evidence_generator import EvidenceParameterGenerator
from parameter_engine.genetic_generator import GeneticParameterGenerator
from parameter_engine.speculative_generator import SpeculativeParameterGenerator
from scenario_engine.provenance_manager import ProvenanceManager
from scenario_engine.scenario_generator import (
    ScenarioGenerationError,
    ScenarioGenerator,
)

SUPPORTED_METHODS = ("speculative", "evidence_based", "genetic")

OUTCOME_VALIDATED = "validated"
OUTCOME_REJECTED = "rejected"
OUTCOME_ERROR = "error"


class ExecutionManagerError(Exception):
    """Raised when an experiment cannot be executed."""


class ExecutionAbortedError(ExecutionManagerError):
    """
    Raised when execution stops after repeated consecutive errors.

    Attributes:
        results: Per-scenario results completed before the abort.
    """

    def __init__(self, message: str, results: list["ScenarioRunResult"]) -> None:
        super().__init__(message)
        self.results = list(results)


@dataclass
class ScenarioRunResult:
    """Outcome of one scenario within an experiment run."""

    index: int
    seed: Optional[int]
    outcome: str
    duration_seconds: float
    parameter_set_id: Optional[str] = None
    scenario_id: Optional[str] = None
    error: Optional[str] = None


@dataclass
class ExecutionResult:
    """Outcome of a complete experiment run."""

    experiment_id: str
    requested: int
    results: list[ScenarioRunResult] = field(default_factory=list)
    experiment_summary: Optional[dict[str, Any]] = None

    @property
    def validated(self) -> int:
        return sum(1 for r in self.results if r.outcome == OUTCOME_VALIDATED)

    @property
    def rejected(self) -> int:
        return sum(1 for r in self.results if r.outcome == OUTCOME_REJECTED)

    @property
    def errors(self) -> int:
        return sum(1 for r in self.results if r.outcome == OUTCOME_ERROR)

    @property
    def total_duration_seconds(self) -> float:
        return round(sum(r.duration_seconds for r in self.results), 3)


class ExecutionManager:
    """Runs speculative, evidence-based, and genetic experiments through the full workflow."""

    def __init__(
        self,
        experiment_manager: ExperimentManager,
        parameter_generator: Optional[Any] = None,
        scenario_generator: Optional[ScenarioGenerator] = None,
        signal_repository: Optional[SignalRepository] = None,
        evolution_manager: Optional[EvolutionManager] = None,
    ) -> None:
        if not isinstance(experiment_manager, ExperimentManager):
            raise TypeError("experiment_manager must be an ExperimentManager.")

        self.experiment_manager = experiment_manager
        self.config = experiment_manager.config
        self.logger_manager = experiment_manager.logger_manager
        self.logger = self.logger_manager.get_logger("application")
        self.signal_repository = (
            signal_repository
            if signal_repository is not None
            else SignalRepository(experiment_manager.database)
        )
        self.evolution_manager = evolution_manager

        self._injected_parameter_generator = parameter_generator
        self.parameter_generator = parameter_generator
        self.scenario_generator = (
            scenario_generator
            if scenario_generator is not None
            else ScenarioGenerator(
                database=experiment_manager.database,
                config=self.config,
                logger_manager=self.logger_manager,
                ollama_client=experiment_manager.ollama_client,
                scenario_repository=experiment_manager.scenarios,
            )
        )

    # ------------------------------------------------------------------

    @staticmethod
    def _check_int(name: str, value: Any, minimum: int) -> None:
        if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
            raise ValueError(f"{name} must be an integer >= {minimum}.")

    @staticmethod
    def _to_float(value: Any, default: float) -> float:
        if isinstance(value, bool) or value is None:
            return default
        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    def _get_evolution_manager(self) -> EvolutionManager:
        if self.evolution_manager is None:
            self.evolution_manager = EvolutionManager(
                config=self.config,
                logger_manager=self.logger_manager,
            )
        return self.evolution_manager

    def _resolve_parameter_generator(
        self,
        generation_method: str,
        genetic_options: Optional[dict[str, Any]] = None,
    ) -> Any:
        if self._injected_parameter_generator is not None:
            return self._injected_parameter_generator

        if generation_method == "evidence_based":
            return EvidenceParameterGenerator(
                signal_repository=self.signal_repository,
                parameter_repository=self.experiment_manager.parameters,
                config=self.config,
                logger_manager=self.logger_manager,
            )

        if generation_method == "genetic":
            opts = genetic_options or {}
            gen_kwargs: dict[str, Any] = {
                "config": self.config,
                "logger_manager": self.logger_manager,
                "parameter_repository": self.experiment_manager.parameters,
            }
            if opts.get("mutation_rate") is not None:
                gen_kwargs["mutation_rate"] = opts["mutation_rate"]
            if opts.get("crossover_rate") is not None:
                gen_kwargs["crossover_rate"] = opts["crossover_rate"]
            if opts.get("elite_count") is not None:
                gen_kwargs["tournament_size"] = max(2, int(opts["elite_count"]) + 1)
            return GeneticParameterGenerator(**gen_kwargs)

        return SpeculativeParameterGenerator(
            config=self.config,
            logger_manager=self.logger_manager,
            parameter_repository=self.experiment_manager.parameters,
        )

    def _prepare_genetic_pool(
        self,
        base_seed: Optional[int],
        scenario_count: int,
        genetic_options: Optional[dict[str, Any]] = None,
    ) -> tuple[list[dict[str, Any]], list[float], dict[str, Any]]:
        opts = genetic_options or {}
        pop_size_raw = opts.get("population_size")
        generations_raw = opts.get("generations")

        population_size = (
            int(pop_size_raw)
            if pop_size_raw is not None
            else max(6, scenario_count * 2)
        )
        generations = (
            int(generations_raw)
            if generations_raw is not None
            else 3
        )

        self._check_int("population_size", population_size, 1)
        self._check_int("generations", generations, 1)

        evo_kwargs: dict[str, Any] = {}
        if opts.get("elite_count") is not None:
            evo_kwargs["elite_count"] = int(opts["elite_count"])

        evo_mgr = self._get_evolution_manager()
        if evo_kwargs:
            original_elites = evo_mgr.elite_count
            evo_mgr.elite_count = evo_kwargs["elite_count"]
            try:
                evo_result: EvolutionRunResult = evo_mgr.run_evolution(
                    population_size=population_size,
                    generations=generations,
                    seed=base_seed,
                )
            finally:
                evo_mgr.elite_count = original_elites
        else:
            evo_result = evo_mgr.run_evolution(
                population_size=population_size,
                generations=generations,
                seed=base_seed,
            )

        ranked_pairs = sorted(
            zip(evo_result.final_population, evo_result.final_fitness_scores),
            key=lambda pair: float(pair[1]),
            reverse=True,
        )
        ranked_population = [copy.deepcopy(ind) for ind, _ in ranked_pairs]
        ranked_scores = [float(score) for _, score in ranked_pairs]

        evo_meta: dict[str, Any] = {
            "evolution_generations": len(evo_result.generations),
            "population_size": population_size,
            "best_fitness": evo_result.best_fitness,
            "top_fitness_scores": ranked_scores[: min(len(ranked_scores), max(1, scenario_count))],
        }
        return ranked_population, ranked_scores, evo_meta

    def _link_evidence_signals(
        self,
        parameter_set_id: str,
        generator: Any,
    ) -> list[str]:
        selected = getattr(generator, "_last_selected_signals", None) or []
        signal_ids: list[str] = []

        for sig in selected:
            if not isinstance(sig, dict):
                continue
            sig_id = sig.get("id")
            if not sig_id:
                continue
            sid = str(sig_id)
            signal_ids.append(sid)

            rel = self._to_float(sig.get("relevance_score"), 0.5)
            conf = self._to_float(sig.get("confidence_score"), 0.7)
            weight = round(max(0.05, min(1.0, rel * max(0.1, conf))), 4)

            self.experiment_manager.parameters.add_signal(
                parameter_set_id=parameter_set_id,
                signal_id=sid,
                influence_description=(
                    f"Evidence signal ({sig.get('classification') or 'general'}) "
                    f"applied during {type(generator).__name__}"
                ),
                influence_weight=weight,
            )

        return signal_ids

    def _propagate_scenario_signals(
        self,
        scenario_id: str,
        parameter_set_id: str,
    ) -> int:
        scenarios_repo = self.experiment_manager.scenarios
        if hasattr(scenarios_repo, "link_signals_from_parameter_set"):
            return scenarios_repo.link_signals_from_parameter_set(
                scenario_id=scenario_id,
                parameter_set_id=parameter_set_id,
            )

        linked = 0
        for row in self.experiment_manager.parameters.get_signals(parameter_set_id):
            sid = row.get("signal_id") or row.get("id")
            if not sid:
                continue
            desc = row.get("influence_description")
            weight = row.get("influence_weight")
            rel_desc = (
                f"{desc} (weight={weight})"
                if desc and weight is not None
                else (desc or f"Influenced parameter set {parameter_set_id}")
            )
            scenarios_repo.add_signal(
                scenario_id=scenario_id,
                signal_id=str(sid),
                relationship_description=rel_desc,
            )
            linked += 1
        return linked

    def _run_one(
        self,
        experiment_id: str,
        generation_method: str,
        parameter_generator: Any,
        index: int,
        base_seed: Optional[int],
        max_correction_attempts: Optional[int],
        evidence_options: Optional[dict[str, Any]] = None,
        genetic_pool: Optional[tuple[list[dict[str, Any]], list[float], dict[str, Any]]] = None,
    ) -> ScenarioRunResult:
        seed = base_seed + index if base_seed is not None else None
        started = time.perf_counter()

        parameter_set_id: Optional[str] = None
        scenario_id: Optional[str] = None
        error: Optional[str] = None
        outcome = OUTCOME_VALIDATED

        gen_kwargs: dict[str, Any] = {}
        if generation_method == "evidence_based" and evidence_options:
            gen_kwargs = {
                k: v for k, v in evidence_options.items() if v is not None
            }
        elif generation_method == "genetic" and genetic_pool is not None:
            ranked_pop, ranked_scores, _ = genetic_pool
            gen_kwargs = {
                "population": ranked_pop,
                "fitness_scores": ranked_scores,
            }

        try:
            parameters = parameter_generator.generate_parameters(
                random_seed=seed,
                **gen_kwargs,
            )
            extra_meta: dict[str, Any] = {"index": index}
            if generation_method == "evidence_based":
                selected = getattr(parameter_generator, "_last_selected_signals", None) or []
                extra_meta["influencing_signal_ids"] = [
                    str(s["id"]) for s in selected if isinstance(s, dict) and s.get("id")
                ]
                extra_meta["signal_count"] = len(extra_meta["influencing_signal_ids"])
            elif generation_method == "genetic" and genetic_pool is not None:
                ranked_pop, ranked_scores, evo_meta = genetic_pool
                extra_meta.update(evo_meta)
                if ranked_scores:
                    extra_meta["candidate_fitness_score"] = ranked_scores[
                        min(index, len(ranked_scores) - 1)
                    ]

            provenance = ProvenanceManager.build_metadata(
                generator_class=type(parameter_generator).__name__,
                generator_version=str(
                    getattr(parameter_generator, "GENERATOR_VERSION", "unknown")
                ),
                random_seed=seed,
                extra=extra_meta,
            )
            parameter_set = self.experiment_manager.parameters.create(
                experiment_id=experiment_id,
                generation_method=generation_method,
                parameters=parameters,
                generation_metadata=provenance,
                random_seed=seed,
            )
            created_id = parameter_set.get("id")
            if not isinstance(created_id, str) or not created_id:
                raise ExecutionManagerError("Created parameter set missing string 'id'.")
            parameter_set_id = created_id

            if generation_method == "evidence_based":
                self._link_evidence_signals(parameter_set_id, parameter_generator)

            record = self.scenario_generator.generate_scenario_from_parameters(
                parameters=parameters,
                experiment_id=experiment_id,
                parameter_set_id=parameter_set_id,
                random_seed=seed,
                max_correction_attempts=max_correction_attempts,
            )
            scenario_id = record["id"]

            if generation_method == "evidence_based" and scenario_id:
                self._propagate_scenario_signals(
                    scenario_id=scenario_id,
                    parameter_set_id=parameter_set_id,
                )

        except ScenarioGenerationError as exc:
            outcome = OUTCOME_REJECTED
            scenario_id = exc.scenario_id
            error = "; ".join(exc.validation_errors[:3]) or str(exc)

        except Exception as exc:  # noqa: BLE001 - recorded, loop decides
            outcome = OUTCOME_ERROR
            error = f"{type(exc).__name__}: {exc}"

        result = ScenarioRunResult(
            index=index,
            seed=seed,
            outcome=outcome,
            duration_seconds=round(time.perf_counter() - started, 3),
            parameter_set_id=parameter_set_id,
            scenario_id=scenario_id,
            error=error,
        )

        self.logger_manager.log_experiment(
            experiment_id=experiment_id,
            event=f"SCENARIO_{outcome.upper()}",
            details=(
                f"method={generation_method} index={index} seed={seed} "
                f"duration={result.duration_seconds}s "
                f"scenario={scenario_id}"
                + (f" error={error}" if error else "")
            ),
        )

        return result

    def _start_cold_if_configured(self) -> None:
        """
        Unload the model once before the first scenario when the client is
        configured with ``keep_alive=0``, so the first request is not warm.
        """
        client = self.experiment_manager.ollama_client
        ensure_cold_start = getattr(client, "ensure_cold_start", None)

        if not callable(ensure_cold_start):
            return

        try:
            ensure_cold_start()
        except Exception as exc:  # noqa: BLE001 - reproducibility, not correctness
            self.logger.warning(
                "Could not unload the model before the run; the first "
                "scenario may not be reproducible: %s",
                exc,
            )

    def _cancel_if_active(self, experiment_id: str, reason: str) -> None:
        """Cancel after an interrupt without masking the interrupt itself."""
        try:
            status = self.experiment_manager.get_experiment(experiment_id)["status"]
            if status in ("pending", "running"):
                self.experiment_manager.cancel_experiment(experiment_id, reason=reason)
        except Exception as exc:  # noqa: BLE001
            self.logger.error("Could not cancel experiment %s: %s", experiment_id, exc)

    # ------------------------------------------------------------------

    def run_experiment(
        self,
        experiment_id: str,
        scenario_count: int,
        *,
        start_index: int = 0,
        require_ollama: bool = True,
        model: Optional[str] = None,
        max_correction_attempts: Optional[int] = None,
        max_consecutive_errors: int = 3,
        classification: Optional[str] = None,
        source_name: Optional[str] = None,
        min_relevance: Optional[float] = None,
        max_signals: Optional[int] = None,
        evidence_weight: Optional[float] = None,
        population_size: Optional[int] = None,
        generations: Optional[int] = None,
        elite_count: Optional[int] = None,
        mutation_rate: Optional[float] = None,
        crossover_rate: Optional[float] = None,
        on_result: Optional[Callable[[ScenarioRunResult], None]] = None,
        on_start: Optional[Callable[[int, Optional[int]], None]] = None,
    ) -> ExecutionResult:
        """
        Generate, validate and persist ``scenario_count`` scenarios for a
        ``speculative``, ``evidence_based``, or ``genetic`` experiment.
        """
        self._check_int("scenario_count", scenario_count, 1)
        self._check_int("start_index", start_index, 0)
        self._check_int("max_consecutive_errors", max_consecutive_errors, 1)

        client_model = getattr(self.experiment_manager.ollama_client, "model", None)
        if model is not None and model != client_model:
            raise ExecutionManagerError(
                f"Requested model '{model}' differs from the Ollama client's "
                f"model '{client_model}'. Generation always uses the client's "
                f"model, so configure the client with that model instead."
            )

        experiment = self.experiment_manager.get_experiment(experiment_id)
        generation_method = experiment["generation_method"]
        if generation_method not in SUPPORTED_METHODS:
            raise ExecutionManagerError(
                f"Unsupported generation method '{generation_method}'; "
                f"supported methods: {', '.join(SUPPORTED_METHODS)}."
            )

        genetic_options = {
            "population_size": population_size,
            "generations": generations,
            "elite_count": elite_count,
            "mutation_rate": mutation_rate,
            "crossover_rate": crossover_rate,
        }

        parameter_generator = self._resolve_parameter_generator(
            generation_method,
            genetic_options=genetic_options,
        )
        self.parameter_generator = parameter_generator

        evidence_options = {
            "classification": classification,
            "source_name": source_name,
            "min_relevance": min_relevance,
            "max_signals": max_signals,
            "evidence_weight": evidence_weight,
        }

        base_seed = experiment["random_seed"]
        genetic_pool: Optional[tuple[list[dict[str, Any]], list[float], dict[str, Any]]] = None
        if generation_method == "genetic" and self._injected_parameter_generator is None:
            genetic_pool = self._prepare_genetic_pool(
                base_seed=base_seed,
                scenario_count=scenario_count,
                genetic_options=genetic_options,
            )

        results: list[ScenarioRunResult] = []

        try:
            with self.experiment_manager.run_experiment(
                experiment_id, require_ollama=require_ollama, model=model
            ):
                self._start_cold_if_configured()
                consecutive_errors = 0

                for index in range(start_index, start_index + scenario_count):
                    if on_start is not None:
                        on_start(
                            index,
                            base_seed + index if base_seed is not None else None,
                        )

                    result = self._run_one(
                        experiment_id=experiment_id,
                        generation_method=generation_method,
                        parameter_generator=parameter_generator,
                        index=index,
                        base_seed=base_seed,
                        max_correction_attempts=max_correction_attempts,
                        evidence_options=evidence_options,
                        genetic_pool=genetic_pool,
                    )
                    results.append(result)

                    if on_result is not None:
                        on_result(result)

                    consecutive_errors = (
                        consecutive_errors + 1
                        if result.outcome == OUTCOME_ERROR
                        else 0
                    )
                    if consecutive_errors >= max_consecutive_errors:
                        raise ExecutionAbortedError(
                            f"Execution aborted after {consecutive_errors} "
                            f"consecutive errors. Last error: {result.error}",
                            results,
                        )

        except KeyboardInterrupt:
            self._cancel_if_active(experiment_id, "Interrupted by user.")
            raise

        return ExecutionResult(
            experiment_id=experiment_id,
            requested=scenario_count,
            results=results,
            experiment_summary=self.experiment_manager.get_experiment_summary(
                experiment_id
            ),
        )

    def run_speculative_experiment(
        self,
        experiment_id: str,
        scenario_count: int,
        *,
        start_index: int = 0,
        require_ollama: bool = True,
        model: Optional[str] = None,
        max_correction_attempts: Optional[int] = None,
        max_consecutive_errors: int = 3,
        on_result: Optional[Callable[[ScenarioRunResult], None]] = None,
        on_start: Optional[Callable[[int, Optional[int]], None]] = None,
    ) -> ExecutionResult:
        """Backward-compatible wrapper for running a speculative experiment."""
        experiment = self.experiment_manager.get_experiment(experiment_id)
        if experiment["generation_method"] != "speculative":
            raise ExecutionManagerError(
                f"Only speculative experiments are supported; this experiment "
                f"uses '{experiment['generation_method']}'."
            )

        return self.run_experiment(
            experiment_id=experiment_id,
            scenario_count=scenario_count,
            start_index=start_index,
            require_ollama=require_ollama,
            model=model,
            max_correction_attempts=max_correction_attempts,
            max_consecutive_errors=max_consecutive_errors,
            on_result=on_result,
            on_start=on_start,
        )