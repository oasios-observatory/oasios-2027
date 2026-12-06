"""Unit tests for analysis/diversity_analysis.py and analysis/novelty_analysis.py."""

from __future__ import annotations

import json

import pytest

from analysis.diversity_analysis import (
    compute_numeric_spread,
    compute_regime_diversity,
    shannon_entropy,
)
from analysis.novelty_analysis import score_parameter_novelty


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


class FakeScenarioRepo:
    def __init__(self, scenarios):
        self._scenarios = scenarios

    def get_all(self):
        return list(self._scenarios)


def test_shannon_entropy_and_numeric_spread():
    assert shannon_entropy([]) == 0.0
    assert shannon_entropy(["a", "a", "a"]) == 0.0
    assert shannon_entropy(["a", "b"]) == pytest.approx(1.0, abs=1e-6)

    empty_spread = compute_numeric_spread([])
    assert empty_spread == {"count": 0, "range": None, "stdev": None, "cv": None}

    single_spread = compute_numeric_spread([5.0])
    assert single_spread == {"count": 1, "range": 0.0, "stdev": 0.0, "cv": 0.0}

    multi_spread = compute_numeric_spread([10.0, 20.0])
    assert multi_spread["count"] == 2
    assert multi_spread["range"] == pytest.approx(10.0, abs=1e-6)
    assert multi_spread["stdev"] == pytest.approx(7.071068, abs=1e-5)
    assert multi_spread["cv"] == pytest.approx(7.071068 / 15.0, abs=1e-5)


def test_compute_regime_diversity_with_json_params_and_filters():
    exp_repo = FakeExperimentRepo(
        [
            {
                "id": "exp-1",
                "generation_method": "speculative",
                "random_seed": 100,
                "configuration": {"cold": True},
            },
            {
                "id": "exp-2",
                "generation_method": "speculative",
                "random_seed": 100,
                "configuration": {"cold": True},
            },
            {
                "id": "exp-3",
                "generation_method": "evidence_based",
                "random_seed": 100,
                "configuration": {"cold": True},
            },
            {
                "id": "exp-warm",
                "generation_method": "speculative",
                "random_seed": 100,
                "configuration": {"cold": False},
            },
        ]
    )
    param_repo = FakeParameterRepo(
        {
            "exp-1": [
                {
                    "id": "ps-1",
                    "random_seed": 100,
                    "parameters": json.dumps(
                        {"regime": {"risk": 0.2, "stance": "cautious"}}
                    ),
                }
            ],
            "exp-2": [
                {
                    "id": "ps-2",
                    "random_seed": 100,
                    "parameters": {"regime": {"risk": 0.6, "stance": "bold"}},
                }
            ],
            "exp-3": [
                {
                    "id": "ps-3",
                    "random_seed": 100,
                    "parameters": {
                        "regime": {"risk": 0.4, "stance": "cautious", "extra": 9.0}
                    },
                }
            ],
            "exp-warm": [
                {
                    "id": "ps-warm",
                    "random_seed": 100,
                    "parameters": {"regime": {"risk": 0.9, "stance": "warm_only"}},
                }
            ],
        }
    )

    div = compute_regime_diversity(exp_repo, param_repo, seeds={100}, cold_only=True)
    assert div["total_record_count"] == 3
    assert div["total_parameter_keys"] == 3
    assert set(div["cohorts"].keys()) == {"speculative", "evidence_based"}

    spec = div["cohorts"]["speculative"]
    assert spec["record_count"] == 2
    assert spec["key_coverage"]["covered_keys"] == 2
    assert spec["key_coverage"]["coverage_ratio"] == pytest.approx(2 / 3, abs=1e-6)
    assert spec["categorical_diversity"]["regime.stance"][
        "shannon_entropy"
    ] == pytest.approx(1.0, abs=1e-6)

    ev = div["cohorts"]["evidence_based"]
    assert ev["record_count"] == 1
    assert ev["key_coverage"]["covered_keys"] == 3
    assert ev["key_coverage"]["coverage_ratio"] == pytest.approx(1.0, abs=1e-6)


def test_score_parameter_novelty_with_and_without_scenarios():
    exp_repo = FakeExperimentRepo(
        [
            {
                "id": "exp-s1",
                "name": "Spec 1",
                "generation_method": "speculative",
                "random_seed": 200,
            },
            {
                "id": "exp-s2",
                "name": "Spec 2",
                "generation_method": "speculative",
                "random_seed": 200,
            },
            {
                "id": "exp-e1",
                "name": "Ev 1",
                "generation_method": "evidence_based",
                "random_seed": 200,
            },
        ]
    )
    param_repo = FakeParameterRepo(
        {
            "exp-s1": [
                {
                    "id": "ps-s1",
                    "random_seed": 200,
                    "parameters": {"x": 10.0, "tier": "base"},
                }
            ],
            "exp-s2": [
                {
                    "id": "ps-s2",
                    "random_seed": 200,
                    "parameters": {"x": 12.0, "tier": "base"},
                }
            ],
            "exp-e1": [
                {
                    "id": "ps-e1",
                    "random_seed": 200,
                    "parameters": {"x": 50.0, "tier": "frontier"},
                }
            ],
        }
    )
    scen_repo = FakeScenarioRepo(
        [
            {
                "id": "sc-s1",
                "experiment_id": "exp-s1",
                "quality_score": 0.5,
                "regime": "steady",
            },
            {
                "id": "sc-s2",
                "experiment_id": "exp-s2",
                "quality_score": 0.6,
                "regime": "steady",
            },
            {
                "id": "sc-e1",
                "experiment_id": "exp-e1",
                "quality_score": 0.95,
                "regime": "rupture",
            },
        ]
    )

    param_only = score_parameter_novelty(
        exp_repo, param_repo, reference_method="speculative"
    )
    assert param_only["total_scored_records"] == 3
    assert param_only["records"][0]["parameter_set_id"] == "ps-e1"
    assert param_only["records"][0]["categorical_unseen_rate"] == pytest.approx(
        1.0, abs=1e-6
    )
    assert "tier" in param_only["records"][0]["unseen_categorical_keys"]
    assert param_only["records"][0]["scenario_novelty"]["scenario_count"] == 0

    with_scen = score_parameter_novelty(
        exp_repo, param_repo, scenario_repo=scen_repo, reference_method="speculative"
    )
    top = with_scen["records"][0]
    assert top["parameter_set_id"] == "ps-e1"
    assert top["scenario_novelty"]["scenario_count"] == 1
    assert top["scenario_novelty"]["scenario_unseen_rate"] == pytest.approx(
        1.0, abs=1e-6
    )
    assert "regime" in top["scenario_novelty"]["unseen_scenario_keys"]
    assert top["novelty_score"] == pytest.approx(
        0.5 * top["parameter_novelty"]
        + 0.5 * top["scenario_novelty"]["scenario_novelty"],
        abs=1e-6,
    )
