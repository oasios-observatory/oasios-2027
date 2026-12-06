"""Measures population and scenario diversity."""

from __future__ import annotations

import math
import statistics
from collections import Counter, defaultdict
from typing import Any

from analysis.parameter_analysis import (
    _is_cold_experiment,
    _parse_json_dict,
    extract_numeric_and_categorical,
    flatten_parameters,
    load_parameter_records,
)


def _flatten_grouped_records(
    grouped_or_list: Any,
    experiment_repo: Any = None,
) -> list[dict[str, Any]]:
    cold_by_exp: dict[str, bool] = {}
    if experiment_repo is not None and hasattr(experiment_repo, "get_all"):
        for exp in experiment_repo.get_all():
            if isinstance(exp, dict):
                eid = exp.get("id") or exp.get("experiment_id")
                if eid is not None:
                    cold_by_exp[str(eid)] = bool(_is_cold_experiment(exp))

    items: list[dict[str, Any]] = []
    if isinstance(grouped_or_list, dict):
        for method, recs in grouped_or_list.items():
            if not isinstance(recs, list):
                continue
            for r in recs:
                if not isinstance(r, dict):
                    continue
                entry = dict(r)
                entry.setdefault("generation_method", method)
                eid = entry.get("experiment_id")
                if eid is not None and str(eid) in cold_by_exp:
                    entry.setdefault("cold", cold_by_exp[str(eid)])
                items.append(entry)
    elif isinstance(grouped_or_list, list):
        for r in grouped_or_list:
            if isinstance(r, dict):
                items.append(dict(r))
    return items


def _normalize_record_params(rec: dict[str, Any]) -> dict[str, Any]:
    raw_params = rec.get("parameters")
    if isinstance(raw_params, dict):
        return flatten_parameters(raw_params)
    if isinstance(raw_params, str):
        parsed = _parse_json_dict(raw_params)
        return flatten_parameters(parsed) if parsed else {}
    return {}


def shannon_entropy(values: list[Any], *, base: float = 2.0) -> float:
    """Compute Shannon entropy of a sequence of values."""
    if not values:
        return 0.0
    counts = Counter(values)
    total = float(len(values))
    log_base = math.log(base)
    entropy = 0.0
    for cnt in counts.values():
        if cnt > 0:
            p = cnt / total
            entropy -= p * (math.log(p) / log_base)
    return round(entropy, 6)


def compute_numeric_spread(values: list[float]) -> dict[str, Any]:
    """Compute dispersion metrics (range, stdev, coefficient of variation) for numeric values."""
    finite_vals = [
        float(v)
        for v in values
        if isinstance(v, (int, float))
        and not isinstance(v, bool)
        and math.isfinite(float(v))
    ]
    if not finite_vals:
        return {"count": 0, "range": None, "stdev": None, "cv": None}

    min_v = min(finite_vals)
    max_v = max(finite_vals)
    span = max_v - min_v
    if len(finite_vals) < 2:
        return {
            "count": len(finite_vals),
            "range": round(span, 6),
            "stdev": 0.0,
            "cv": 0.0,
        }

    mean_v = statistics.mean(finite_vals)
    sd_v = statistics.stdev(finite_vals)
    cv = (sd_v / abs(mean_v)) if abs(mean_v) > 1e-12 else None
    return {
        "count": len(finite_vals),
        "range": round(span, 6),
        "stdev": round(sd_v, 6),
        "cv": round(cv, 6) if cv is not None else None,
    }


def compute_regime_diversity(
    experiment_repo: Any,
    parameter_repo: Any,
    *,
    group_by: str = "generation_method",
    seeds: set[int] | list[int] | None = None,
    cold_only: bool | None = None,
) -> dict[str, Any]:
    """Compute diversity metrics (spread, entropy, key coverage) across parameter cohorts."""
    raw_loaded = load_parameter_records(
        experiment_repo,
        parameter_repo,
        seeds=seeds,
        cold_only=cold_only,
    )
    records = _flatten_grouped_records(raw_loaded, experiment_repo=experiment_repo)

    all_keys: set[str] = set()
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for rec in records:
        params = _normalize_record_params(rec)
        all_keys.update(params.keys())
        raw_group = rec.get(group_by)
        label = "unknown" if raw_group is None else str(raw_group)
        grouped[label].append(params)

    total_union_keys = len(all_keys)
    cohorts: dict[str, dict[str, Any]] = {}

    for label, param_list in sorted(grouped.items()):
        cohort_keys: set[str] = set()
        for p in param_list:
            cohort_keys.update(p.keys())

        num_cols, cat_cols = extract_numeric_and_categorical(param_list)

        num_spread: dict[str, dict[str, Any]] = {}
        cvs: list[float] = []
        for k, vals in sorted(num_cols.items()):
            sp = compute_numeric_spread(vals)
            num_spread[k] = sp
            if sp.get("cv") is not None:
                cvs.append(float(sp["cv"]))

        cat_entropy: dict[str, dict[str, Any]] = {}
        entropies: list[float] = []
        for k, vals in sorted(cat_cols.items()):
            ent = shannon_entropy(vals)
            uniq = len(set(vals))
            cat_entropy[k] = {
                "count": len(vals),
                "unique_count": uniq,
                "unique_ratio": round(uniq / len(vals), 6) if vals else 0.0,
                "shannon_entropy": ent,
            }
            entropies.append(ent)

        coverage = (
            (len(cohort_keys) / total_union_keys) if total_union_keys > 0 else 0.0
        )

        cohorts[label] = {
            "record_count": len(param_list),
            "key_coverage": {
                "covered_keys": len(cohort_keys),
                "total_keys": total_union_keys,
                "coverage_ratio": round(coverage, 6),
            },
            "mean_numeric_cv": round(statistics.mean(cvs), 6) if cvs else None,
            "mean_categorical_entropy": (
                round(statistics.mean(entropies), 6) if entropies else None
            ),
            "numeric_spread": num_spread,
            "categorical_diversity": cat_entropy,
        }

    return {
        "group_by": group_by,
        "total_record_count": len(records),
        "total_parameter_keys": total_union_keys,
        "cohorts": cohorts,
    }


__all__ = [
    "compute_numeric_spread",
    "compute_regime_diversity",
    "shannon_entropy",
]
