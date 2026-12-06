"""OASIOS — Genetic Parameter Generator.

Generates candidate ASI parameter configurations by evolving structured parent
parameter dictionaries (selection, crossover, mutation) rather than narrative
prose, enforcing schema, Pydantic, and domain consistency validation via
ParameterValidator.
"""

from __future__ import annotations

import copy
import random
from typing import Any, Callable, Optional, Sequence

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager
from database.repositories.parameter_repository import ParameterRepository
from parameter_engine.parameter_generator import (
    BaseParameterGenerator,
    ParameterGenerationError,
)
from parameter_engine.parameter_validator import ParameterValidator

NumericBounds = tuple[float, float]


class GeneticParameterGenerator(BaseParameterGenerator):
    """Generates parameter sets by evolving structured ASI parameter dicts."""

    GENERATION_METHOD: str = "genetic"
    GENERATOR_VERSION: str = "0.1.0"

    # Nested field definitions matching ASIParameterConfiguration in parameter_validator.py.
    FLOAT_BOUNDS: dict[str, dict[str, NumericBounds]] = {
        "ai_capability_progression": {
            "recursive_self_improvement_rate": (0.0, 1.0),
        },
        "technological_development": {
            "algorithmic_efficiency_gain": (0.0, 1.0),
        },
        "ai_architecture": {
            "agentic_autonomy": (0.0, 1.0),
            "interpretability_level": (0.0, 1.0),
        },
        "economic_transformation": {
            "automation_displacement": (0.0, 1.0),
            "productivity_multiplier": (1.0, 20.0),
        },
        "governance_regime": {
            "enforcement_capacity": (0.0, 1.0),
        },
        "alignment_and_control": {
            "alignment_maturity": (0.0, 1.0),
            "deception_risk": (0.0, 1.0),
        },
        "geopolitical_competition": {
            "race_intensity": (0.0, 1.0),
        },
        "human_ai_relationship": {
            "human_agency_preservation": (0.0, 1.0),
            "societal_trust": (0.0, 1.0),
        },
        "technological_concentration": {
            "open_source_viability": (0.0, 1.0),
        },
        "asi_emergence": {
            "strategic_decisiveness": (0.0, 1.0),
        },
    }

    INT_BOUNDS: dict[str, dict[str, tuple[int, int]]] = {
        "ai_capability_progression": {
            "horizon_years": (1, 50),
        },
        "technological_concentration": {
            "frontier_actor_count": (1, 100),
        },
    }

    LITERAL_CHOICES: dict[str, dict[str, tuple[str, ...]]] = {
        "ai_capability_progression": {
            "pace": ("gradual", "steady", "rapid", "discontinuous"),
        },
        "technological_development": {
            "compute_scaling": (
                "plateauing",
                "linear",
                "exponential",
                "paradigm_shift",
            ),
            "hardware_bottleneck": (
                "none",
                "energy",
                "semiconductor_supply",
                "memory_bandwidth",
            ),
        },
        "ai_architecture": {
            "paradigm": (
                "scaled_transformers",
                "neuro_symbolic",
                "world_model_agents",
                "hybrid_collective",
                "novel_non_transformer",
            ),
        },
        "economic_transformation": {
            "distribution_model": (
                "market_concentrated",
                "universal_basic_income",
                "public_compute_dividends",
                "post_scarcity_commons",
            ),
        },
        "governance_regime": {
            "regulatory_model": (
                "laissez_faire",
                "industry_self_regulation",
                "national_licensing",
                "international_treaty",
                "compute_cap_regime",
            ),
            "international_coordination": (
                "fragmented",
                "bilateral",
                "multilateral_partial",
                "global_consensus",
            ),
        },
        "alignment_and_control": {
            "corrigibility": (
                "verified_corrigible",
                "conditionally_stable",
                "fragile",
                "unaligned",
            ),
        },
        "geopolitical_competition": {
            "polarity": (
                "unipolar",
                "bipolar",
                "multipolar",
                "non_state_dominated",
            ),
            "espionage_and_proliferation": (
                "contained",
                "moderate_leakage",
                "open_weights_diffusion",
                "uncontrolled",
            ),
        },
        "human_ai_relationship": {
            "integration_mode": (
                "tool_assistance",
                "cognitive_augmentation",
                "delegated_governance",
                "marginalization",
                "symbiotic_coevolution",
            ),
        },
        "technological_concentration": {
            "market_structure": (
                "monopoly",
                "oligopoly",
                "competitive_ecosystem",
                "decentralized_mesh",
            ),
        },
        "asi_emergence": {
            "emergence_mode": (
                "single_system_breakout",
                "distributed_collective_intelligence",
                "institutional_cyborg_network",
                "constrained_oracle_architecture",
            ),
            "takeoff_speed": (
                "soft_multi_decade",
                "moderate_years",
                "hard_months",
                "acute_days",
            ),
        },
    }

    def __init__(
        self,
        config: Optional[ConfigManager] = None,
        logger_manager: Optional[LoggingManager] = None,
        validator: Optional[ParameterValidator] = None,
        parameter_repository: Optional[ParameterRepository] = None,
        mutation_rate: float = 0.25,
        mutation_sigma: float = 0.10,
        crossover_rate: float = 0.70,
        tournament_size: int = 3,
        max_repair_attempts: int = 24,
        fitness_fn: Optional[Callable[[dict[str, Any]], float]] = None,
    ) -> None:
        super().__init__(
            config=config,
            logger_manager=logger_manager,
            validator=validator,
            parameter_repository=parameter_repository,
        )
        self.mutation_rate = self._validate_unit_interval(
            mutation_rate, "mutation_rate"
        )
        self.mutation_sigma = max(0.0, float(mutation_sigma))
        self.crossover_rate = self._validate_unit_interval(
            crossover_rate, "crossover_rate"
        )
        if tournament_size < 1:
            raise ValueError("tournament_size must be >= 1")
        if max_repair_attempts < 1:
            raise ValueError("max_repair_attempts must be >= 1")
        self.tournament_size = tournament_size
        self.max_repair_attempts = max_repair_attempts
        self.fitness_fn: Callable[[dict[str, Any]], float] = (
            fitness_fn if fitness_fn is not None else self._default_fitness
        )

    @staticmethod
    def _validate_unit_interval(value: float, name: str) -> float:
        val = float(value)
        if not 0.0 <= val <= 1.0:
            raise ValueError(f"{name} must be within [0.0, 1.0], got {value}")
        return val

    @staticmethod
    def _default_fitness(params: dict[str, Any]) -> float:
        """Deterministic variance score over normalized numeric parameter values."""
        numeric_values: list[float] = []
        for section_val in params.values():
            if not isinstance(section_val, dict):
                continue
            for field_val in section_val.values():
                if isinstance(field_val, (int, float)) and not isinstance(
                    field_val, bool
                ):
                    numeric_values.append(float(field_val))
        if not numeric_values:
            return 0.0
        mean_val = sum(numeric_values) / len(numeric_values)
        variance = sum((x - mean_val) ** 2 for x in numeric_values) / len(
            numeric_values
        )
        return round(variance, 6)

    def _score_candidate(
        self,
        idx: int,
        population: Sequence[dict[str, Any]],
        fitness_scores: Optional[Sequence[float]],
    ) -> float:
        if fitness_scores is not None and len(fitness_scores) == len(population):
            return float(fitness_scores[idx])
        candidate: dict[str, Any] = population[idx]
        return float(self.fitness_fn(candidate))

    def _select_parent(
        self,
        population: Sequence[dict[str, Any]],
        rng: random.Random,
        fitness_scores: Optional[Sequence[float]] = None,
    ) -> dict[str, Any]:
        if not population:
            raise ParameterGenerationError(
                "Cannot select parent from an empty population."
            )
        k = min(self.tournament_size, len(population))
        indices = rng.sample(range(len(population)), k=k)
        best_idx = max(
            indices,
            key=lambda idx: self._score_candidate(idx, population, fitness_scores),
        )
        return copy.deepcopy(population[best_idx])

    def _crossover(
        self,
        parent_a: dict[str, Any],
        parent_b: dict[str, Any],
        rng: random.Random,
    ) -> dict[str, Any]:
        child = copy.deepcopy(parent_a)
        if rng.random() > self.crossover_rate:
            return child

        for section, sec_b in parent_b.items():
            if section not in child or not isinstance(sec_b, dict):
                continue
            sec_a = child[section]
            if not isinstance(sec_a, dict):
                child[section] = copy.deepcopy(sec_b)
                continue

            for key, val_b in sec_b.items():
                if key not in sec_a:
                    continue
                val_a = sec_a[key]
                if (
                    isinstance(val_a, (int, float))
                    and isinstance(val_b, (int, float))
                    and not isinstance(val_a, bool)
                    and not isinstance(val_b, bool)
                ):
                    alpha = rng.random()
                    blended = alpha * float(val_a) + (1.0 - alpha) * float(val_b)
                    sec_a[key] = (
                        int(round(blended))
                        if isinstance(val_a, int) and isinstance(val_b, int)
                        else round(blended, 6)
                    )
                elif rng.random() < 0.5:
                    sec_a[key] = copy.deepcopy(val_b)

        return child

    def _mutate_section(
        self,
        section_name: str,
        section_dict: dict[str, Any],
        rng: random.Random,
    ) -> None:
        sec_floats = self.FLOAT_BOUNDS.get(section_name, {})
        sec_ints = self.INT_BOUNDS.get(section_name, {})
        sec_literals = self.LITERAL_CHOICES.get(section_name, {})

        for key, value in list(section_dict.items()):
            if rng.random() > self.mutation_rate:
                continue

            if key in sec_floats:
                low, high = sec_floats[key]
                span = high - low
                delta = rng.gauss(0.0, self.mutation_sigma * span)
                new_val = min(high, max(low, float(value) + delta))
                section_dict[key] = round(new_val, 6)
            elif key in sec_ints:
                low_i, high_i = sec_ints[key]
                span_i = max(1, high_i - low_i)
                step = int(
                    round(rng.gauss(0.0, max(1.0, self.mutation_sigma * span_i)))
                )
                section_dict[key] = min(high_i, max(low_i, int(value) + step))
            elif key in sec_literals:
                alternatives = [opt for opt in sec_literals[key] if opt != value]
                if alternatives:
                    section_dict[key] = rng.choice(alternatives)

    @staticmethod
    def _repair_domain_constraints(candidate: dict[str, Any]) -> None:
        """Align coupled fields so domain consistency rules are satisfied."""
        conc = candidate.get("technological_concentration")
        if isinstance(conc, dict):
            structure = conc.get("market_structure")
            actors = conc.get("frontier_actor_count")
            if isinstance(actors, int):
                if structure == "monopoly" and actors > 2:
                    conc["frontier_actor_count"] = 2
                elif structure == "decentralized_mesh" and actors < 3:
                    conc["frontier_actor_count"] = 3

        align = candidate.get("alignment_and_control")
        if isinstance(align, dict):
            corrigibility = align.get("corrigibility")
            risk = align.get("deception_risk")
            if (
                corrigibility == "verified_corrigible"
                and isinstance(risk, (int, float))
                and not isinstance(risk, bool)
                and float(risk) > 0.5
            ):
                align["deception_risk"] = 0.5

    def _mutate(self, candidate: dict[str, Any], rng: random.Random) -> dict[str, Any]:
        mutated = copy.deepcopy(candidate)
        for section_name, section_val in list(mutated.items()):
            if isinstance(section_val, dict):
                self._mutate_section(section_name, section_val, rng)
        self._repair_domain_constraints(mutated)
        return mutated

    def _is_valid(self, candidate: dict[str, Any]) -> bool:
        if self.validator is None:
            return True
        result = self.validator.validate(candidate)
        return bool(result.valid)

    def generate_parameters(
        self,
        random_seed: Optional[int] = None,
        population: Optional[Sequence[dict[str, Any]]] = None,
        fitness_scores: Optional[Sequence[float]] = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Generate a single validated evolved parameter dictionary."""
        if not population:
            raise ParameterGenerationError(
                "GeneticParameterGenerator requires a non-empty 'population' of parent parameter dicts."
            )

        rng = self._create_rng(random_seed)

        for _ in range(self.max_repair_attempts):
            parent_a = self._select_parent(
                population, rng, fitness_scores=fitness_scores
            )
            parent_b = self._select_parent(
                population, rng, fitness_scores=fitness_scores
            )
            child = self._crossover(parent_a, parent_b, rng)
            child = self._mutate(child, rng)

            if self._is_valid(child):
                return child

        raise ParameterGenerationError(
            f"Failed to produce a valid parameter set after {self.max_repair_attempts} genetic attempts."
        )
