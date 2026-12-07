"""OASIOS — Deterministic Fitness Evaluation for Parameter Configurations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional, Sequence


_DEFAULT_NUMERIC_BOUNDS: dict[tuple[str, str], tuple[float, float]] = {
    ("ai_capability_progression", "recursive_self_improvement_rate"): (0.0, 1.0),
    ("ai_capability_progression", "horizon_years"): (1.0, 50.0),
    ("technological_development", "algorithmic_efficiency_gain"): (0.0, 1.0),
    ("ai_architecture", "agentic_autonomy"): (0.0, 1.0),
    ("ai_architecture", "interpretability_level"): (0.0, 1.0),
    ("economic_transformation", "automation_displacement"): (0.0, 1.0),
    ("economic_transformation", "productivity_multiplier"): (1.0, 20.0),
    ("governance_regime", "enforcement_capacity"): (0.0, 1.0),
    ("alignment_and_control", "alignment_maturity"): (0.0, 1.0),
    ("alignment_and_control", "deception_risk"): (0.0, 1.0),
    ("geopolitical_competition", "race_intensity"): (0.0, 1.0),
    ("human_ai_relationship", "human_agency_preservation"): (0.0, 1.0),
    ("human_ai_relationship", "societal_trust"): (0.0, 1.0),
    ("technological_concentration", "open_source_viability"): (0.0, 1.0),
    ("technological_concentration", "frontier_actor_count"): (1.0, 100.0),
    ("asi_emergence", "strategic_decisiveness"): (0.0, 1.0),
}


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

    def __init__(
        self,
        weights: Optional[FitnessWeights] = None,
        numeric_bounds: Optional[dict[tuple[str, str], tuple[float, float]]] = None,
        empty_regions: Optional[Sequence[dict[str, str]]] = None,
        exploration_weight: float = 0.0,
        matrix_consistency_weight: float = 0.0,
        consistency_matrix: Optional[Any] = None,
    ) -> None:
        self.weights = weights if weights is not None else FitnessWeights()
        self.numeric_bounds = (
            dict(numeric_bounds)
            if numeric_bounds is not None
            else dict(_DEFAULT_NUMERIC_BOUNDS)
        )
        self.empty_regions = list(empty_regions or [])
        self.exploration_weight = max(0.0, min(0.5, float(exploration_weight)))
        self.matrix_consistency_weight = max(
            0.0, min(0.5, float(matrix_consistency_weight))
        )
        self.consistency_matrix = consistency_matrix

    def _normalize_numeric(self, section: str, field_name: str, value: float) -> float:
        low, high = self.numeric_bounds.get((section, field_name), (0.0, 1.0))
        span = high - low
        if span <= 0.0:
            return 0.0
        scaled = (float(value) - low) / span
        return min(1.0, max(0.0, scaled))

    def gower_distance(self, ind_a: dict[str, Any], ind_b: dict[str, Any]) -> float:
        """Compute mixed numeric (min-max scaled) + categorical Gower distance in [0, 1]."""
        diffs: list[float] = []
        for section in sorted(set(ind_a.keys()) & set(ind_b.keys())):
            sec_a = ind_a.get(section)
            sec_b = ind_b.get(section)
            if not isinstance(sec_a, dict) or not isinstance(sec_b, dict):
                continue
            for key in sorted(set(sec_a.keys()) & set(sec_b.keys())):
                va = sec_a[key]
                vb = sec_b[key]
                if (
                    isinstance(va, (int, float))
                    and not isinstance(va, bool)
                    and isinstance(vb, (int, float))
                    and not isinstance(vb, bool)
                ):
                    na = self._normalize_numeric(section, key, float(va))
                    nb = self._normalize_numeric(section, key, float(vb))
                    diffs.append(abs(na - nb))
                elif isinstance(va, str) and isinstance(vb, str):
                    if va == "not_specified" or vb == "not_specified":
                        continue
                    diffs.append(0.0 if va == vb else 1.0)
                elif isinstance(va, bool) and isinstance(vb, bool):
                    diffs.append(0.0 if va == vb else 1.0)
        if not diffs:
            return 0.0
        return sum(diffs) / len(diffs)

    def score_novelty(
        self,
        individual: dict[str, Any],
        reference_population: Optional[Sequence[dict[str, Any]]] = None,
    ) -> float:
        """Mean normalized Gower distance from reference configurations in [0.0, 1.0]."""
        if not reference_population:
            return 0.5
        distances: list[float] = []
        for other in reference_population:
            if other is individual:
                continue
            distances.append(self.gower_distance(individual, other))
        if not distances:
            return 0.5
        return round(min(1.0, max(0.0, sum(distances) / len(distances))), 6)

    def score_diversity(
        self,
        individual: dict[str, Any],
        reference_population: Optional[Sequence[dict[str, Any]]] = None,
    ) -> float:
        """Population-level mean pairwise Gower distance in [0.0, 1.0]."""
        if not reference_population:
            return 0.5
        distances: list[float] = []
        skipped_self = False
        for other in reference_population:
            if other is individual and not skipped_self:
                skipped_self = True
                continue
            distances.append(self.gower_distance(individual, other))
        if not distances:
            return 0.5
        return round(min(1.0, max(0.0, sum(distances) / len(distances))), 6)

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
            if (
                emerg.get("takeoff_speed") == "soft_multi_decade"
                and int(cap.get("horizon_years", 10)) < 10
            ):
                score -= 0.15

        return round(min(1.0, max(0.0, score)), 6)

    @staticmethod
    def score_plausibility(individual: dict[str, Any]) -> float:
        """Balance between capability growth, alignment maturity, and governance."""
        cap = individual.get("ai_capability_progression", {})
        align = individual.get("alignment_and_control", {})
        gov = individual.get("governance_regime", {})

        growth = (
            float(cap.get("recursive_self_improvement_rate", 0.5))
            if isinstance(cap, dict)
            else 0.5
        )
        maturity = (
            float(align.get("alignment_maturity", 0.5))
            if isinstance(align, dict)
            else 0.5
        )
        enforcement = (
            float(gov.get("enforcement_capacity", 0.5))
            if isinstance(gov, dict)
            else 0.5
        )

        balance = 1.0 - abs(growth - 0.5 * (maturity + enforcement))
        return round(min(1.0, max(0.0, balance)), 6)

    @staticmethod
    def score_strategic_significance(individual: dict[str, Any]) -> float:
        """Magnitude of systemic and strategic impact in [0.0, 1.0]."""
        emerg = individual.get("asi_emergence", {})
        econ = individual.get("economic_transformation", {})
        geo = individual.get("geopolitical_competition", {})

        decisiveness = (
            float(emerg.get("strategic_decisiveness", 0.5))
            if isinstance(emerg, dict)
            else 0.5
        )
        displacement = (
            float(econ.get("automation_displacement", 0.5))
            if isinstance(econ, dict)
            else 0.5
        )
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
        novelty = self.score_novelty(
            individual, reference_population=reference_population
        )
        diversity = self.score_diversity(
            individual, reference_population=reference_population
        )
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
        if self.empty_regions and self.exploration_weight > 0.0:
            from analysis.archetype_analysis import underexplored_region_bonus

            bonus = underexplored_region_bonus(individual, self.empty_regions)
            total = (
                1.0 - self.exploration_weight
            ) * total + self.exploration_weight * bonus
        out = {
            "novelty": novelty,
            "diversity": diversity,
            "consistency": consistency,
            "plausibility": plausibility,
            "strategic_significance": strategic,
            "fitness": round(min(1.0, max(0.0, total)), 6),
        }
        if self.consistency_matrix is not None and self.matrix_consistency_weight > 0.0:
            m_ev = self.consistency_matrix.evaluate_parameters(individual)
            m_score = float(m_ev["score"])
            blended = (
                1.0 - self.matrix_consistency_weight
            ) * total + self.matrix_consistency_weight * m_score
            out["matrix_consistency_score"] = m_score
            out["fitness"] = round(min(1.0, max(0.0, blended)), 6)
        return out

    def evaluate_population(
        self,
        population: Sequence[dict[str, Any]],
        archive_population: Optional[Sequence[dict[str, Any]]] = None,
    ) -> list[dict[str, float]]:
        """Evaluate every individual against the population and optional historical archive."""
        ref_pop = list(population) + (
            list(archive_population) if archive_population else []
        )
        return [self.evaluate(ind, reference_population=ref_pop) for ind in population]
