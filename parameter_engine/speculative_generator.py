"""
OASIOS — Speculative Parameter Generator
============================================================

Generates reproducible, domain-coherent randomized parameter
configurations exploring the possibility space of ASI trajectories.
"""

from __future__ import annotations

import random
from typing import Any, Optional

from parameter_engine.parameter_generator import (
    BaseParameterGenerator,
    ParameterGenerationError,
)


class SpeculativeParameterGenerator(BaseParameterGenerator):
    """
    Randomized speculative parameter sampler with domain coherence enforcement.
    """

    GENERATION_METHOD = "speculative"
    GENERATOR_VERSION = "0.1.0"

    @staticmethod
    def _sample_float(rng: random.Random, low: float, high: float) -> float:
        """Sample a rounded floating-point value in [low, high]."""
        return round(rng.uniform(low, high), 3)

    def build_generation_metadata(
        self,
        random_seed: Optional[int] = None,
        extra: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        merged = dict(extra) if extra else {}
        if getattr(self, "_last_matrix_metadata", None):
            merged.update(self._last_matrix_metadata)
        return super().build_generation_metadata(
            random_seed=random_seed,
            extra=merged or None,
        )

    def generate_parameters(
        self,
        random_seed: Optional[int] = None,
        enforce_coherence: Optional[bool] = None,
        consistency_matrix: Optional[str] = None,
        conditional_probability: Optional[float] = None,
        max_matrix_attempts: int = 200,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """
        Sample a complete 10-dimension ASI trajectory parameter dictionary.
        """
        if consistency_matrix is None:
            self._last_matrix_metadata: dict[str, Any] = {}
            return self._generate_unconstrained(
                random_seed=random_seed,
                enforce_coherence=enforce_coherence,
            )

        from pathlib import Path as _Path

        from parameter_engine.consistency_matrix import (
            ConsistencyMatrixError,
            load_consistency_matrix,
        )

        cm_path = _Path(str(consistency_matrix))
        if cm_path.exists():
            matrix = load_consistency_matrix(cm_path)
        else:
            matrix = load_consistency_matrix(
                _Path("config/consistency_matrix.yaml"),
                expected_version=str(consistency_matrix),
            )

        cond_prob = (
            matrix.conditional_probability
            if conditional_probability is None
            else float(conditional_probability)
        )
        self._last_matrix_metadata = {
            "consistency_matrix_version": matrix.version,
            "consistency_conditional_probability": cond_prob,
        }
        gate_rng = self._create_rng(random_seed)
        base = 0 if random_seed is None else int(random_seed)
        for attempt in range(max(1, int(max_matrix_attempts))):
            cand = self._generate_unconstrained(
                random_seed=None if random_seed is None else base + attempt * 1009,
                enforce_coherence=enforce_coherence,
            )
            if matrix.allow_sample(cand, gate_rng, conditional_probability=cond_prob):
                return cand
        raise ConsistencyMatrixError(
            f"Unable to draw a consistent sample under matrix {matrix.version!r} within {max_matrix_attempts} attempts."
        )

    def _generate_unconstrained(
        self,
        random_seed: Optional[int] = None,
        enforce_coherence: Optional[bool] = None,
    ) -> dict[str, Any]:
        rng = self._create_rng(random_seed)

        coherence = (
            enforce_coherence
            if enforce_coherence is not None
            else bool(
                self.config.get(
                    "experiments.speculative.enforce_coherence_constraints",
                    True,
                )
            )
        )

        # 1. AI Capability Progression
        pace = rng.choice(["gradual", "steady", "rapid", "discontinuous"])
        if coherence and pace == "discontinuous":
            rsi_rate = self._sample_float(rng, 0.65, 1.0)
            horizon_years = rng.randint(2, 12)
        elif coherence and pace == "gradual":
            rsi_rate = self._sample_float(rng, 0.05, 0.45)
            horizon_years = rng.randint(15, 45)
        else:
            rsi_rate = self._sample_float(rng, 0.1, 0.9)
            horizon_years = rng.randint(3, 35)

        # 2. Technological Development
        compute_scaling = rng.choice(
            ["plateauing", "linear", "exponential", "paradigm_shift"]
        )
        algorithmic_efficiency = self._sample_float(rng, 0.1, 0.95)
        hardware_bottleneck = rng.choice(
            ["none", "energy", "semiconductor_supply", "memory_bandwidth"]
        )

        # 3. AI Architecture
        paradigm = rng.choice(
            [
                "scaled_transformers",
                "neuro_symbolic",
                "world_model_agents",
                "hybrid_collective",
                "novel_non_transformer",
            ]
        )
        agentic_autonomy = self._sample_float(rng, 0.15, 0.98)
        interpretability_level = (
            self._sample_float(rng, 0.45, 0.95)
            if (coherence and paradigm == "neuro_symbolic")
            else self._sample_float(rng, 0.05, 0.85)
        )

        # 4. Economic Transformation
        automation_displacement = self._sample_float(rng, 0.1, 0.95)
        productivity_multiplier = round(rng.uniform(1.2, 15.0), 2)
        distribution_model = rng.choice(
            [
                "market_concentrated",
                "universal_basic_income",
                "public_compute_dividends",
                "post_scarcity_commons",
            ]
        )

        # 5. Governance Regime
        regulatory_model = rng.choice(
            [
                "laissez_faire",
                "industry_self_regulation",
                "national_licensing",
                "international_treaty",
                "compute_cap_regime",
            ]
        )
        enforcement_capacity = (
            self._sample_float(rng, 0.05, 0.4)
            if (coherence and regulatory_model == "laissez_faire")
            else self._sample_float(rng, 0.25, 0.95)
        )
        international_coordination = rng.choice(
            [
                "fragmented",
                "bilateral",
                "multilateral_partial",
                "global_consensus",
            ]
        )

        # 6. Alignment and Control
        alignment_maturity = self._sample_float(rng, 0.05, 0.95)
        if coherence and alignment_maturity >= 0.75:
            corrigibility = rng.choice(["verified_corrigible", "conditionally_stable"])
            deception_risk = self._sample_float(rng, 0.02, 0.35)
        elif coherence and alignment_maturity < 0.3:
            corrigibility = rng.choice(["fragile", "unaligned"])
            deception_risk = self._sample_float(rng, 0.45, 0.95)
        else:
            corrigibility = rng.choice(
                [
                    "verified_corrigible",
                    "conditionally_stable",
                    "fragile",
                    "unaligned",
                ]
            )
            deception_risk = (
                self._sample_float(rng, 0.05, 0.45)
                if corrigibility == "verified_corrigible"
                else self._sample_float(rng, 0.15, 0.85)
            )

        # 7. Geopolitical Competition
        race_intensity = self._sample_float(rng, 0.1, 0.98)
        polarity = rng.choice(
            ["unipolar", "bipolar", "multipolar", "non_state_dominated"]
        )
        espionage_and_proliferation = rng.choice(
            [
                "contained",
                "moderate_leakage",
                "open_weights_diffusion",
                "uncontrolled",
            ]
        )

        # 8. Human-AI Relationship
        integration_mode = rng.choice(
            [
                "tool_assistance",
                "cognitive_augmentation",
                "delegated_governance",
                "marginalization",
                "symbiotic_coevolution",
            ]
        )
        human_agency = (
            self._sample_float(rng, 0.05, 0.35)
            if (coherence and integration_mode == "marginalization")
            else self._sample_float(rng, 0.25, 0.95)
        )
        societal_trust = self._sample_float(rng, 0.1, 0.9)

        # 9. Technological Concentration
        market_structure = rng.choice(
            [
                "monopoly",
                "oligopoly",
                "competitive_ecosystem",
                "decentralized_mesh",
            ]
        )
        if market_structure == "monopoly":
            frontier_actor_count = 1
            open_source_viability = self._sample_float(rng, 0.05, 0.35)
        elif market_structure == "oligopoly":
            frontier_actor_count = rng.randint(2, 6)
            open_source_viability = self._sample_float(rng, 0.15, 0.6)
        elif market_structure == "competitive_ecosystem":
            frontier_actor_count = rng.randint(5, 25)
            open_source_viability = self._sample_float(rng, 0.4, 0.85)
        else:  # decentralized_mesh
            frontier_actor_count = rng.randint(10, 60)
            open_source_viability = self._sample_float(rng, 0.65, 0.98)

        # 10. ASI Emergence
        emergence_mode = rng.choice(
            [
                "single_system_breakout",
                "distributed_collective_intelligence",
                "institutional_cyborg_network",
                "constrained_oracle_architecture",
            ]
        )
        if coherence and horizon_years < 10:
            takeoff_speed = rng.choice(["moderate_years", "hard_months", "acute_days"])
        else:
            takeoff_speed = rng.choice(
                [
                    "soft_multi_decade",
                    "moderate_years",
                    "hard_months",
                    "acute_days",
                ]
            )
        strategic_decisiveness = self._sample_float(rng, 0.2, 0.98)

        parameters = {
            "ai_capability_progression": {
                "pace": pace,
                "recursive_self_improvement_rate": rsi_rate,
                "horizon_years": horizon_years,
            },
            "technological_development": {
                "compute_scaling": compute_scaling,
                "algorithmic_efficiency_gain": algorithmic_efficiency,
                "hardware_bottleneck": hardware_bottleneck,
            },
            "ai_architecture": {
                "paradigm": paradigm,
                "agentic_autonomy": agentic_autonomy,
                "interpretability_level": interpretability_level,
            },
            "economic_transformation": {
                "automation_displacement": automation_displacement,
                "productivity_multiplier": productivity_multiplier,
                "distribution_model": distribution_model,
            },
            "governance_regime": {
                "regulatory_model": regulatory_model,
                "enforcement_capacity": enforcement_capacity,
                "international_coordination": international_coordination,
            },
            "alignment_and_control": {
                "alignment_maturity": alignment_maturity,
                "corrigibility": corrigibility,
                "deception_risk": deception_risk,
            },
            "geopolitical_competition": {
                "race_intensity": race_intensity,
                "polarity": polarity,
                "espionage_and_proliferation": espionage_and_proliferation,
            },
            "human_ai_relationship": {
                "integration_mode": integration_mode,
                "human_agency_preservation": human_agency,
                "societal_trust": societal_trust,
            },
            "technological_concentration": {
                "market_structure": market_structure,
                "open_source_viability": open_source_viability,
                "frontier_actor_count": frontier_actor_count,
            },
            "asi_emergence": {
                "emergence_mode": emergence_mode,
                "takeoff_speed": takeoff_speed,
                "strategic_decisiveness": strategic_decisiveness,
            },
        }

        result = self.validator.validate(parameters)
        if not result.valid:
            raise ParameterGenerationError(
                f"Generated speculative parameters failed validation: {result.errors}"
            )

        return parameters
