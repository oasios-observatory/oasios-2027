"""Unit tests for analysis/evolutionary_analysis.py."""

from __future__ import annotations

import pytest

from analysis.evolutionary_analysis import (
    analyze_evolutionary_runs,
    extract_fitness_curve,
    extract_lineage_records,
    summarize_candidate_scores,
)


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


class FakeEvolutionRepo:
    def __init__(self, generations_by_exp=None, individuals_by_exp=None):
        self._generations = generations_by_exp or {}
        self._individuals = individuals_by_exp or {}

    def get_generations(self, experiment_id):
        return list(self._generations.get(experiment_id, []))

    def get_individuals(self, experiment_id):
        return list(self._individuals.get(experiment_id, []))


def test_extract_fitness_curve_trajectory_and_fallback():
    meta_with_curve = {
        "population_size": 8,
        "fitness_curve": [
            {
                "generation": 0,
                "best_fitness": 0.4,
                "mean_fitness": 0.25,
                "min_fitness": 0.1,
            },
            {
                "generation": 1,
                "best_fitness": 0.65,
                "mean_fitness": 0.45,
                "min_fitness": 0.2,
            },
            {
                "generation": 2,
                "best_fitness": 0.6,
                "mean_fitness": 0.5,
                "min_fitness": 0.3,
            },
        ],
    }
    curve = extract_fitness_curve(meta_with_curve)
    assert len(curve) == 3
    assert curve[0]["delta_best"] is None
    assert curve[1]["delta_best"] == pytest.approx(0.25, abs=1e-6)
    assert curve[2]["delta_best"] == pytest.approx(-0.05, abs=1e-6)
    assert curve[1]["population_size"] == 8

    fallback_curve = extract_fitness_curve(
        {"best_fitness": 0.75, "evolution_generations": 3}
    )
    assert fallback_curve == [
        {
            "generation": 2,
            "best_fitness": 0.75,
            "mean_fitness": None,
            "min_fitness": None,
            "population_size": None,
            "delta_best": None,
        }
    ]


def test_extract_lineage_records_parent_and_ancestor_depth():
    individuals = [
        {
            "id": "f0",
            "generation": 0,
            "parent_ids": [],
            "fitness": 0.3,
            "operator": "init",
        },
        {
            "id": "f1",
            "generation": 0,
            "parent_ids": [],
            "fitness": 0.35,
            "operator": "init",
        },
        {
            "id": "c1",
            "generation": 1,
            "parent_ids": ["f0", "f1"],
            "fitness": 0.55,
            "operator": "crossover",
        },
        {
            "id": "c2",
            "generation": 2,
            "parent_ids": ["c1"],
            "fitness": 0.8,
            "operator": "mutate",
            "is_candidate": True,
        },
    ]

    nodes = extract_lineage_records({}, individuals)
    by_id = {n["individual_id"]: n for n in nodes}

    assert by_id["f0"]["lineage_depth"] == 0
    assert by_id["f0"]["ancestors"] == []

    assert by_id["c1"]["lineage_depth"] == 1
    assert set(by_id["c1"]["ancestors"]) == {"f0", "f1"}

    assert by_id["c2"]["lineage_depth"] == 2
    assert by_id["c2"]["ancestors"][-1] == "c1"
    assert set(by_id["c2"]["ancestors"]) == {"f0", "f1", "c1"}
    assert by_id["c2"]["selected"] is True


def test_summarize_candidate_scores_and_analyze_evolutionary_runs():
    exp_repo = FakeExperimentRepo(
        [
            {
                "id": "exp-gen-1",
                "name": "Gen Run 1",
                "generation_method": "genetic",
                "random_seed": 200,
            },
            {
                "id": "exp-spec",
                "name": "Spec Run",
                "generation_method": "speculative",
                "random_seed": 200,
            },
        ]
    )
    param_repo = FakeParameterRepo(
        {
            "exp-gen-1": [
                {
                    "id": "ps-pool",
                    "random_seed": 200,
                    "parameters": {"sec": {"x": 1.0}},
                    "generation_metadata": {
                        "stage": "evolution_population",
                        "candidate_fitness_score": 0.99,
                        "best_fitness": 0.99,
                    },
                },
                {
                    "id": "ps-cand",
                    "random_seed": 200,
                    "parameters": {"sec": {"x": 2.5}},
                    "generation_metadata": {
                        "candidate_fitness_score": 0.72,
                        "best_fitness": 0.80,
                        "evolution_generations": 2,
                        "population_size": 6,
                        "index": 0,
                    },
                },
            ],
            "exp-spec": [
                {"id": "ps-spec", "random_seed": 200, "parameters": {"sec": {"x": 5.0}}}
            ],
        }
    )
    evo_repo = FakeEvolutionRepo(
        generations_by_exp={
            "exp-gen-1": [
                {"generation": 0, "best_fitness": 0.5, "population_size": 6},
                {"generation": 1, "best_fitness": 0.8, "population_size": 6},
            ]
        },
        individuals_by_exp={
            "exp-gen-1": [
                {"id": "ind-0", "generation": 0, "parent_ids": [], "fitness": 0.5},
                {
                    "id": "ind-1",
                    "generation": 1,
                    "parent_ids": ["ind-0"],
                    "fitness": 0.8,
                    "is_candidate": True,
                },
            ]
        },
    )

    report = analyze_evolutionary_runs(exp_repo, param_repo, evo_repo, seeds={200})
    assert report["aggregate"]["run_count"] == 2
    assert report["aggregate"]["candidate_count"] == 1
    assert report["aggregate"]["candidate_fitness_mean"] == 0.72
    assert report["aggregate"]["best_fitness_max"] == 0.8

    cand_run = next(r for r in report["runs"] if r["parameter_set_id"] == "ps-cand")
    assert cand_run["candidate_summary"]["fitness_gap_to_best"] == pytest.approx(
        0.08, abs=1e-6
    )
    assert cand_run["candidate_summary"]["selected_lineage_count"] == 1
    assert len(cand_run["fitness_curve"]) == 2
    assert cand_run["lineage"][1]["lineage_depth"] == 1

    direct_summary = summarize_candidate_scores(
        {"candidate_fitness_score": 0.8},
        {"best_fitness": 0.8, "index": 1},
        cand_run["fitness_curve"],
        cand_run["lineage"],
    )
    assert direct_summary["fitness_gap_to_best"] == 0.0
