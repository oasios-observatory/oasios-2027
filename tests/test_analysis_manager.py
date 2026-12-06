"""Unit tests for analysis/analysis_manager.py."""

from __future__ import annotations

import pytest

from analysis.analysis_manager import AnalysisManager


class FakeExperimentRepo:
    def __init__(self, records):
        self._records = records

    def get_all(self):
        return list(self._records)


class FakeParameterRepo:
    def __init__(self, by_experiment):
        self._by_experiment = by_experiment

    def get_by_experiment(self, experiment_id):
        return list(self._by_experiment.get(experiment_id, []))


class FakeSignalRepo:
    def __init__(self, by_param_set=None):
        self._by_param_set = by_param_set or {}

    def get_by_parameter_set(self, param_set_id):
        return list(self._by_param_set.get(param_set_id, []))


class FakeScenarioRepo:
    def __init__(self, scenarios):
        self._scenarios = scenarios

    def get_all(self):
        return list(self._scenarios)


class FakeEvolutionRepo:
    def __init__(self, generations_by_exp=None, individuals_by_exp=None):
        self._generations = generations_by_exp or {}
        self._individuals = individuals_by_exp or {}

    def get_generations(self, experiment_id):
        return list(self._generations.get(experiment_id, []))

    def get_individuals(self, experiment_id):
        return list(self._individuals.get(experiment_id, []))


def _build_manager():
    exp_repo = FakeExperimentRepo(
        [
            {
                "id": "exp-spec-200",
                "name": "Spec 200",
                "generation_method": "speculative",
                "random_seed": 200,
                "configuration": {"cold": True},
            },
            {
                "id": "exp-ev-200",
                "name": "Evidence 200",
                "generation_method": "evidence_based",
                "random_seed": 200,
                "configuration": {"cold": True},
            },
            {
                "id": "exp-gen-200",
                "name": "Genetic 200",
                "generation_method": "genetic",
                "random_seed": 200,
                "configuration": {"cold": True},
            },
        ]
    )
    param_repo = FakeParameterRepo(
        {
            "exp-spec-200": [
                {
                    "id": "ps-spec",
                    "random_seed": 200,
                    "parameters": {"sec": {"horizon": 20.0, "mode": "baseline"}},
                }
            ],
            "exp-ev-200": [
                {
                    "id": "ps-ev",
                    "random_seed": 200,
                    "parameters": {"sec": {"horizon": 12.0, "mode": "ablated"}},
                    "generation_metadata": {"min_relevance": 0.7},
                }
            ],
            "exp-gen-200": [
                {
                    "id": "ps-gen",
                    "random_seed": 200,
                    "parameters": {"sec": {"horizon": 15.0, "mode": "evolved"}},
                    "generation_metadata": {
                        "candidate_fitness_score": 0.85,
                        "best_fitness": 0.90,
                        "evolution_generations": 2,
                        "population_size": 4,
                    },
                }
            ],
        }
    )
    signal_repo = FakeSignalRepo(
        by_param_set={
            "ps-ev": [
                {
                    "classification": "academic",
                    "influence_weight": 0.6,
                    "relevance_score": 0.85,
                }
            ]
        }
    )
    scenario_repo = FakeScenarioRepo(
        [
            {"id": "sc-1", "experiment_id": "exp-spec-200", "quality_score": 0.7},
            {"id": "sc-2", "experiment_id": "exp-ev-200", "quality_score": 0.85},
        ]
    )
    evo_repo = FakeEvolutionRepo(
        generations_by_exp={
            "exp-gen-200": [
                {"generation": 0, "best_fitness": 0.6, "population_size": 4},
                {"generation": 1, "best_fitness": 0.9, "population_size": 4},
            ]
        },
        individuals_by_exp={
            "exp-gen-200": [
                {"id": "i0", "generation": 0, "parent_ids": [], "fitness": 0.6},
                {
                    "id": "i1",
                    "generation": 1,
                    "parent_ids": ["i0"],
                    "fitness": 0.9,
                    "is_candidate": True,
                },
            ]
        },
    )
    return AnalysisManager(
        experiment_repo=exp_repo,
        parameter_repo=param_repo,
        signal_repo=signal_repo,
        scenario_repo=scenario_repo,
        evolution_repo=evo_repo,
    )


def test_manager_delegates_to_submodules():
    mgr = _build_manager()

    regimes = mgr.compare_regimes(seeds={200}, cold_only=True)
    assert set(regimes["methods"].keys()) == {
        "speculative",
        "evidence_based",
        "genetic",
    }

    ev_records = mgr.load_evidence(
        seeds={200}, cold_only=True, methods={"evidence_based"}
    )
    assert len(ev_records) == 1
    assert ev_records[0]["parameter_set_id"] == "ps-ev"

    ablations = mgr.analyze_evidence_ablations(
        seed=200, cold_only=True, baseline_method="speculative"
    )
    assert ablations["record_count"] == 3
    assert ablations["baseline"]["generation_method"] == "speculative"
    assert len(ablations["runs"]) == 2

    evo = mgr.analyze_evolution(seeds={200})
    assert evo["aggregate"]["candidate_count"] == 1
    assert evo["aggregate"]["best_fitness_max"] == pytest.approx(0.9, abs=1e-6)

    div = mgr.analyze_diversity(seeds={200}, cold_only=True)
    assert div["total_record_count"] == 3
    assert set(div["cohorts"].keys()) == {"speculative", "evidence_based", "genetic"}

    nov = mgr.score_novelty(reference_method="speculative", seeds={200}, cold_only=True)
    assert nov["total_scored_records"] == 3
    assert nov["records"][0]["generation_method"] != "speculative"

    cohorts = mgr.compare_cohorts(
        baseline_cohort="speculative", seeds={200}, cold_only=True
    )
    assert cohorts["baseline_cohort"] == "speculative"
    assert "evidence_based_vs_speculative" in cohorts["comparisons_vs_baseline"]


def test_manager_run_full_report():
    mgr = _build_manager()
    report = mgr.run_full_report(
        seeds=[200], cold_only=True, baseline_method="speculative"
    )

    assert report["filters"] == {
        "seeds": [200],
        "cold_only": True,
        "baseline_method": "speculative",
    }
    assert "regimes" in report
    assert "cohorts" in report
    assert "diversity" in report
    assert "novelty" in report
    assert "evolution" in report
    assert (
        report["cohorts"]["cohorts"]["evidence_based"]["provenance"]["total_signals"]
        == 1
    )
    assert (
        report["cohorts"]["cohorts"]["evidence_based"]["scenarios"]["scenario_count"]
        == 1
    )
