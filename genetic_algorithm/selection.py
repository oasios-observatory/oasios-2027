"""OASIOS — Parent Selection Strategies for Genetic Parameter Evolution."""

from __future__ import annotations

import copy
import random
from typing import Any, Optional, Sequence


class SelectionError(Exception):
    """Raised when parent selection cannot be performed."""


class ParentSelection:
    """Selects parent parameter configurations using deterministic RNG."""

    @staticmethod
    def _validate_inputs(
        population: Sequence[dict[str, Any]],
        fitness_scores: Sequence[float],
    ) -> list[float]:
        if not population:
            raise SelectionError("Cannot select from an empty population.")
        if len(fitness_scores) != len(population):
            raise SelectionError("fitness_scores length must match population length.")
        return [float(score) for score in fitness_scores]

    def tournament_select_index(
        self,
        population: Sequence[dict[str, Any]],
        fitness_scores: Sequence[float],
        tournament_size: int = 3,
        rng: Optional[random.Random] = None,
    ) -> int:
        """Select and return the population index of one individual via k-way tournament."""
        scores = self._validate_inputs(population, fitness_scores)
        if tournament_size < 1:
            raise SelectionError("tournament_size must be >= 1.")

        active_rng = rng if rng is not None else random.Random()
        k = min(tournament_size, len(population))
        sampled_indices = active_rng.sample(range(len(population)), k=k)
        return max(sampled_indices, key=lambda idx: scores[idx])

    def tournament_select(
        self,
        population: Sequence[dict[str, Any]],
        fitness_scores: Sequence[float],
        tournament_size: int = 3,
        rng: Optional[random.Random] = None,
    ) -> dict[str, Any]:
        """Select one individual via k-way tournament selection."""
        winner_idx = self.tournament_select_index(
            population=population,
            fitness_scores=fitness_scores,
            tournament_size=tournament_size,
            rng=rng,
        )
        return copy.deepcopy(population[winner_idx])

    def roulette_select(
        self,
        population: Sequence[dict[str, Any]],
        fitness_scores: Sequence[float],
        rng: Optional[random.Random] = None,
    ) -> dict[str, Any]:
        """Select one individual via fitness-proportionate sampling."""
        scores = self._validate_inputs(population, fitness_scores)
        active_rng = rng if rng is not None else random.Random()

        shifted = [max(0.0, s) for s in scores]
        total = sum(shifted)
        if total <= 0.0:
            return copy.deepcopy(active_rng.choice(list(population)))

        pick = active_rng.uniform(0.0, total)
        cumulative = 0.0
        for ind, score in zip(population, shifted):
            cumulative += score
            if cumulative >= pick:
                return copy.deepcopy(ind)
        return copy.deepcopy(population[-1])

    @staticmethod
    def select_elite_indices(
        population: Sequence[dict[str, Any]],
        fitness_scores: Sequence[float],
        elite_count: int,
    ) -> list[int]:
        """Return population indices of the top-scoring individuals."""
        if elite_count < 0:
            raise SelectionError("elite_count must be >= 0.")
        if elite_count == 0 or not population:
            return []
        if len(fitness_scores) != len(population):
            raise SelectionError("fitness_scores length must match population length.")

        scores = [float(score) for score in fitness_scores]
        ranked_indices = sorted(
            range(len(population)),
            key=lambda idx: scores[idx],
            reverse=True,
        )
        return ranked_indices[: min(elite_count, len(population))]

    @classmethod
    def select_elites(
        cls,
        population: Sequence[dict[str, Any]],
        fitness_scores: Sequence[float],
        elite_count: int,
    ) -> list[dict[str, Any]]:
        """Return deep copies of the top-scoring individuals."""
        top_indices = cls.select_elite_indices(
            population=population,
            fitness_scores=fitness_scores,
            elite_count=elite_count,
        )
        return [copy.deepcopy(population[idx]) for idx in top_indices]
