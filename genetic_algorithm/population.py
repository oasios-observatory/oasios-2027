"""OASIOS — Genetic Population Initialization and Management."""

from __future__ import annotations

import copy
import random
from typing import Any, Optional, Sequence

from parameter_engine.parameter_validator import ParameterValidator
from parameter_engine.speculative_generator import SpeculativeParameterGenerator


class PopulationError(Exception):
    """Raised when population initialization or management fails."""


class PopulationManager:
    """Initializes and maintains structured parameter populations."""

    def __init__(
        self,
        validator: Optional[ParameterValidator] = None,
        speculative_generator: Optional[SpeculativeParameterGenerator] = None,
    ) -> None:
        self.validator = validator if validator is not None else ParameterValidator()
        self.speculative_generator = (
            speculative_generator
            if speculative_generator is not None
            else SpeculativeParameterGenerator(validator=self.validator)
        )

    @staticmethod
    def _create_rng(seed: Optional[int]) -> random.Random:
        if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int)):
            raise TypeError("seed must be an int or None.")
        return random.Random(seed)

    def initialize_population(
        self,
        size: int,
        seed: Optional[int] = None,
        seed_individuals: Optional[Sequence[dict[str, Any]]] = None,
    ) -> list[dict[str, Any]]:
        """Create a validated initial population of parameter dictionaries."""
        if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
            raise PopulationError("Population size must be a positive integer.")

        rng = self._create_rng(seed)
        population: list[dict[str, Any]] = []

        if seed_individuals:
            for item in seed_individuals:
                if len(population) >= size:
                    break
                candidate = copy.deepcopy(dict(item))
                result = self.validator.validate(candidate)
                if not result.valid:
                    raise PopulationError(
                        f"Seed individual failed validation: {'; '.join(result.errors)}"
                    )
                population.append(candidate)

        idx = 0
        max_attempts = max(size * 10, 50)
        attempts = 0
        while len(population) < size:
            attempts += 1
            if attempts > max_attempts:
                raise PopulationError(
                    f"Unable to generate {size} valid individuals within {max_attempts} attempts."
                )
            item_seed = None if seed is None else rng.randint(0, 2**31 - 1) + idx
            idx += 1
            individual = self.speculative_generator.generate_parameters(
                random_seed=item_seed
            )
            if self.validator.validate(individual).valid:
                population.append(copy.deepcopy(individual))

        return population

    @staticmethod
    def build_next_generation(
        offspring: Sequence[dict[str, Any]],
        target_size: int,
        elites: Optional[Sequence[dict[str, Any]]] = None,
        rng: Optional[random.Random] = None,
    ) -> list[dict[str, Any]]:
        """Assemble the next generation from elites and offspring up to target_size."""
        if (
            isinstance(target_size, bool)
            or not isinstance(target_size, int)
            or target_size <= 0
        ):
            raise PopulationError("target_size must be a positive integer.")

        active_rng = rng if rng is not None else random.Random()
        next_pop: list[dict[str, Any]] = []

        if elites:
            for elite in elites:
                if len(next_pop) >= target_size:
                    break
                next_pop.append(copy.deepcopy(dict(elite)))

        offspring_copies = [copy.deepcopy(dict(ind)) for ind in offspring]
        for child in offspring_copies:
            if len(next_pop) >= target_size:
                break
            next_pop.append(child)

        while len(next_pop) < target_size and offspring_copies:
            next_pop.append(copy.deepcopy(active_rng.choice(offspring_copies)))

        return next_pop
