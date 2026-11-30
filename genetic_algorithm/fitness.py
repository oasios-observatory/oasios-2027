"""OASIOS — Deterministic Fitness Evaluation for Parameter Configurations."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Optional, Sequence


@dataclass(frozen=True)
class FitnessWeights:
    """Weights across explicit, reproducible fitness criteria."""

    novelty: float = 0.25
    diversity: float = 0.25
    consistency: float = 0.20
    plausibility: float = 0.15
    strategic_significance: float = 0.15

    def normalized(self) -> tuple[float, float, float, float, float]:
        raw = (
            max(0.0, float(self.novelty)),
            max(0.0, float(self.diversity)),
            max(0.0, float(self.consistency)),
            max(0.0, float(self.plausibility)),
            max(0.0, float(self.strategic_significance)),
        )
        total = sum(raw)
        if total <= 0.0:
            return 0.2, 0.2, 0.2, 0.2, 0.2
        return tuple(w / total for w in raw)  # type: ignore[return-value]


class FitnessEvaluator:
    """Computes reproducible multi-criteria fitness scores over parameter sets."""

    def __init__(self, weights: Optional[FitnessWeights] = None) -> None:
        self.weights = weights if weights is not None else FitnessWeights()

    @staticmethod
    def _extract_numeric_vector(params: dict[str, Any]) -> list[float]:
        values: list[float] = []
        for section_val in params.values():
            if not isinstance(section_val, dict):
                continue
            for key in sorted(section_val.keys()):
                field_val = section_val[key]
                if isinstance(field_val, (int, float)) and not isinstance(field_val, bool):
                    values.append(float(field_val))
        return values

    @staticmethod
    def _euclidean_distance(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
        if not vec_a or not vec_b or len(vec_a) != len(vec_b):
            return 0.0
        sq_sum = sum((a - b) ** 2 for a, b in zip(vec_a, vec_b))
        return math.sqrt(sq_sum) / math.sqrt(len(vec_a))

    def score_novelty(
        self,
        individual: dict[str, Any],
        reference_population: Optional[Sequence[dict[str, Any]]] = None,
    ) -> float:
        """Mean normalized distance from reference configurations in [0.0, 1.0]."""
        if not reference_population:
            return 0.5
        vec = self._extract_numeric_vector(individual)
        if not vec:
            return 0.0
        distances: list[float] = []
        for other in reference_population:
            if other is individual:
                continue
            other_vec = self._extract_numeric_vector(other)
            if len(other_vec) == len(vec):
                distances.append(min(1.0, self._euclidean_distance(vec, other_vec)))
        if not distances:
            return 0.5
        return round(min(1.0, max(0.0, sum(distances) / len(distances))), 6)

    def score_diversity(self, individual: dict[str, Any]) -> float:
        """Within-individual spread across bounded numeric traits in [0.0, 1.0]."""
        vec = self._extract_numeric_vector(individual)
        if len(vec) < 2:
            return 0.0
        clamped = [min(1.0, max(0.0, x)) for x in vec]
        mean_val = sum(clamped) / len(clamped)
        variance = sum((x - mean_val) ** 2 for x in clamped) / len(clamped)
        # Max variance on [0, 1] is 0.25 (two values at 0 and 1).
        return round(min(1.0, max(0.0, variance / 0.25)), 6)

    @staticmethod
    def score_consistency(individual: dict[str, Any]) -> float:
        """Structural and domain coherence score in [0.0, 1.0]."""
        score = 1.0
        conc = individual.get("technological_concentration", {})
        align = individual.get("alignment_and_control", {})
        cap = individual.get("ai_capability_progression", {})
        emerg = individual.get("asi_emergence", {})

        if isinstance(conc, dict):
            market = conc.get("market_structure")
            actors = conc.get("frontier_actor_count")
            if isinstance(actors, int):
                if market == "monopoly" and actors > 2:
                    score -= 0.35
                elif market == "decentralized_mesh" and actors < 3:
                    score -= 0.35

        if isinstance(align, dict):
            corrigibility = align.get("corrigibility")
            deception = align.get("deception_risk")
            if (
                corrigibility == "verified_corrigible"
                and isinstance(deception, (int, float))
                and not isinstance(deception, bool)
                and float(deception) > 0.5
            ):
                score -= 0.35

        if isinstance(cap, dict) and isinstance(emerg, dict):
            if emerg.get("takeoff_speed") == "soft_multi_decade" and int(cap.get("horizon_years", 10)) < 10:
                score -= 0.15

        return round(min(1.0, max(0.0, score)), 6)

    @staticmethod
    def score_plausibility(individual: dict[str, Any]) -> float:
        """Balance between capability growth, alignment maturity, and governance."""
        cap = individual.get("ai_capability_progression", {})
        align = individual.get("alignment_and_control", {})
        gov = individual.get("governance_regime", {})

        growth = float(cap.get("recursive_self_improvement_rate", 0.5)) if isinstance(cap, dict) else 0.5
        maturity = float(align.get("alignment_maturity", 0.5)) if isinstance(align, dict) else 0.5
        enforcement = float(gov.get("enforcement_capacity", 0.5)) if isinstance(gov, dict) else 0.5

        balance = 1.0 - abs(growth - 0.5 * (maturity + enforcement))
        return round(min(1.0, max(0.0, balance)), 6)

    @staticmethod
    def score_strategic_significance(individual: dict[str, Any]) -> float:
        """Magnitude of systemic and strategic impact in [0.0, 1.0]."""
        emerg = individual.get("asi_emergence", {})
        econ = individual.get("economic_transformation", {})
        geo = individual.get("geopolitical_competition", {})

        decisiveness = float(emerg.get("strategic_decisiveness", 0.5)) if isinstance(emerg, dict) else 0.5
        displacement = float(econ.get("automation_displacement", 0.5)) if isinstance(econ, dict) else 0.5
        race = float(geo.get("race_intensity", 0.5)) if isinstance(geo, dict) else 0.5

        combined = (decisiveness + displacement + race) / 3.0
        return round(min(1.0, max(0.0, combined)), 6)

    def evaluate(
        self,
        individual: dict[str, Any],
        reference_population: Optional[Sequence[dict[str, Any]]] = None,
    ) -> dict[str, float]:
        """Compute individual fitness sub-scores and weighted total fitness."""
        w_nov, w_div, w_con, w_pla, w_str = self.weights.normalized()
        novelty = self.score_novelty(individual, reference_population=reference_population)
        diversity = self.score_diversity(individual)
        consistency = self.score_consistency(individual)
        plausibility = self.score_plausibility(individual)
        strategic = self.score_strategic_significance(individual)

        total = (
            w_nov * novelty
            + w_div * diversity
            + w_con * consistency
            + w_pla * plausibility
            + w_str * strategic
        )
        return {
            "novelty": novelty,
            "diversity": diversity,
            "consistency": consistency,
            "plausibility": plausibility,
            "strategic_significance": strategic,
            "fitness": round(min(1.0, max(0.0, total)), 6),
        }

    def evaluate_population(
        self,
        population: Sequence[dict[str, Any]],
    ) -> list[dict[str, float]]:
        """Evaluate every individual in a population against the rest of the population."""
        return [
            self.evaluate(ind, reference_population=population)
            for ind in population
        ]