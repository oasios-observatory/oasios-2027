"""OASIOS — Mutation Operators for Structured ASI Parameter Dictionaries."""

from __future__ import annotations

import copy
import random
from typing import Any, Optional


class MutationError(Exception):
    """Raised when parameter mutation fails."""


class ParameterMutation:
    """Mutates structured parameter fields within schema-compatible bounds."""

    FLOAT_BOUNDS: dict[str, dict[str, tuple[float, float]]] = {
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

    def __init__(self, mutation_rate: float = 0.25, sigma: float = 0.10) -> None:
        rate = float(mutation_rate)
        if not 0.0 <= rate <= 1.0:
            raise MutationError("mutation_rate must be between 0.0 and 1.0.")
        if float(sigma) < 0.0:
            raise MutationError("sigma must be non-negative.")
        self.mutation_rate = rate
        self.sigma = float(sigma)

    @staticmethod
    def repair_coupled_constraints(individual: dict[str, Any]) -> dict[str, Any]:
        """Enforce coupled cross-field invariants after mutation."""
        conc = individual.get("technological_concentration")
        if isinstance(conc, dict):
            market = conc.get("market_structure")
            actors = conc.get("frontier_actor_count")
            if isinstance(actors, int):
                if market == "monopoly" and actors > 2:
                    conc["frontier_actor_count"] = 2
                elif market == "decentralized_mesh" and actors < 3:
                    conc["frontier_actor_count"] = 3

        align = individual.get("alignment_and_control")
        if isinstance(align, dict):
            corrigibility = align.get("corrigibility")
            deception = align.get("deception_risk")
            if (
                corrigibility == "verified_corrigible"
                and isinstance(deception, (int, float))
                and not isinstance(deception, bool)
                and float(deception) > 0.5
            ):
                align["deception_risk"] = 0.5

        return individual

    def mutate(
        self,
        individual: dict[str, Any],
        rng: Optional[random.Random] = None,
    ) -> dict[str, Any]:
        """Return a mutated copy of a parameter dictionary."""
        if not isinstance(individual, dict):
            raise MutationError("individual must be a dictionary.")

        active_rng = rng if rng is not None else random.Random()
        mutated = copy.deepcopy(individual)

        for section_name, section_data in mutated.items():
            if not isinstance(section_data, dict):
                continue

            float_specs = self.FLOAT_BOUNDS.get(section_name, {})
            int_specs = self.INT_BOUNDS.get(section_name, {})
            literal_specs = self.LITERAL_CHOICES.get(section_name, {})

            for field_name in list(section_data.keys()):
                if active_rng.random() > self.mutation_rate:
                    continue

                if field_name in float_specs:
                    low_f, high_f = float_specs[field_name]
                    span_f = high_f - low_f
                    delta_f = active_rng.gauss(0.0, self.sigma * span_f)
                    current_f = float(section_data[field_name])
                    section_data[field_name] = round(
                        min(high_f, max(low_f, current_f + delta_f)),
                        6,
                    )
                elif field_name in int_specs:
                    low_i, high_i = int_specs[field_name]
                    span_i = max(1, high_i - low_i)
                    step_i = int(
                        round(active_rng.gauss(0.0, max(1.0, self.sigma * span_i)))
                    )
                    current_i = int(section_data[field_name])
                    section_data[field_name] = min(
                        high_i, max(low_i, current_i + step_i)
                    )
                elif field_name in literal_specs:
                    options = [
                        opt
                        for opt in literal_specs[field_name]
                        if opt != section_data[field_name]
                    ]
                    if options:
                        section_data[field_name] = active_rng.choice(options)

        return self.repair_coupled_constraints(mutated)
