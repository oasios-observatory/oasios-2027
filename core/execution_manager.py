"""Execution manager for running OASIOS scenario generation experiments."""

from __future__ import annotations

import copy
import inspect
import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from core.experiment_manager import ExperimentManager
from core.resource_manager import ResourceManager
from genetic_algorithm.evolution_manager import EvolutionManager
from parameter_engine.evidence_generator import EvidenceParameterGenerator
from parameter_engine.genetic_generator import GeneticParameterGenerator
from parameter_engine.speculative_generator import SpeculativeParameterGenerator
from scenario_engine.provenance_manager import ProvenanceManager
from scenario_engine.scenario_generator import (
    ScenarioGenerationError as EngineScenarioGenerationError,
)
from scenario_engine.scenario_generator import (
    ScenarioGenerator,
)

OUTCOME_VALIDATED = "validated"
OUTCOME_REJECTED = "rejected"
OUTCOME_ERROR = "error"


class ExecutionManagerError(RuntimeError):
    """Raised when experiment execution cannot proceed."""


class ExecutionAbortedError(ExecutionManagerError):
    """Raised when execution aborts after repeated consecutive errors."""

    def __init__(
        self,
        message: str,
        results: Optional[list[ScenarioRunResult]] = None,
    ) -> None:
        super().__init__(message)
        self.results: list[ScenarioRunResult] = list(results or [])


class ScenarioGenerationError(RuntimeError):
    """Raised when scenario generation fails or is rejected."""

    def __init__(self, message: str, scenario_id: Optional[str] = None) -> None:
        super().__init__(message)
        self.scenario_id = scenario_id


@dataclass
class ScenarioRunResult:
    """Result of generating a single scenario candidate."""

    index: int
    seed: Optional[int]
    outcome: str
    duration_seconds: float
    parameter_set_id: Optional[str] = None
    scenario_id: Optional[str] = None
    error: Optional[str] = None


@dataclass
class ExecutionResult:
    """Aggregated result for an experiment execution run."""

    experiment_id: str
    results: list[ScenarioRunResult] = field(default_factory=list)
    total_duration_seconds: float = 0.0
    experiment_summary: dict[str, Any] = field(default_factory=dict)

    @property
    def validated(self) -> int:
        return sum(1 for r in self.results if r.outcome == OUTCOME_VALIDATED)

    @property
    def rejected(self) -> int:
        return sum(1 for r in self.results if r.outcome == OUTCOME_REJECTED)

    @property
    def errors(self) -> int:
        return sum(1 for r in self.results if r.outcome == OUTCOME_ERROR)


class ExecutionManager:
    """Coordinates parameter generation, provenance linking, and scenario creation."""

    def __init__(
        self,
        experiment_manager: ExperimentManager,
        parameter_generator: Any = None,
        signal_repository: Any = None,
        scenario_generator: Any = None,
        evolution_manager: Any = None,
        resource_manager: Optional[ResourceManager] = None,
    ) -> None:
        if not isinstance(experiment_manager, ExperimentManager):
            raise TypeError("experiment_manager must be an ExperimentManager instance.")
        self.experiment_manager = experiment_manager
        self._injected_parameter_generator = parameter_generator
        self.parameter_generator = parameter_generator
        self.signal_repository = signal_repository or getattr(
            experiment_manager, "signals", None
        )
        self.evolution_manager = evolution_manager
        self.resource_manager = resource_manager or ResourceManager()
        self.scenario_generator = (
            scenario_generator or self._resolve_scenario_generator(experiment_manager)
        )

    @staticmethod
    def _resolve_scenario_generator(experiment_manager: Any) -> Any:
        if experiment_manager is None:
            return None

        for attr in ("scenario_generator", "generator", "scenario_engine"):
            obj = getattr(experiment_manager, attr, None)
            if obj is not None and hasattr(obj, "generate_scenario_from_parameters"):
                return obj

        scenarios_obj = getattr(experiment_manager, "scenarios", None)
        if scenarios_obj is not None:
            for attr in ("scenario_generator", "generator", "engine"):
                obj = getattr(scenarios_obj, attr, None)
                if obj is not None and hasattr(
                    obj, "generate_scenario_from_parameters"
                ):
                    return obj

        database = (
            getattr(experiment_manager, "database", None)
            or getattr(experiment_manager, "db", None)
            or getattr(scenarios_obj, "database", None)
        )
        config = getattr(experiment_manager, "config", None)
        logger_manager = getattr(experiment_manager, "logger_manager", None)
        ollama_client = getattr(experiment_manager, "ollama_client", None)
        validation_manager = getattr(experiment_manager, "validation_manager", None)

        if any(
            x is not None
            for x in (database, config, logger_manager, ollama_client, scenarios_obj)
        ):
            return ScenarioGenerator(
                database=database,
                config=config,
                logger_manager=logger_manager,
                ollama_client=ollama_client,
                scenario_repository=scenarios_obj,
                validation_manager=validation_manager,
            )

        return None

    def _resolve_parameter_generator(self, generation_method: str) -> Any:
        if self._injected_parameter_generator is not None:
            return self._injected_parameter_generator

        config = getattr(self.experiment_manager, "config", None)
        logger_manager = getattr(self.experiment_manager, "logger_manager", None)
        param_repo = getattr(self.experiment_manager, "parameters", None)

        if generation_method == "speculative":
            return SpeculativeParameterGenerator(
                config=config,
                logger_manager=logger_manager,
                parameter_repository=param_repo,
            )
        if generation_method == "evidence_based":
            return EvidenceParameterGenerator(
                signal_repository=self.signal_repository,
                parameter_repository=param_repo,
                config=config,
                logger_manager=logger_manager,
            )
        if generation_method == "genetic":
            return GeneticParameterGenerator(
                config=config,
                logger_manager=logger_manager,
                parameter_repository=param_repo,
            )

        raise ExecutionManagerError(
            f"Unsupported generation method: {generation_method!r}"
        )

    @staticmethod
    def _unwrap_parameters(raw_params: Any) -> Any:
        if isinstance(raw_params, str):
            try:
                raw_params = json.loads(raw_params)
            except Exception:
                return raw_params

        if (
            isinstance(raw_params, dict)
            and "parameters" in raw_params
            and isinstance(raw_params["parameters"], dict)
            and "ai_capability_progression" not in raw_params
        ):
            return raw_params["parameters"]

        return raw_params

    def _load_experiment(self, experiment_id: str) -> Any:
        if hasattr(self.experiment_manager, "get_experiment"):
            return self.experiment_manager.get_experiment(experiment_id)

        repo = self.experiment_manager.experiments
        for method_name in ("get_by_id", "find_by_id", "get", "fetch_by_id"):
            fn = getattr(repo, method_name, None)
            if callable(fn):
                record = fn(experiment_id)
                if record is not None:
                    return record

        db = getattr(repo, "db", None) or getattr(repo, "database", None)
        if db is not None and hasattr(db, "fetchone"):
            return db.fetchone(
                "SELECT * FROM experiments WHERE id = ?",
                (experiment_id,),
            )
        return None

    def _link_evidence_signals(
        self,
        parameter_set_id: str,
        selected_signals: list[dict[str, Any]],
    ) -> None:
        param_repo = getattr(self.experiment_manager, "parameters", None)
        if param_repo is None or not hasattr(param_repo, "add_signal"):
            return

        for sig in selected_signals:
            sig_id = sig.get("id")
            if not sig_id:
                continue
            relevance = float(sig.get("relevance_score") or 0.0)
            confidence = float(sig.get("confidence_score") or 0.5)
            weight = round(max(0.0, min(1.0, relevance * confidence)), 4)
            try:
                param_repo.add_signal(
                    parameter_set_id=parameter_set_id,
                    signal_id=str(sig_id),
                    influence_description=f"Signal '{sig.get('title', sig_id)}' shaped parameter generation.",
                    influence_weight=weight,
                )
            except Exception:
                pass

    def _prepare_genetic_pool(
        self,
        *,
        base_seed: Optional[int],
        scenario_count: int,
        genetic_options: Optional[dict[str, Any]] = None,
        experiment_id: Optional[str] = None,
    ) -> tuple[list[dict[str, Any]], list[float], dict[str, Any]]:
        opts = genetic_options or {}
        config = getattr(self.experiment_manager, "config", None)
        logger_manager = getattr(self.experiment_manager, "logger_manager", None)

        pop_size = int(
            opts.get("population_size")
            or (config.get("experiments.genetic.population_size", 10) if config else 10)
        )
        gens = int(
            opts.get("generations")
            or (config.get("experiments.genetic.generations", 3) if config else 3)
        )

        evo_mgr = self.evolution_manager or EvolutionManager(
            config=config,
            logger_manager=logger_manager,
        )
        evo_result = evo_mgr.run_evolution(
            population_size=pop_size,
            generations=gens,
            seed=base_seed,
        )

        persisted_gen_ids: list[str] = []
        persisted_ind_count = 0
        evo_repo = getattr(self.experiment_manager, "evolution", None)
        param_repo = getattr(self.experiment_manager, "parameters", None)

        if (
            experiment_id is not None
            and evo_repo is not None
            and param_repo is not None
        ):
            prev_gen_individual_ids: list[str] = []
            for gen_summary in evo_result.generations:
                gen_row = evo_repo.create_generation(
                    experiment_id=experiment_id,
                    generation_number=gen_summary.generation_index,
                    population_size=len(gen_summary.population),
                    configuration={
                        "population_size": pop_size,
                        "generations": gens,
                        "seed": base_seed,
                    },
                    statistics={
                        "best_fitness": float(gen_summary.best_fitness),
                        "mean_fitness": float(gen_summary.mean_fitness),
                    },
                )
                persisted_gen_ids.append(str(gen_row["id"]))

                ranked_indices = sorted(
                    range(len(gen_summary.population)),
                    key=lambda i: gen_summary.fitness_scores[i],
                    reverse=True,
                )
                ranks = {idx: rank + 1 for rank, idx in enumerate(ranked_indices)}
                parent_pairs = getattr(gen_summary, "parent_indices", [])
                curr_gen_individual_ids: list[str] = []

                for i, ind_params in enumerate(gen_summary.population):
                    score = float(gen_summary.fitness_scores[i])
                    rank = ranks[i]
                    p1_id = None
                    p2_id = None
                    if prev_gen_individual_ids and i < len(parent_pairs):
                        p1_idx, p2_idx = parent_pairs[i]
                        if p1_idx is not None and 0 <= p1_idx < len(
                            prev_gen_individual_ids
                        ):
                            p1_id = prev_gen_individual_ids[p1_idx]
                        if p2_idx is not None and 0 <= p2_idx < len(
                            prev_gen_individual_ids
                        ):
                            p2_id = prev_gen_individual_ids[p2_idx]
                        if p2_id == p1_id:
                            p2_id = None

                    pset_row = param_repo.create(
                        experiment_id=experiment_id,
                        generation_method="genetic",
                        parameters=ind_params,
                        generation_metadata={
                            "stage": "evolution_population",
                            "generation_index": gen_summary.generation_index,
                            "fitness": score,
                            "rank": rank,
                        },
                        random_seed=base_seed,
                    )
                    ind_row = evo_repo.create_individual(
                        generation_id=str(gen_row["id"]),
                        parameter_set_id=str(pset_row["id"]),
                        parent_1_id=p1_id,
                        parent_2_id=p2_id,
                        fitness={"fitness": score},
                        rank=rank,
                    )
                    curr_gen_individual_ids.append(str(ind_row["id"]))
                    persisted_ind_count += 1

                prev_gen_individual_ids = curr_gen_individual_ids

        paired = sorted(
            zip(evo_result.final_population, evo_result.final_fitness_scores),
            key=lambda pair: pair[1],
            reverse=True,
        )
        sorted_pop = [copy.deepcopy(p) for p, _ in paired]
        sorted_scores = [float(s) for _, s in paired]

        pool_meta = {
            "evolution_generations": gens,
            "population_size": pop_size,
            "persisted_generation_ids": persisted_gen_ids,
            "persisted_individual_count": persisted_ind_count,
            "best_fitness": float(evo_result.best_fitness),
            "top_fitness_scores": sorted_scores[: max(1, scenario_count)],
        }
        return sorted_pop, sorted_scores, pool_meta

    @property
    def database(self) -> Any:
        return getattr(self.experiment_manager, "database", None)

    def _can_transact(self) -> bool:
        db = self.database
        if db is None or not hasattr(db, "transaction"):
            return False
        conn = getattr(db, "connection", None)
        if conn is None:
            return False
        return not bool(getattr(conn, "in_transaction", False))

    def _ensure_checkpoints_table(self) -> None:
        db = self.database
        if db is None or not hasattr(db, "execute"):
            return
        try:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS run_checkpoints (
                    experiment_id TEXT NOT NULL,
                    scenario_index INTEGER NOT NULL,
                    seed INTEGER,
                    parameter_set_id TEXT,
                    scenario_id TEXT,
                    status TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    PRIMARY KEY (experiment_id, scenario_index)
                )
                """
            )
        except Exception:
            pass

    def _completed_checkpoint_indices(self, experiment_id: str) -> set[int]:
        db = self.database
        if db is None or not hasattr(db, "fetchall"):
            return set()
        self._ensure_checkpoints_table()
        try:
            rows = db.fetchall(
                """
                SELECT scenario_index FROM run_checkpoints
                WHERE experiment_id = ? AND status IN ('validated', 'rejected')
                """,
                (experiment_id,),
            )
            return {int(r["scenario_index"]) for r in rows}
        except Exception:
            return set()

    def _record_checkpoint(
        self,
        *,
        experiment_id: str,
        index: int,
        seed: Optional[int],
        parameter_set_id: Optional[str],
        scenario_id: Optional[str],
        status: str,
    ) -> None:
        db = self.database
        if db is None or not hasattr(db, "execute"):
            return
        self._ensure_checkpoints_table()
        try:
            db.execute(
                """
                INSERT INTO run_checkpoints (
                    experiment_id, scenario_index, seed, parameter_set_id, scenario_id, status
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(experiment_id, scenario_index) DO UPDATE SET
                    seed = excluded.seed,
                    parameter_set_id = excluded.parameter_set_id,
                    scenario_id = excluded.scenario_id,
                    status = excluded.status,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                """,
                (experiment_id, index, seed, parameter_set_id, scenario_id, status),
            )
        except Exception:
            pass

    def _run_one(
        self,
        *,
        experiment_id: str,
        generation_method: str,
        parameter_generator: Any,
        index: int,
        base_seed: Optional[int],
        max_correction_attempts: Optional[int],
        evidence_options: dict[str, Any],
        genetic_pool: Optional[
            tuple[list[dict[str, Any]], list[float], dict[str, Any]]
        ],
        candidate_pos: int = 0,
        multi_asi_sample: Optional[dict[str, Any]] = None,
    ) -> ScenarioRunResult:
        started = time.monotonic()
        seed = base_seed + index if base_seed is not None else None
        param_set_id: Optional[str] = None

        def _execute_candidate() -> (
            tuple[Optional[str], Optional[str], str, Optional[Exception]]
        ):
            nonlocal param_set_id
            gen_version = getattr(parameter_generator, "VERSION", "0.1.0")
            gen_class = type(parameter_generator).__name__

            if generation_method == "genetic" and genetic_pool is not None:
                pop, scores, pool_meta = genetic_pool
                cand_idx = candidate_pos % len(pop) if pop else 0
                raw_generated = parameter_generator.generate_parameters(
                    random_seed=seed,
                    population=copy.deepcopy(pop),
                    fitness_scores=scores,
                )
                if (
                    isinstance(raw_generated, dict)
                    and "id" in raw_generated
                    and "parameters" in raw_generated
                ):
                    param_record = raw_generated
                else:
                    evolved_params = self._unwrap_parameters(raw_generated)
                    meta = {
                        **pool_meta,
                        "index": index,
                        "random_seed": seed,
                        "generator_class": gen_class,
                        "generator_version": gen_version,
                        "scenario_index": index,
                        "candidate_fitness_score": (
                            scores[cand_idx] if cand_idx < len(scores) else 0.0
                        ),
                    }
                    if multi_asi_sample is not None:
                        evolved_params = dict(evolved_params)
                        evolved_params["multi_asi"] = dict(
                            multi_asi_sample["multi_asi"]
                        )
                        meta["stratum_id"] = multi_asi_sample["stratum_id"]
                    param_record = self.experiment_manager.parameters.create(
                        experiment_id=experiment_id,
                        generation_method="genetic",
                        parameters=evolved_params,
                        generation_metadata=meta,
                        random_seed=seed,
                        schema_version="2.0" if multi_asi_sample is not None else None,
                    )
            else:
                gen_kwargs: dict[str, Any] = {
                    "experiment_id": experiment_id,
                    "random_seed": seed,
                    "scenario_index": index,
                }
                if generation_method == "evidence_based":
                    gen_kwargs.update(
                        {k: v for k, v in evidence_options.items() if v is not None}
                    )
                raw_generated = parameter_generator.generate_parameters(**gen_kwargs)

                if (
                    isinstance(raw_generated, dict)
                    and "id" in raw_generated
                    and "parameters" in raw_generated
                ):
                    param_record = raw_generated
                else:
                    params_dict = self._unwrap_parameters(raw_generated)
                    selected_signals = list(
                        getattr(parameter_generator, "_last_selected_signals", []) or []
                    )
                    meta = {
                        "index": index,
                        "random_seed": seed,
                        "generator_class": gen_class,
                        "generator_version": gen_version,
                    }
                    if generation_method == "evidence_based":
                        meta["influencing_signal_ids"] = [
                            s["id"]
                            for s in selected_signals
                            if isinstance(s, dict) and "id" in s
                        ]
                    if multi_asi_sample is not None:
                        params_dict = dict(params_dict)
                        params_dict["multi_asi"] = dict(multi_asi_sample["multi_asi"])
                        meta["stratum_id"] = multi_asi_sample["stratum_id"]
                    param_record = self.experiment_manager.parameters.create(
                        experiment_id=experiment_id,
                        generation_method=generation_method,
                        parameters=params_dict,
                        generation_metadata=meta,
                        random_seed=seed,
                        schema_version="2.0" if multi_asi_sample is not None else None,
                    )
                    if generation_method == "evidence_based" and selected_signals:
                        self._link_evidence_signals(
                            str(param_record["id"]), selected_signals
                        )

            param_set_id = (
                param_record["id"]
                if isinstance(param_record, dict)
                else getattr(param_record, "id", None)
            )
            if param_set_id is None:
                raise ExecutionManagerError(
                    "Parameter generator did not return a persisted parameter set id."
                )

            scenario_gen = self.scenario_generator or self._resolve_scenario_generator(
                self.experiment_manager
            )
            if scenario_gen is None:
                raise ExecutionManagerError(
                    "No scenario_generator configured on ExecutionManager."
                )

            raw_params = (
                param_record.get("parameters")
                if isinstance(param_record, dict)
                else getattr(param_record, "parameters", param_record)
            )
            params = self._unwrap_parameters(raw_params)
            scen_kwargs: dict[str, Any] = {
                "parameters": params,
                "experiment_id": experiment_id,
                "parameter_set_id": param_set_id,
                "random_seed": seed,
            }
            if max_correction_attempts is not None:
                scen_kwargs["max_correction_attempts"] = max_correction_attempts
            try:
                sig = inspect.signature(scenario_gen.generate_scenario_from_parameters)
                if "generation_method" in sig.parameters or any(
                    p.kind == inspect.Parameter.VAR_KEYWORD
                    for p in sig.parameters.values()
                ):
                    scen_kwargs["generation_method"] = generation_method
            except (TypeError, ValueError):
                pass

            try:
                scen_record = scenario_gen.generate_scenario_from_parameters(
                    **scen_kwargs
                )
            except (ScenarioGenerationError, EngineScenarioGenerationError) as exc:
                return (
                    str(param_set_id),
                    getattr(exc, "scenario_id", None),
                    OUTCOME_REJECTED,
                    exc,
                )

            scen_id = (
                scen_record["id"]
                if isinstance(scen_record, dict)
                else getattr(scen_record, "id", None)
            )

            if generation_method == "evidence_based":
                ProvenanceManager(
                    signal_repository=self.signal_repository,
                    parameter_repository=self.experiment_manager.parameters,
                    scenario_repository=self.experiment_manager.scenarios,
                ).propagate_from_parameter_set(
                    str(param_set_id), scenario_id=str(scen_id)
                )

            status = (
                (
                    scen_record.get("validation_status")
                    or scen_record.get("status")
                    or ""
                )
                if isinstance(scen_record, dict)
                else ""
            )
            outcome = (
                OUTCOME_REJECTED
                if str(status).lower() == "rejected"
                else OUTCOME_VALIDATED
            )
            return (
                str(param_set_id),
                str(scen_id) if scen_id is not None else None,
                outcome,
                None,
            )

        try:
            if self._can_transact():
                with self.database.transaction():
                    p_id, s_id, outcome, rejected_exc = _execute_candidate()
            else:
                p_id, s_id, outcome, rejected_exc = _execute_candidate()

            return ScenarioRunResult(
                index=index,
                seed=seed,
                outcome=outcome,
                duration_seconds=round(time.monotonic() - started, 4),
                parameter_set_id=p_id,
                scenario_id=s_id,
                error=str(rejected_exc) if rejected_exc is not None else None,
            )
        except KeyboardInterrupt:
            raise
        except Exception as exc:  # noqa: BLE001
            orig = (
                exc.__cause__
                if type(exc).__name__ == "DatabaseTransactionError"
                and exc.__cause__ is not None
                else exc
            )
            return ScenarioRunResult(
                index=index,
                seed=seed,
                outcome=OUTCOME_ERROR,
                duration_seconds=round(time.monotonic() - started, 4),
                parameter_set_id=(
                    str(param_set_id) if param_set_id is not None else None
                ),
                error=f"{type(orig).__name__}: {orig}",
            )

    def run_speculative_experiment(
        self,
        experiment_id: str,
        scenario_count: int = 1,
        **kwargs: Any,
    ) -> ExecutionResult:
        """Run a speculative experiment, rejecting non-speculative experiments."""
        exp = self._load_experiment(experiment_id)
        method = (
            exp.get("generation_method")
            if isinstance(exp, dict)
            else getattr(exp, "generation_method", None)
        )
        if method != "speculative":
            raise ExecutionManagerError(
                f"Expected a speculative experiment, got {method!r}."
            )
        return self.run_experiment(experiment_id, scenario_count, **kwargs)

    def run_experiment(
        self,
        experiment_id: str,
        scenario_count: int = 1,
        *,
        start_index: int = 0,
        max_consecutive_errors: Optional[int] = 3,
        max_correction_attempts: Optional[int] = None,
        model: Optional[str] = None,
        require_ollama: bool = True,
        classification: Optional[str] = None,
        source_name: Optional[str] = None,
        min_relevance: Optional[float] = None,
        max_signals: Optional[int] = None,
        evidence_weight: Optional[float] = None,
        population_size: Optional[int] = None,
        generations: Optional[int] = None,
        evidence_options: Optional[dict[str, Any]] = None,
        consistency_matrix: Optional[str] = None,
        multi_asi: bool = False,
        strata_path: Optional[str] = None,
        genetic_pool: Optional[
            tuple[list[dict[str, Any]], list[float], dict[str, Any]]
        ] = None,
        resume: bool = True,
        on_start: Optional[Callable[[int, Optional[int]], None]] = None,
        on_result: Optional[Callable[[ScenarioRunResult], None]] = None,
    ) -> ExecutionResult:
        """Execute scenario_count candidates for an experiment."""
        if (
            isinstance(scenario_count, bool)
            or not isinstance(scenario_count, int)
            or scenario_count < 1
        ):
            raise ValueError("scenario_count must be a positive integer.")
        if (
            isinstance(start_index, bool)
            or not isinstance(start_index, int)
            or start_index < 0
        ):
            raise ValueError("start_index must be a non-negative integer.")
        if max_consecutive_errors is not None and (
            isinstance(max_consecutive_errors, bool)
            or not isinstance(max_consecutive_errors, int)
            or max_consecutive_errors < 1
        ):
            raise ValueError(
                "max_consecutive_errors must be a positive integer or None."
            )

        exp = self._load_experiment(experiment_id)
        if exp is None:
            raise ExecutionManagerError(f"Experiment not found: {experiment_id}")

        ollama_client = getattr(self.experiment_manager, "ollama_client", None)
        if model is not None and ollama_client is not None:
            client_model = getattr(ollama_client, "model", None)
            if client_model is not None and model != client_model:
                raise ExecutionManagerError(
                    f"Requested model {model!r} differs from client model {client_model!r}."
                )

        if (
            require_ollama
            and ollama_client is not None
            and hasattr(ollama_client, "require_connection")
        ):
            ollama_client.require_connection()

        method = (
            exp.get("generation_method")
            if isinstance(exp, dict)
            else getattr(exp, "generation_method", "speculative")
        )
        base_seed = (
            exp.get("random_seed")
            if isinstance(exp, dict)
            else getattr(exp, "random_seed", None)
        )

        exp_status = (
            exp.get("status")
            if isinstance(exp, dict)
            else getattr(exp, "status", "created")
        ) or "created"
        completed_for_exp = (
            self._completed_checkpoint_indices(experiment_id) if resume else set()
        )
        if (
            resume
            and exp_status in ("failed", "cancelled", "running")
            and completed_for_exp
        ):
            if exp_status in ("failed", "cancelled") and hasattr(
                self.experiment_manager, "experiments"
            ):
                self.experiment_manager.experiments.update_status(
                    experiment_id, "running"
                )
        elif hasattr(self.experiment_manager, "start_experiment"):
            self.experiment_manager.start_experiment(experiment_id)

        if ollama_client is not None and hasattr(ollama_client, "ensure_cold_start"):
            try:
                ollama_client.ensure_cold_start()
            except Exception:
                pass

        param_generator = self._resolve_parameter_generator(method)
        self.parameter_generator = param_generator

        merged_evidence_options: dict[str, Any] = dict(evidence_options or {})
        for k, v in (
            ("classification", classification),
            ("source_name", source_name),
            ("min_relevance", min_relevance),
            ("max_signals", max_signals),
            ("evidence_weight", evidence_weight),
            (
                "consistency_matrix",
                consistency_matrix
                or ("config/consistency_matrix_v2.yaml" if multi_asi else None),
            ),
        ):
            if v is not None:
                merged_evidence_options[k] = v

        effective_genetic_pool = genetic_pool
        if method == "genetic" and effective_genetic_pool is None:
            effective_genetic_pool = self._prepare_genetic_pool(
                base_seed=base_seed,
                scenario_count=scenario_count,
                genetic_options={
                    "population_size": population_size,
                    "generations": generations,
                },
                experiment_id=experiment_id,
            )

        run_started = time.monotonic()
        results: list[ScenarioRunResult] = []
        consecutive_errors = 0

        completed_indices = (
            self._completed_checkpoint_indices(experiment_id) if resume else set()
        )
        multi_asi_samples: Optional[list[dict[str, Any]]] = None
        if multi_asi:
            from parameter_engine.multi_asi import (
                DEFAULT_STRATA_PATH,
                load_multi_asi_strata,
                sample_multi_asi_strata,
            )

            strata = load_multi_asi_strata(strata_path or DEFAULT_STRATA_PATH)
            sampled_out = sample_multi_asi_strata(
                strata,
                count=start_index + scenario_count,
                seed=int(base_seed if base_seed is not None else 42),
            )
            multi_asi_samples = list(
                sampled_out.get("samples") or []
                if isinstance(sampled_out, dict)
                else sampled_out
            )
        self.resource_manager.snapshot("run_start")
        try:
            for offset in range(scenario_count):
                if (
                    offset > 0
                    and ollama_client is not None
                    and hasattr(ollama_client, "ensure_cold_start")
                    and self.resource_manager.should_unload_model()
                ):
                    try:
                        ollama_client.ensure_cold_start()
                    except Exception:
                        pass
                idx = start_index + offset
                if idx in completed_indices:
                    continue
                seed = base_seed + idx if base_seed is not None else None
                if on_start is not None:
                    on_start(idx, seed)

                res = self._run_one(
                    experiment_id=experiment_id,
                    generation_method=method,
                    parameter_generator=param_generator,
                    index=idx,
                    base_seed=base_seed,
                    max_correction_attempts=max_correction_attempts,
                    evidence_options=merged_evidence_options,
                    genetic_pool=effective_genetic_pool,
                    candidate_pos=offset,
                    multi_asi_sample=(
                        multi_asi_samples[idx]
                        if multi_asi_samples is not None
                        and idx < len(multi_asi_samples)
                        else None
                    ),
                )
                results.append(res)
                if res.outcome in (OUTCOME_VALIDATED, OUTCOME_REJECTED):
                    self._record_checkpoint(
                        experiment_id=experiment_id,
                        index=idx,
                        seed=seed,
                        parameter_set_id=res.parameter_set_id,
                        scenario_id=res.scenario_id,
                        status=res.outcome,
                    )

                if on_result is not None:
                    on_result(res)

                if res.outcome == OUTCOME_ERROR:
                    consecutive_errors += 1
                    if (
                        max_consecutive_errors is not None
                        and consecutive_errors >= max_consecutive_errors
                    ):
                        if hasattr(self.experiment_manager, "fail_experiment"):
                            self.experiment_manager.fail_experiment(
                                experiment_id,
                                reason=res.error or "Repeated execution errors.",
                            )
                        raise ExecutionAbortedError(
                            f"Aborted after {consecutive_errors} consecutive errors: {res.error}",
                            results=results,
                        )
                else:
                    consecutive_errors = 0
        except KeyboardInterrupt:
            if hasattr(self.experiment_manager, "cancel_experiment"):
                self.experiment_manager.cancel_experiment(experiment_id)
            raise

        if hasattr(self.experiment_manager, "complete_experiment"):
            self.experiment_manager.complete_experiment(experiment_id)

        summary: dict[str, Any] = {}
        if hasattr(self.experiment_manager, "get_experiment_summary"):
            try:
                summary = self.experiment_manager.get_experiment_summary(experiment_id)
            except Exception:
                summary = {}

        self.resource_manager.snapshot("run_end")
        if isinstance(summary, dict):
            summary["resource_telemetry"] = self.resource_manager.summary()

        return ExecutionResult(
            experiment_id=experiment_id,
            results=results,
            total_duration_seconds=round(time.monotonic() - run_started, 4),
            experiment_summary=summary,
        )
