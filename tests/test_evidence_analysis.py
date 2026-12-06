"""Unit tests for analysis/evidence_analysis.py."""

from __future__ import annotations

import pytest

from analysis.evidence_analysis import (
    analyze_seed200_cold_ablations,
    compute_parameter_delta,
    load_evidence_records,
    summarize_provenance,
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


class FakeSignalRepo:
    def __init__(self, by_param_set=None, by_experiment=None):
        self._by_param_set = by_param_set or {}
        self._by_experiment = by_experiment or {}

    def get_by_parameter_set(self, param_set_id):
        return list(self._by_param_set.get(param_set_id, []))

    def get_by_experiment(self, experiment_id):
        return list(self._by_experiment.get(experiment_id, []))


def test_summarize_provenance_metrics_and_ablation_config():
    signals = [
        {"classification": "academic", "influence_weight": 0.4, "relevance_score": 0.8},
        {"classification": "academic", "influence_weight": 0.6, "relevance_score": 0.9},
        {"classification": "policy", "influence_weight": 0.2, "relevance_score": 0.7},
    ]
    metadata = {"min_relevance": 0.7, "max_signals": 5}
    config = {"signal_classification": "academic", "min_relevance": 0.5}

    summary = summarize_provenance(signals, metadata, config)
    assert summary["signal_count"] == 3
    assert summary["classifications"] == {"academic": 2, "policy": 1}
    assert summary["influence_weight"] == {
        "count": 3,
        "mean": 0.4,
        "sum": 1.2,
        "min": 0.2,
        "max": 0.6,
    }
    assert summary["relevance"] == {
        "count": 3,
        "mean": 0.8,
        "min": 0.7,
        "max": 0.9,
    }
    assert summary["ablation_config"] == {
        "signal_classification": "academic",
        "min_relevance": 0.7,
        "max_signals": 5,
    }


def test_compute_parameter_delta_numeric_and_categorical():
    baseline = {
        "sec.horizon_years": 20.0,
        "sec.zero_base": 0.0,
        "sec.mode": "alpha",
        "sec.stable": "same",
    }
    target = {
        "sec.horizon_years": 14.0,
        "sec.zero_base": 5.0,
        "sec.mode": "beta",
        "sec.stable": "same",
    }

    delta = compute_parameter_delta(target, baseline)
    num = delta["numeric_deltas"]["sec.horizon_years"]
    assert num["baseline"] == 20.0
    assert num["target"] == 14.0
    assert num["delta"] == -6.0
    assert num["abs_delta"] == 6.0
    assert num["rel_change"] == pytest.approx(-0.3, abs=1e-6)

    zero_num = delta["numeric_deltas"]["sec.zero_base"]
    assert zero_num["delta"] == 5.0
    assert zero_num["rel_change"] is None

    assert delta["categorical_shifts"]["sec.mode"] == {
        "baseline": "alpha",
        "target": "beta",
        "changed": True,
    }
    assert delta["categorical_shifts"]["sec.stable"] == {
        "baseline": "same",
        "target": "same",
        "changed": False,
    }


def test_load_evidence_records_filtering_and_signal_repo():
    exp_repo = FakeExperimentRepo(
        [
            {
                "id": "e-cold-200",
                "name": "Cold 200",
                "generation_method": "evidence_based",
                "random_seed": 200,
                "configuration": {"cold": True},
            },
            {
                "id": "e-warm-200",
                "name": "Warm 200",
                "generation_method": "evidence_based",
                "random_seed": 200,
                "configuration": {"cold": False},
            },
            {
                "id": "e-cold-201",
                "name": "Cold 201",
                "generation_method": "genetic",
                "random_seed": 201,
                "configuration": {"cold": True},
            },
        ]
    )
    param_repo = FakeParameterRepo(
        {
            "e-cold-200": [
                {
                    "id": "ps-1",
                    "generation_method": "evidence_based",
                    "random_seed": 200,
                    "parameters": {"dom": {"x": 12.0, "label": "ev"}},
                    "generation_metadata": {"max_signals": 3},
                }
            ],
            "e-warm-200": [
                {
                    "id": "ps-2",
                    "generation_method": "evidence_based",
                    "random_seed": 200,
                    "parameters": {"dom": {"x": 20.0, "label": "warm"}},
                }
            ],
            "e-cold-201": [
                {
                    "id": "ps-pool",
                    "generation_method": "genetic",
                    "random_seed": 201,
                    "parameters": {"dom": {"x": 99.0, "label": "pool"}},
                    "generation_metadata": {"stage": "evolution_population"},
                },
                {
                    "id": "ps-cand",
                    "generation_method": "genetic",
                    "random_seed": 201,
                    "parameters": {"dom": {"x": 8.0, "label": "gen"}},
                },
            ],
        }
    )
    sig_repo = FakeSignalRepo(
        by_param_set={
            "ps-1": [
                {
                    "classification": "paper",
                    "influence_weight": 0.5,
                    "relevance_score": 0.85,
                },
            ]
        }
    )

    cold_200 = load_evidence_records(
        exp_repo, param_repo, sig_repo, seeds={200}, cold_only=True
    )
    assert len(cold_200) == 1
    assert cold_200[0]["parameter_set_id"] == "ps-1"
    assert cold_200[0]["provenance"]["signal_count"] == 1
    assert cold_200[0]["provenance"]["ablation_config"] == {"max_signals": 3}

    cold_201_gen = load_evidence_records(
        exp_repo, param_repo, sig_repo, seeds={201}, cold_only=True, methods={"genetic"}
    )
    assert [r["parameter_set_id"] for r in cold_201_gen] == ["ps-cand"]


def test_analyze_seed200_cold_ablations():
    exp_repo = FakeExperimentRepo(
        [
            {
                "id": "exp-spec",
                "name": "Spec Cold",
                "generation_method": "speculative",
                "random_seed": 200,
                "configuration": {"cold": True},
            },
            {
                "id": "exp-ev",
                "name": "Ev Cold",
                "generation_method": "evidence_based",
                "random_seed": 200,
                "configuration": {"cold": True},
            },
        ]
    )
    param_repo = FakeParameterRepo(
        {
            "exp-spec": [
                {
                    "id": "ps-spec",
                    "parameters": {"sec": {"horizon": 25.0, "mode": "baseline_mode"}},
                }
            ],
            "exp-ev": [
                {
                    "id": "ps-ev",
                    "parameters": {"sec": {"horizon": 10.0, "mode": "ablated_mode"}},
                }
            ],
        }
    )

    report = analyze_seed200_cold_ablations(
        exp_repo, param_repo, seed=200, cold_only=True, baseline_method="speculative"
    )
    assert report["record_count"] == 2
    assert report["baseline"]["generation_method"] == "speculative"
    assert len(report["runs"]) == 1

    run = report["runs"][0]
    assert run["generation_method"] == "evidence_based"
    assert run["changed_categorical_fields"] == ["sec.mode"]
    assert run["top_numeric_abs_deltas"] == [("sec.horizon", 15.0)]
