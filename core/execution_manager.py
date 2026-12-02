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
        self, base_seed: Optional[int], scenario_count: int,
        genetic_options: Optional[dict[str, Any]] = None, experiment_id: Optional[str] = None,
    ) -> tuple[list[dict[str, Any]], list[float], dict[str, Any]]:
        opts = genetic_options or {}
        pop_size = int(opts["population_size"]) if opts.get("population_size") is not None else max(6, scenario_count * 2)
        generations = int(opts["generations"]) if opts.get("generations") is not None else 3
        self._check_int("population_size", pop_size, 1)
        self._check_int("generations", generations, 1)
        evo_mgr = self._get_evolution_manager()
        elite = int(opts["elite_count"]) if opts.get("elite_count") is not None else None
        orig_elite = evo_mgr.elite_count
        if elite is not None:
            evo_mgr.elite_count = elite
        try:
            evo_res = evo_mgr.run_evolution(population_size=pop_size, generations=generations, seed=base_seed)
        finally:
            evo_mgr.elite_count = orig_elite
        ranked = sorted(zip(evo_res.final_population, evo_res.final_fitness_scores), key=lambda x: float(x[1]), reverse=True)
        pop = [copy.deepcopy(ind) for ind, _ in ranked]
        scores = [float(sc) for _, sc in ranked]
        gen_ids, ind_cnt = [], 0
        if experiment_id is not None:
            evo_repo, param_repo = self.experiment_manager.evolution, self.experiment_manager.parameters
            cfg = {"population_size": pop_size, "generations": generations, "seed": base_seed} | ({"elite_count": elite} if elite is not None else {})
            for idx, g in enumerate(evo_res.generations):
                g_num = getattr(g, "generation_index", idx)
                g_pop = list(getattr(g, "population", []))
                g_sc = [float(v) for v in getattr(g, "fitness_scores", [])]
                gen_rec = evo_repo.create_generation(
                    experiment_id=experiment_id, generation_number=g_num, population_size=len(g_pop) or pop_size,
                    configuration=cfg, statistics={"best_fitness": float(getattr(g, "best_fitness", max(g_sc, default=0.0))), "mean_fitness": float(getattr(g, "mean_fitness", 0.0))},
                )
                gen_ids.append(gen_rec["id"])
                order = sorted(range(len(g_pop)), key=lambda i: g_sc[i] if i < len(g_sc) else 0.0, reverse=True)
                ranks = {orig: pos + 1 for pos, orig in enumerate(order)}
                for i, ind in enumerate(g_pop):
                    sc_val = g_sc[i] if i < len(g_sc) else 0.0
                    p_rec = param_repo.create(
                        experiment_id=experiment_id, generation_method="genetic", parameters=copy.deepcopy(ind),
                        generation_metadata={"stage": "evolution_population", "generation_number": g_num, "individual_index": i, "fitness_score": sc_val},
                        random_seed=base_seed,
                    )
                    evo_repo.create_individual(generation_id=gen_rec["id"], parameter_set_id=p_rec["id"], fitness={"score": sc_val}, rank=ranks.get(i))
                    ind_cnt += 1
        meta = {"evolution_generations": len(evo_res.generations), "population_size": pop_size, "best_fitness": evo_res.best_fitness, "top_fitness_scores": scores[: min(len(scores), max(1, scenario_count))], "persisted_generation_ids": gen_ids, "persisted_individual_count": ind_cnt}
        return pop, scores, meta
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
        results: list[ScenarioRunResult] = []

        try:
            with self.experiment_manager.run_experiment(
                experiment_id, require_ollama=require_ollama, model=model
            ):
                self._start_cold_if_configured()
                genetic_pool: Optional[tuple[list[dict[str, Any]], list[float], dict[str, Any]]] = None
                if generation_method == "genetic" and self._injected_parameter_generator is None:
                    genetic_pool = self._prepare_genetic_pool(
                        base_seed=base_seed,
                        scenario_count=scenario_count,
                        genetic_options=genetic_options,
                        experiment_id=experiment_id,
                    )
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

    def _run_one(
        self, *, experiment_id: str, generation_method: str, parameter_generator: Any,
        index: int, base_seed: Optional[int], max_correction_attempts: Optional[int],
        evidence_options: dict[str, Any],
        genetic_pool: Optional[tuple[list[dict[str, Any]], list[float], dict[str, Any]]],
    ) -> ScenarioRunResult:
        started = time.monotonic()
        seed = base_seed + index if base_seed is not None else None
        param_set_id: Optional[str] = None
        try:
            if generation_method == "genetic" and genetic_pool is not None:
                pop, scores, pool_meta = genetic_pool
                cand_idx = index % len(pop) if pop else 0
                evolved_params = parameter_generator.generate_parameters(
                    random_seed=seed, population=copy.deepcopy(pop), fitness_scores=scores,
                )
                meta = {
                    **pool_meta,
                    "generator_class": type(parameter_generator).__name__,
                    "scenario_index": index,
                    "candidate_fitness_score": scores[cand_idx] if cand_idx < len(scores) else 0.0,
                }
                param_record = self.experiment_manager.parameters.create(
                    experiment_id=experiment_id, generation_method="genetic",
                    parameters=evolved_params, generation_metadata=meta, random_seed=seed,
                )
            else:
                gen_kwargs: dict[str, Any] = {
                    "experiment_id": experiment_id, "random_seed": seed, "scenario_index": index,
                }
                if generation_method == "evidence_based":
                    gen_kwargs.update({k: v for k, v in evidence_options.items() if v is not None})
                param_record = parameter_generator.generate_parameters(**gen_kwargs)
            param_set_id = param_record["id"] if isinstance(param_record, dict) else getattr(param_record, "id", None)
            if param_set_id is None:
                raise ExecutionManagerError("Parameter generator did not return a persisted parameter set id.")
            if generation_method == "evidence_based":
                ProvenanceManager(
                    signal_repository=self.signal_repository,
                    parameter_repository=self.experiment_manager.parameters,
                    scenario_repository=self.experiment_manager.scenarios,
                ).propagate_from_parameter_set(param_set_id)
            params = param_record.get("parameters") if isinstance(param_record, dict) else getattr(param_record, "parameters", param_record)
            scen_kwargs: dict[str, Any] = {
                "parameters": params, "experiment_id": experiment_id,
                "parameter_set_id": param_set_id, "random_seed": seed,
            }
            if max_correction_attempts is not None:
                scen_kwargs["max_correction_attempts"] = max_correction_attempts
            scen_record = self.scenario_generator.generate_scenario_from_parameters(**scen_kwargs)
            scen_id = scen_record["id"] if isinstance(scen_record, dict) else getattr(scen_record, "id", None)
            status = (scen_record.get("validation_status") or scen_record.get("status") or "") if isinstance(scen_record, dict) else ""
            outcome = OUTCOME_REJECTED if str(status).lower() == "rejected" else OUTCOME_VALIDATED
            return ScenarioRunResult(
                index=index, seed=seed, outcome=outcome,
                duration_seconds=round(time.monotonic() - started, 4),
                parameter_set_id=param_set_id, scenario_id=scen_id,
            )
        except ScenarioGenerationError as exc:
            return ScenarioRunResult(
                index=index, seed=seed, outcome=OUTCOME_REJECTED,
                duration_seconds=round(time.monotonic() - started, 4),
                parameter_set_id=param_set_id, scenario_id=getattr(exc, "scenario_id", None), error=str(exc),
            )
        except Exception as exc:  # noqa: BLE001
            return ScenarioRunResult(
                index=index, seed=seed, outcome=OUTCOME_ERROR,
                duration_seconds=round(time.monotonic() - started, 4),
                parameter_set_id=param_set_id, error=str(exc),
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
