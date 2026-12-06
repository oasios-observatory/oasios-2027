"""Evaluates scenario novelty."""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from typing import Any

from analysis.diversity_analysis import (
    _flatten_grouped_records,
    _normalize_record_params,
)
from analysis.parameter_analysis import (
    _get_field,
    extract_numeric_and_categorical,
    load_parameter_records,
)

_SCENARIO_NUMERIC_KEYS = (
    "quality_score",
    "coherence_score",
    "plausibility_score",
    "novelty_score",
    "score",
)
_SCENARIO_CATEGORICAL_KEYS = (
    "regime",
    "category",
    "classification",
    "domain",
    "trajectory_type",
)


def _finite_float(val: Any) -> float | None:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        fval = float(val)
        if math.isfinite(fval):
            return fval
    return None


def _build_reference_stats(
    ref_params_list: list[dict[str, Any]],
) -> tuple[dict[str, tuple[float, float]], dict[str, set[str]]]:
    num_cols, cat_cols = extract_numeric_and_categorical(ref_params_list)

    num_stats: dict[str, tuple[float, float]] = {}
    for key, vals in num_cols.items():
        finite_vals = [f for v in vals if (f := _finite_float(v)) is not None]
        if finite_vals:
            mean_v = statistics.mean(finite_vals)
            sd_v = statistics.stdev(finite_vals) if len(finite_vals) >= 2 else 0.0
            num_stats[key] = (mean_v, sd_v)

    cat_seen: dict[str, set[str]] = {}
    for key, vals in cat_cols.items():
        cat_seen[key] = {str(v) for v in vals}

    return num_stats, cat_seen


def _load_scenarios_by_experiment(scenario_repo: Any) -> dict[str, list[Any]]:
    grouped: dict[str, list[Any]] = defaultdict(list)
    if scenario_repo is None or not hasattr(scenario_repo, "get_all"):
        return grouped
    rows = scenario_repo.get_all()
    if not isinstance(rows, list):
        return grouped
    for row in rows:
        exp_id = _get_field(row, "experiment_id", "exp_id")
        if exp_id is not None:
            grouped[str(exp_id)].append(row)
    return grouped


def _extract_scenario_features(
    scenarios: list[Any],
) -> tuple[dict[str, list[float]], dict[str, list[str]]]:
    num_vals: dict[str, list[float]] = defaultdict(list)
    cat_vals: dict[str, list[str]] = defaultdict(list)
    for scen in scenarios:
        for key in _SCENARIO_NUMERIC_KEYS:
            val = _finite_float(_get_field(scen, key))
            if val is not None:
                num_vals[key].append(val)
        for key in _SCENARIO_CATEGORICAL_KEYS:
            val = _get_field(scen, key)
            if val is not None and str(val) != "":
                cat_vals[key].append(str(val))
    return num_vals, cat_vals


def _build_scenario_reference_stats(
    ref_scenarios: list[Any],
) -> tuple[dict[str, tuple[float, float]], dict[str, set[str]]]:
    num_cols, cat_cols = _extract_scenario_features(ref_scenarios)
    num_stats: dict[str, tuple[float, float]] = {}
    for key, vals in num_cols.items():
        if vals:
            mean_v = statistics.mean(vals)
            sd_v = statistics.stdev(vals) if len(vals) >= 2 else 0.0
            num_stats[key] = (mean_v, sd_v)
    cat_seen: dict[str, set[str]] = {k: set(v) for k, v in cat_cols.items()}
    return num_stats, cat_seen


def _score_scenarios_for_experiment(
    scenarios: list[Any],
    scen_num_stats: dict[str, tuple[float, float]],
    scen_cat_seen: dict[str, set[str]],
) -> dict[str, Any]:
    if not scenarios:
        return {
            "scenario_count": 0,
            "mean_scenario_z": 0.0,
            "scenario_unseen_rate": 0.0,
            "unseen_scenario_keys": [],
            "scenario_novelty": 0.0,
        }

    num_cols, cat_cols = _extract_scenario_features(scenarios)
    z_scores: list[float] = []
    for key, (mean_v, sd_v) in scen_num_stats.items():
        vals = num_cols.get(key, [])
        if not vals:
            continue
        rec_mean = statistics.mean(vals)
        if sd_v > 1e-12:
            z_scores.append(abs(rec_mean - mean_v) / sd_v)
        else:
            denom = abs(mean_v) if abs(mean_v) > 1e-12 else 1.0
            z_scores.append(abs(rec_mean - mean_v) / denom)

    checked = 0
    unseen = 0
    unseen_keys: list[str] = []
    for key, seen_vals in sorted(scen_cat_seen.items()):
        vals = cat_cols.get(key, [])
        if not vals:
            continue
        checked += len(vals)
        key_unseen = [v for v in vals if v not in seen_vals]
        unseen += len(key_unseen)
        if key_unseen:
            unseen_keys.append(key)

    mean_z = statistics.mean(z_scores) if z_scores else 0.0
    unseen_rate = (unseen / checked) if checked > 0 else 0.0
    scen_novelty = mean_z + unseen_rate

    return {
        "scenario_count": len(scenarios),
        "mean_scenario_z": round(mean_z, 6),
        "scenario_unseen_rate": round(unseen_rate, 6),
        "unseen_scenario_keys": unseen_keys,
        "scenario_novelty": round(scen_novelty, 6),
    }


def score_parameter_novelty(
    experiment_repo: Any,
    parameter_repo: Any,
    scenario_repo: Any = None,
    *,
    reference_method: str | None = "speculative",
    seeds: set[int] | list[int] | None = None,
    cold_only: bool | None = None,
    top_k_drivers: int = 5,
) -> dict[str, Any]:
    """Score each record for parameter and optional scenario novelty."""
    raw_loaded = load_parameter_records(
        experiment_repo,
        parameter_repo,
        seeds=seeds,
        cold_only=cold_only,
    )
    records = _flatten_grouped_records(raw_loaded, experiment_repo=experiment_repo)
    scenarios_by_exp = _load_scenarios_by_experiment(scenario_repo)

    if reference_method is not None:
        ref_records = [
            r for r in records if r.get("generation_method") == reference_method
        ]
    else:
        ref_records = records

    if not ref_records:
        ref_records = records

    ref_params_list = [_normalize_record_params(r) for r in ref_records]
    num_stats, cat_seen = _build_reference_stats(ref_params_list)

    ref_scenarios: list[Any] = []
    seen_ref_exp_ids: set[str] = set()
    for r in ref_records:
        eid = r.get("experiment_id")
        if eid is not None and str(eid) not in seen_ref_exp_ids:
            seen_ref_exp_ids.add(str(eid))
            ref_scenarios.extend(scenarios_by_exp.get(str(eid), []))
    scen_num_stats, scen_cat_seen = _build_scenario_reference_stats(ref_scenarios)

    scored_records: list[dict[str, Any]] = []
    for rec in records:
        params = _normalize_record_params(rec)
        exp_id = rec.get("experiment_id")
        exp_scenarios = (
            scenarios_by_exp.get(str(exp_id), []) if exp_id is not None else []
        )

        z_scores_by_key: dict[str, float] = {}
        for key, (mean_v, sd_v) in num_stats.items():
            if key not in params:
                continue
            fval = _finite_float(params[key])
            if fval is not None:
                if sd_v > 1e-12:
                    z = abs(fval - mean_v) / sd_v
                else:
                    denom = abs(mean_v) if abs(mean_v) > 1e-12 else 1.0
                    z = abs(fval - mean_v) / denom
                z_scores_by_key[key] = round(z, 6)

        cat_checked = 0
        cat_unseen = 0
        unseen_keys: list[str] = []
        for key, seen_vals in sorted(cat_seen.items()):
            if key not in params:
                continue
            cat_checked += 1
            sval = str(params[key])
            if sval not in seen_vals:
                cat_unseen += 1
                unseen_keys.append(key)

        mean_z = statistics.mean(z_scores_by_key.values()) if z_scores_by_key else 0.0
        max_z = max(z_scores_by_key.values()) if z_scores_by_key else 0.0
        unseen_rate = (cat_unseen / cat_checked) if cat_checked > 0 else 0.0
        param_novelty = mean_z + unseen_rate

        scen_info = _score_scenarios_for_experiment(
            exp_scenarios, scen_num_stats, scen_cat_seen
        )
        if scen_info["scenario_count"] > 0:
            composite = 0.5 * param_novelty + 0.5 * scen_info["scenario_novelty"]
        else:
            composite = param_novelty

        top_drivers = sorted(
            z_scores_by_key.items(),
            key=lambda item: item[1],
            reverse=True,
        )[:top_k_drivers]

        scored_records.append(
            {
                "experiment_id": exp_id,
                "experiment_name": rec.get("experiment_name"),
                "parameter_set_id": rec.get("parameter_set_id"),
                "generation_method": rec.get("generation_method"),
                "seed": rec.get("seed"),
                "cold": rec.get("cold"),
                "novelty_score": round(composite, 6),
                "parameter_novelty": round(param_novelty, 6),
                "mean_numeric_z": round(mean_z, 6),
                "max_numeric_z": round(max_z, 6),
                "categorical_unseen_rate": round(unseen_rate, 6),
                "unseen_categorical_keys": unseen_keys,
                "top_numeric_drivers": top_drivers,
                "scenario_novelty": scen_info,
            }
        )

    scored_records.sort(key=lambda item: item["novelty_score"], reverse=True)

    by_method: dict[str, list[float]] = defaultdict(list)
    for item in scored_records:
        by_method[str(item.get("generation_method", "unknown"))].append(
            item["novelty_score"]
        )

    method_means = {
        m: round(statistics.mean(vals), 6)
        for m, vals in sorted(by_method.items())
        if vals
    }

    return {
        "reference_method": reference_method,
        "reference_record_count": len(ref_records),
        "total_scored_records": len(scored_records),
        "mean_novelty_by_method": method_means,
        "records": scored_records,
    }


__all__ = [
    "score_parameter_novelty",
]
