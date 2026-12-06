"""Unit tests for analysis/parameter_analysis.py."""

from __future__ import annotations

import json
import math

import pytest

from analysis.parameter_analysis import (
    compare_parameter_regimes,
    extract_numeric_and_categorical,
    flatten_parameters,
    load_parameter_records,
    summarize_categorical,
    summarize_numeric,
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


def test_flatten_and_extract_numeric_vs_categorical():
    payload = {
        "ai_capability_progression": {
            "pace": "steady",
            "horizon_years": 12,
            "recursive_self_improvement_rate": 0.25,
            "is_bounded": True,
            "ignored_null": None,
        },
        "tags": ["b", "a"],
    }

    flat = flatten_parameters(json.dumps(payload))
    assert flat["ai_capability_progression.pace"] == "steady"
    assert flat["ai_capability_progression.horizon_years"] == 12
    assert flat["ai_capability_progression.recursive_self_improvement_rate"] == 0.25
    assert flat["ai_capability_progression.is_bounded"] is True
    assert flat["tags"] == '["b", "a"]'
    assert "ai_capability_progression.ignored_null" not in flat

    numeric, categorical = extract_numeric_and_categorical([flat])
    assert numeric == {
        "ai_capability_progression.horizon_years": [12.0],
        "ai_capability_progression.recursive_self_improvement_rate": [0.25],
    }
    assert categorical["ai_capability_progression.pace"] == ["steady"]
    assert categorical["ai_capability_progression.is_bounded"] == ["true"]
    assert categorical["tags"] == ['["b", "a"]']


def test_summarize_numeric_and_categorical():
    empty_num = summarize_numeric([])
    assert empty_num == {"count": 0}

    single_num = summarize_numeric([5.0])
    assert single_num["count"] == 1
    assert single_num["std"] == 0.0
    assert single_num["iqr"] == 0.0

    series = [10.0, 20.0, 30.0, 40.0]
    stats = summarize_numeric(series)
    assert stats["count"] == 4
    assert stats["mean"] == 25.0
    assert stats["median"] == 25.0
    assert stats["min"] == 10.0
    assert stats["max"] == 40.0
    assert stats["p25"] == 17.5
    assert stats["p75"] == 32.5
    assert stats["iqr"] == 15.0
    assert not math.isnan(stats["mean"])

    cat_stats = summarize_categorical(["fast", "slow", "fast"])
    assert cat_stats["count"] == 3
    assert cat_stats["unique"] == 2
    assert cat_stats["mode"] == "fast"
    assert cat_stats["distribution"]["fast"]["count"] == 2
    assert cat_stats["distribution"]["fast"]["share"] == pytest.approx(2 / 3, abs=1e-6)


def test_load_parameter_records_excludes_population_pool_and_supports_filters():
    exp_repo = FakeExperimentRepo(
        [
            {
                "id": "exp-spec",
                "generation_method": "speculative",
                "random_seed": 200,
                "configuration": {"cold": True},
            },
            {
                "id": "exp-ev",
                "generation_method": "evidence_based",
                "random_seed": 200,
                "configuration": {"cold": False},
            },
            {
                "id": "exp-gen",
                "generation_method": "genetic",
                "random_seed": 201,
                "configuration": {"cold": True},
            },
        ]
    )
    param_repo = FakeParameterRepo(
        {
            "exp-spec": [
                {
                    "id": "ps-spec-1",
                    "generation_method": "speculative",
                    "random_seed": 200,
                    "parameters": {"domain": {"score": 10.0, "regime": "alpha"}},
                }
            ],
            "exp-ev": [
                {
                    "id": "ps-ev-1",
                    "generation_method": "evidence_based",
                    "random_seed": 200,
                    "parameters": {"domain": {"score": 20.0, "regime": "beta"}},
                }
            ],
            "exp-gen": [
                {
                    "id": "ps-pool-row",
                    "generation_method": "genetic",
                    "random_seed": 201,
                    "parameters": {"domain": {"score": 999.0, "regime": "pool"}},
                    "generation_metadata": {"stage": "evolution_population"},
                },
                {
                    "id": "ps-gen-candidate",
                    "generation_method": "genetic",
                    "random_seed": 201,
                    "parameters": {"domain": {"score": 30.0, "regime": "beta"}},
                    "generation_metadata": {"candidate_fitness_score": 0.9},
                },
            ],
        }
    )

    all_grouped = load_parameter_records(exp_repo, param_repo)
    assert [r["parameter_set_id"] for r in all_grouped["genetic"]] == [
        "ps-gen-candidate"
    ]

    seed_200 = load_parameter_records(exp_repo, param_repo, seeds={200})
    assert set(seed_200.keys()) == {"speculative", "evidence_based"}

    cold_only = load_parameter_records(exp_repo, param_repo, cold_only=True)
    assert set(cold_only.keys()) == {"speculative", "genetic"}


def test_compare_parameter_regimes_pairwise_deltas():
    exp_repo = FakeExperimentRepo(
        [
            {"id": "e1", "generation_method": "speculative", "random_seed": 200},
            {"id": "e2", "generation_method": "speculative", "random_seed": 201},
            {"id": "e3", "generation_method": "evidence_based", "random_seed": 200},
            {"id": "e4", "generation_method": "evidence_based", "random_seed": 201},
        ]
    )
    param_repo = FakeParameterRepo(
        {
            "e1": [{"id": "p1", "parameters": {"sec": {"val": 10.0, "mode": "a"}}}],
            "e2": [{"id": "p2", "parameters": {"sec": {"val": 20.0, "mode": "a"}}}],
            "e3": [{"id": "p3", "parameters": {"sec": {"val": 25.0, "mode": "b"}}}],
            "e4": [{"id": "p4", "parameters": {"sec": {"val": 35.0, "mode": "b"}}}],
        }
    )

    report = compare_parameter_regimes(
        exp_repo, param_repo, baseline_method="speculative"
    )
    assert report["methods"]["speculative"]["record_count"] == 2
    assert report["methods"]["evidence_based"]["record_count"] == 2

    comp = report["comparisons_vs_baseline"]["evidence_based_vs_speculative"]
    num_delta = comp["numeric_deltas"]["sec.val"]
    assert num_delta["mean_delta"] == 15.0
    assert num_delta["median_delta"] == 15.0
    assert num_delta["iqr_ratio"] == 1.0

    mode_shift = comp["categorical_mode_shifts"]["sec.mode"]
    assert mode_shift == {
        "baseline_mode": "a",
        "other_mode": "b",
        "mode_changed": True,
    }
