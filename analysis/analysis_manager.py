"""Unified read-only orchestrator for OASIOS analysis modules."""

from __future__ import annotations

from typing import Any

from analysis.comparative_analysis import compare_cohorts
from analysis.diversity_analysis import compute_regime_diversity
from analysis.evidence_analysis import (
    analyze_seed200_cold_ablations,
    load_evidence_records,
)
from analysis.evolutionary_analysis import analyze_evolutionary_runs
from analysis.novelty_analysis import score_parameter_novelty
from analysis.parameter_analysis import compare_parameter_regimes


class AnalysisManager:
    """Read-only facade coordinating regime, evidence, evolution, diversity, novelty, and cohort analysis."""

    def __init__(
        self,
        experiment_repo: Any = None,
        parameter_repo: Any = None,
        signal_repo: Any = None,
        scenario_repo: Any = None,
        evolution_repo: Any = None,
    ) -> None:
        self.experiment_repo = experiment_repo
        self.parameter_repo = parameter_repo
        self.signal_repo = signal_repo
        self.scenario_repo = scenario_repo
        self.evolution_repo = evolution_repo

    def compare_regimes(
        self,
        *,
        experiment_repo: Any = None,
        parameter_repo: Any = None,
        seeds: set[int] | list[int] | None = None,
        cold_only: bool | None = None,
    ) -> dict[str, Any]:
        return compare_parameter_regimes(
            experiment_repo or self.experiment_repo,
            parameter_repo or self.parameter_repo,
            seeds=seeds,
            cold_only=cold_only,
        )

    def load_evidence(
        self,
        *,
        experiment_repo: Any = None,
        parameter_repo: Any = None,
        signal_repo: Any = None,
        seeds: set[int] | list[int] | None = None,
        cold_only: bool | None = None,
        methods: set[str] | list[str] | None = None,
    ) -> list[dict[str, Any]]:
        return load_evidence_records(
            experiment_repo or self.experiment_repo,
            parameter_repo or self.parameter_repo,
            signal_repo if signal_repo is not None else self.signal_repo,
            seeds=seeds,
            cold_only=cold_only,
            methods=methods,
        )

    def analyze_evidence_ablations(
        self,
        *,
        experiment_repo: Any = None,
        parameter_repo: Any = None,
        signal_repo: Any = None,
        seed: int = 200,
        cold_only: bool = True,
        baseline_method: str = "speculative",
    ) -> dict[str, Any]:
        return analyze_seed200_cold_ablations(
            experiment_repo or self.experiment_repo,
            parameter_repo or self.parameter_repo,
            signal_repo if signal_repo is not None else self.signal_repo,
            seed=seed,
            cold_only=cold_only,
            baseline_method=baseline_method,
        )

    def analyze_evolution(
        self,
        *,
        experiment_repo: Any = None,
        parameter_repo: Any = None,
        evolution_repo: Any = None,
        seeds: set[int] | list[int] | None = None,
        experiment_ids: set[str] | list[str] | None = None,
    ) -> dict[str, Any]:
        return analyze_evolutionary_runs(
            experiment_repo or self.experiment_repo,
            parameter_repo or self.parameter_repo,
            evolution_repo if evolution_repo is not None else self.evolution_repo,
            seeds=seeds,
            experiment_ids=experiment_ids,
        )

    def analyze_diversity(
        self,
        *,
        experiment_repo: Any = None,
        parameter_repo: Any = None,
        group_by: str = "generation_method",
        seeds: set[int] | list[int] | None = None,
        cold_only: bool | None = None,
    ) -> dict[str, Any]:
        return compute_regime_diversity(
            experiment_repo or self.experiment_repo,
            parameter_repo or self.parameter_repo,
            group_by=group_by,
            seeds=seeds,
            cold_only=cold_only,
        )

    def score_novelty(
        self,
        *,
        experiment_repo: Any = None,
        parameter_repo: Any = None,
        scenario_repo: Any = None,
        reference_method: str | None = "speculative",
        seeds: set[int] | list[int] | None = None,
        cold_only: bool | None = None,
        top_k_drivers: int = 5,
    ) -> dict[str, Any]:
        return score_parameter_novelty(
            experiment_repo or self.experiment_repo,
            parameter_repo or self.parameter_repo,
            scenario_repo if scenario_repo is not None else self.scenario_repo,
            reference_method=reference_method,
            seeds=seeds,
            cold_only=cold_only,
            top_k_drivers=top_k_drivers,
        )

    def compare_cohorts(
        self,
        *,
        experiment_repo: Any = None,
        parameter_repo: Any = None,
        signal_repo: Any = None,
        scenario_repo: Any = None,
        cohort_fields: tuple[str, ...] = ("generation_method",),
        baseline_cohort: str | None = "speculative",
        seeds: set[int] | list[int] | None = None,
        cold_only: bool | None = None,
    ) -> dict[str, Any]:
        return compare_cohorts(
            experiment_repo or self.experiment_repo,
            parameter_repo or self.parameter_repo,
            signal_repo if signal_repo is not None else self.signal_repo,
            scenario_repo if scenario_repo is not None else self.scenario_repo,
            cohort_fields=cohort_fields,
            baseline_cohort=baseline_cohort,
            seeds=seeds,
            cold_only=cold_only,
        )

    def run_full_report(
        self,
        *,
        seeds: set[int] | list[int] | None = None,
        cold_only: bool | None = None,
        baseline_method: str = "speculative",
    ) -> dict[str, Any]:
        """Run a consolidated read-only analysis suite across active repositories."""
        return {
            "filters": {
                "seeds": sorted(seeds) if seeds is not None else None,
                "cold_only": cold_only,
                "baseline_method": baseline_method,
            },
            "regimes": self.compare_regimes(seeds=seeds, cold_only=cold_only),
            "cohorts": self.compare_cohorts(
                baseline_cohort=baseline_method,
                seeds=seeds,
                cold_only=cold_only,
            ),
            "diversity": self.analyze_diversity(seeds=seeds, cold_only=cold_only),
            "novelty": self.score_novelty(
                reference_method=baseline_method,
                seeds=seeds,
                cold_only=cold_only,
            ),
            "evolution": self.analyze_evolution(seeds=seeds),
        }


__all__ = [
    "AnalysisManager",
]
