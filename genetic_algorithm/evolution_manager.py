"""OASIOS — Evolutionary Workflow Coordinator.

Coordinates multi-generation parameter evolution using PopulationManager,
FitnessEvaluator, ParentSelection, ParameterCrossover, ParameterMutation, and
ParameterValidator without performing LLM inference or embedding repository SQL.
"""

from __future__ import annotations

import copy
import random
from dataclasses import dataclass, field
from typing import Any, Optional, Sequence

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager, logging_manager
from genetic_algorithm.crossover import ParameterCrossover
from genetic_algorithm.fitness import FitnessEvaluator, FitnessWeights
from genetic_algorithm.mutation import ParameterMutation
from genetic_algorithm.population import PopulationManager
from genetic_algorithm.selection import ParentSelection
from parameter_engine.parameter_validator import ParameterValidator


class EvolutionError(Exception):
    """Raised when an evolutionary run fails."""


@dataclass
class GenerationSummary:
    """Summary metrics and records for one completed generation."""

    generation_index: int
    population: list[dict[str, Any]]
    fitness_scores: list[float]
    evaluations: list[dict[str, float]]
    best_fitness: float
    mean_fitness: float
    best_individual: dict[str, Any] = field(default_factory=dict)
    parent_indices: list[tuple[Optional[int], Optional[int]]] = field(
        default_factory=list
    )
    individual_ids: list[str] = field(default_factory=list)
    parent_lineage_ids: list[tuple[Optional[str], Optional[str]]] = field(
        default_factory=list
    )


@dataclass
class EvolutionRunResult:
    """Result container for a complete multi-generation evolutionary run."""

    seed: Optional[int]
    generations: list[GenerationSummary]
    final_population: list[dict[str, Any]]
    final_fitness_scores: list[float]
    best_individual: dict[str, Any]
    best_fitness: float


class EvolutionManager:
    """Coordinates deterministic evolutionary search over parameter sets."""

    def __init__(
        self,
        config: Optional[ConfigManager] = None,
        logger_manager: Optional[LoggingManager] = None,
        validator: Optional[ParameterValidator] = None,
        population_manager: Optional[PopulationManager] = None,
        fitness_evaluator: Optional[FitnessEvaluator] = None,
        selector: Optional[ParentSelection] = None,
        crossover: Optional[ParameterCrossover] = None,
        mutation: Optional[ParameterMutation] = None,
        elite_count: int = 1,
        tournament_size: int = 3,
        max_validation_retries: int = 12,
    ) -> None:
        if elite_count < 0:
            raise EvolutionError("elite_count must be >= 0.")
        if tournament_size < 1:
            raise EvolutionError("tournament_size must be >= 1.")
        if max_validation_retries < 1:
            raise EvolutionError("max_validation_retries must be >= 1.")

        self.config = config if config is not None else ConfigManager()
        self.logger_manager = (
            logger_manager if logger_manager is not None else logging_manager
        )
        self.logger = self.logger_manager.get_logger("application")
        self.validator = (
            validator
            if validator is not None
            else ParameterValidator(config=self.config)
        )
        self.population_manager = (
            population_manager
            if population_manager is not None
            else PopulationManager(validator=self.validator)
        )
        self.fitness_evaluator = (
            fitness_evaluator
            if fitness_evaluator is not None
            else FitnessEvaluator(weights=FitnessWeights())
        )
        self.selector = selector if selector is not None else ParentSelection()
        self.crossover = crossover if crossover is not None else ParameterCrossover()
        self.mutation = mutation if mutation is not None else ParameterMutation()
        self.elite_count = elite_count
        self.tournament_size = tournament_size
        self.max_validation_retries = max_validation_retries

    def _produce_valid_offspring(
        self,
        population: Sequence[dict[str, Any]],
        fitness_scores: Sequence[float],
        rng: random.Random,
    ) -> tuple[dict[str, Any], Optional[int], Optional[int]]:
        for _ in range(self.max_validation_retries):
            if hasattr(self.selector, "tournament_select_index"):
                idx_a = self.selector.tournament_select_index(
                    population=population,
                    fitness_scores=fitness_scores,
                    tournament_size=self.tournament_size,
                    rng=rng,
                )
                idx_b = self.selector.tournament_select_index(
                    population=population,
                    fitness_scores=fitness_scores,
                    tournament_size=self.tournament_size,
                    rng=rng,
                )
                parent_a = copy.deepcopy(population[idx_a])
                parent_b = copy.deepcopy(population[idx_b])
            else:
                parent_a = self.selector.tournament_select(
                    population=population,
                    fitness_scores=fitness_scores,
                    tournament_size=self.tournament_size,
                    rng=rng,
                )
                parent_b = self.selector.tournament_select(
                    population=population,
                    fitness_scores=fitness_scores,
                    tournament_size=self.tournament_size,
                    rng=rng,
                )
                idx_a = next(
                    (i for i, p in enumerate(population) if p == parent_a), None
                )
                idx_b = next(
                    (i for i, p in enumerate(population) if p == parent_b), None
                )
            if idx_b is not None and idx_b == idx_a:
                idx_b = None
            child, _ = self.crossover.uniform_crossover(parent_a, parent_b, rng=rng)
            child = self.mutation.mutate(child, rng=rng)
            if self.validator.validate(child).valid:
                return child, idx_a, idx_b

        raise EvolutionError(
            f"Failed to generate a valid offspring within {self.max_validation_retries} retries."
        )

    def run_evolution(
        self,
        population_size: int,
        generations: int,
        seed: Optional[int] = None,
        initial_population: Optional[Sequence[dict[str, Any]]] = None,
    ) -> EvolutionRunResult:
        """Execute a deterministic multi-generation evolutionary loop."""
        if (
            isinstance(generations, bool)
            or not isinstance(generations, int)
            or generations <= 0
        ):
            raise EvolutionError("generations must be a positive integer.")

        rng = random.Random(seed)
        init_seed = None if seed is None else rng.randint(0, 2**31 - 1)
        current_pop = self.population_manager.initialize_population(
            size=population_size,
            seed=init_seed,
            seed_individuals=initial_population,
        )

        history: list[GenerationSummary] = []
        current_ids: list[str] = [f"g0-{i}" for i in range(len(current_pop))]
        current_parents: list[tuple[Optional[int], Optional[int]]] = [
            (None, None) for _ in current_pop
        ]
        current_parent_ids: list[tuple[Optional[str], Optional[str]]] = [
            (None, None) for _ in current_pop
        ]

        for gen_idx in range(generations):
            evaluations = self.fitness_evaluator.evaluate_population(current_pop)
            scores = [ev["fitness"] for ev in evaluations]
            best_idx = max(range(len(current_pop)), key=lambda i: scores[i])
            best_ind = copy.deepcopy(current_pop[best_idx])
            best_score = scores[best_idx]
            mean_score = round(sum(scores) / len(scores), 6)

            history.append(
                GenerationSummary(
                    generation_index=gen_idx,
                    population=[copy.deepcopy(ind) for ind in current_pop],
                    fitness_scores=list(scores),
                    evaluations=evaluations,
                    best_fitness=best_score,
                    mean_fitness=mean_score,
                    best_individual=best_ind,
                    parent_indices=list(current_parents),
                    individual_ids=list(current_ids),
                    parent_lineage_ids=list(current_parent_ids),
                )
            )

            self.logger.info(
                "Evolution generation complete | GEN=%d | BEST_FITNESS=%.6f | MEAN_FITNESS=%.6f",
                gen_idx,
                best_score,
                mean_score,
            )

            if gen_idx < generations - 1:
                elite_k = min(self.elite_count, len(current_pop))
                if hasattr(self.selector, "select_elite_indices"):
                    elite_idx_list = self.selector.select_elite_indices(
                        population=current_pop,
                        fitness_scores=scores,
                        elite_count=elite_k,
                    )
                    elites = [copy.deepcopy(current_pop[i]) for i in elite_idx_list]
                    elite_parents = [(i, None) for i in elite_idx_list]
                else:
                    elites = self.selector.select_elites(
                        population=current_pop,
                        fitness_scores=scores,
                        elite_count=elite_k,
                    )
                    elite_parents = [
                        (
                            next(
                                (i for i, p in enumerate(current_pop) if p == el), None
                            ),
                            None,
                        )
                        for el in elites
                    ]
                needed_offspring = max(0, len(current_pop) - len(elites))
                produced = [
                    self._produce_valid_offspring(current_pop, scores, rng)
                    for _ in range(needed_offspring)
                ]
                offspring = [item[0] for item in produced]
                offspring_parents = [(item[1], item[2]) for item in produced]
                current_parents = (elite_parents + offspring_parents)[
                    : len(current_pop)
                ]
                current_parent_ids = [
                    (
                        (
                            current_ids[p1]
                            if p1 is not None and 0 <= p1 < len(current_ids)
                            else None
                        ),
                        (
                            current_ids[p2]
                            if p2 is not None and 0 <= p2 < len(current_ids)
                            else None
                        ),
                    )
                    for p1, p2 in current_parents
                ]
                current_ids = [f"g{gen_idx + 1}-{i}" for i in range(len(current_pop))]
                current_pop = self.population_manager.build_next_generation(
                    offspring=offspring,
                    target_size=len(current_pop),
                    elites=elites,
                    rng=rng,
                )

        final_evaluations = self.fitness_evaluator.evaluate_population(current_pop)
        final_scores = [ev["fitness"] for ev in final_evaluations]
        overall_best_idx = max(range(len(current_pop)), key=lambda i: final_scores[i])

        return EvolutionRunResult(
            seed=seed,
            generations=history,
            final_population=current_pop,
            final_fitness_scores=final_scores,
            best_individual=copy.deepcopy(current_pop[overall_best_idx]),
            best_fitness=final_scores[overall_best_idx],
        )
