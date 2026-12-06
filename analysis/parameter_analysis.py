"""Cross-method parameter regime comparison across OASIOS experiments."""

from __future__ import annotations

import json
import math
import statistics
from collections import Counter
from typing import Any


def _get_field(record: Any, *names: str, default: Any = None) -> Any:
    if isinstance(record, dict):
        for name in names:
            if name in record and record[name] is not None:
                return record[name]
        return default
    for name in names:
        val = getattr(record, name, None)
        if val is not None:
            return val
    return default


def _parse_json_dict(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    return {}


def flatten_parameters(payload: Any, prefix: str = "") -> dict[str, Any]:
    """Flatten nested parameter dictionaries into dot-separated key paths."""
    data = _parse_json_dict(payload) if not prefix else payload
    if not isinstance(data, dict):
        return {}

    flat: dict[str, Any] = {}
    for key, value in data.items():
        path = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(value, dict):
            flat.update(flatten_parameters(value, path))
        elif isinstance(value, list):
            flat[path] = json.dumps(value, sort_keys=True)
        elif value is not None:
            flat[path] = value
    return flat


def extract_numeric_and_categorical(
    flat_records: list[dict[str, Any]],
) -> tuple[dict[str, list[float]], dict[str, list[str]]]:
    """Separate flattened parameter records into numeric and categorical series."""
    numeric: dict[str, list[float]] = {}
    categorical: dict[str, list[str]] = {}

    for row in flat_records:
        for key, val in row.items():
            if isinstance(val, bool):
                categorical.setdefault(key, []).append(str(val).lower())
            elif isinstance(val, (int, float)) and not isinstance(val, bool):
                fval = float(val)
                if math.isfinite(fval):
                    numeric.setdefault(key, []).append(fval)
            elif isinstance(val, str) and val != "":
                categorical.setdefault(key, []).append(val)

    return numeric, categorical


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return math.nan
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * pct
    low = math.floor(pos)
    high = math.ceil(pos)
    if low == high:
        return sorted_vals[low]
    return sorted_vals[low] + (sorted_vals[high] - sorted_vals[low]) * (pos - low)


def summarize_numeric(values: list[float]) -> dict[str, Any]:
    """Compute summary statistics for a numeric parameter series."""
    clean = [
        float(v)
        for v in values
        if isinstance(v, (int, float))
        and not isinstance(v, bool)
        and math.isfinite(float(v))
    ]
    if not clean:
        return {"count": 0}
    ordered = sorted(clean)
    q25 = _percentile(ordered, 0.25)
    q75 = _percentile(ordered, 0.75)
    std = statistics.stdev(ordered) if len(ordered) > 1 else 0.0
    return {
        "count": len(ordered),
        "mean": round(statistics.mean(ordered), 6),
        "std": round(std, 6),
        "min": ordered[0],
        "p25": round(q25, 6),
        "median": round(statistics.median(ordered), 6),
        "p75": round(q75, 6),
        "iqr": round(q75 - q25, 6),
        "max": ordered[-1],
    }


def summarize_categorical(values: list[str]) -> dict[str, Any]:
    """Compute frequency distribution and mode for a categorical parameter series."""
    clean = [str(v) for v in values if v is not None and str(v) != ""]
    total = len(clean)
    if total == 0:
        return {"count": 0, "unique": 0, "mode": None, "distribution": {}}
    counts = Counter(clean)
    distribution = {
        k: {"count": v, "share": round(v / total, 6)} for k, v in counts.most_common()
    }
    mode_val = counts.most_common(1)[0][0]
    return {
        "count": total,
        "unique": len(counts),
        "mode": mode_val,
        "distribution": distribution,
    }


def _is_population_pool_row(param_set: Any) -> bool:
    meta = _parse_json_dict(_get_field(param_set, "generation_metadata"))
    if meta.get("is_population_pool") is True:
        return True
    stage = _get_field(param_set, "stage") or meta.get("stage")
    return stage == "evolution_population"


def _is_cold_experiment(exp: Any) -> bool:
    if _get_field(exp, "cold") is True:
        return True
    cfg = _parse_json_dict(_get_field(exp, "configuration"))
    return bool(cfg.get("cold") is True)


def load_parameter_records(
    experiment_repo: Any,
    parameter_repo: Any,
    *,
    seeds: set[int] | list[int] | None = None,
    experiment_ids: set[str] | list[str] | None = None,
    cold_only: bool | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Load scenario-level parameter records grouped by generation_method."""
    seed_filter = set(seeds) if seeds is not None else None
    exp_filter = set(experiment_ids) if experiment_ids is not None else None

    experiments = (
        experiment_repo.get_all() if hasattr(experiment_repo, "get_all") else []
    )
    exp_map: dict[str, Any] = {}
    for exp in experiments:
        exp_id = _get_field(exp, "id", "experiment_id")
        if not exp_id:
            continue
        if exp_filter is not None and exp_id not in exp_filter:
            continue
        exp_seed = _get_field(exp, "random_seed", "seed")
        if seed_filter is not None and exp_seed not in seed_filter:
            continue
        if cold_only is not None and _is_cold_experiment(exp) is not cold_only:
            continue
        exp_map[exp_id] = exp

    grouped: dict[str, list[dict[str, Any]]] = {}
    for exp_id, exp in exp_map.items():
        method = _get_field(exp, "generation_method", default="unknown")
        p_sets = (
            parameter_repo.get_by_experiment(exp_id)
            if hasattr(parameter_repo, "get_by_experiment")
            else []
        )
        for ps in p_sets:
            ps_method = _get_field(ps, "generation_method", default=method)
            if ps_method == "genetic" and _is_population_pool_row(ps):
                continue
            raw_params = _get_field(ps, "parameters", "parameters_json")
            flat = flatten_parameters(raw_params)
            if not flat:
                continue
            ps_seed = _get_field(
                ps,
                "random_seed",
                "seed",
                default=_get_field(exp, "random_seed", "seed"),
            )
            grouped.setdefault(ps_method, []).append(
                {
                    "experiment_id": exp_id,
                    "parameter_set_id": _get_field(ps, "id"),
                    "seed": ps_seed,
                    "parameters": flat,
                }
            )
    return grouped


def compare_parameter_regimes(
    experiment_repo: Any,
    parameter_repo: Any,
    *,
    seeds: set[int] | list[int] | None = None,
    experiment_ids: set[str] | list[str] | None = None,
    cold_only: bool | None = None,
    baseline_method: str = "speculative",
) -> dict[str, Any]:
    """Compare numeric and categorical parameter regimes across generation methods."""
    grouped = load_parameter_records(
        experiment_repo,
        parameter_repo,
        seeds=seeds,
        experiment_ids=experiment_ids,
        cold_only=cold_only,
    )

    by_method: dict[str, Any] = {}
    method_numeric_summaries: dict[str, dict[str, Any]] = {}
    method_categorical_summaries: dict[str, dict[str, Any]] = {}

    for method, items in sorted(grouped.items()):
        flat_list = [item["parameters"] for item in items]
        num_series, cat_series = extract_numeric_and_categorical(flat_list)

        num_summary = {k: summarize_numeric(v) for k, v in sorted(num_series.items())}
        cat_summary = {
            k: summarize_categorical(v) for k, v in sorted(cat_series.items())
        }

        method_numeric_summaries[method] = num_summary
        method_categorical_summaries[method] = cat_summary
        by_method[method] = {
            "record_count": len(items),
            "numeric_fields": num_summary,
            "categorical_fields": cat_summary,
        }

    pairwise_vs_baseline: dict[str, Any] = {}
    if baseline_method in method_numeric_summaries:
        base_num = method_numeric_summaries[baseline_method]
        base_cat = method_categorical_summaries[baseline_method]

        for other_method in sorted(by_method):
            if other_method == baseline_method:
                continue
            other_num = method_numeric_summaries[other_method]
            other_cat = method_categorical_summaries[other_method]

            num_deltas: dict[str, Any] = {}
            for key in sorted(set(base_num) & set(other_num)):
                b_stats = base_num[key]
                o_stats = other_num[key]
                if b_stats.get("count", 0) > 0 and o_stats.get("count", 0) > 0:
                    num_deltas[key] = {
                        "mean_delta": round(o_stats["mean"] - b_stats["mean"], 6),
                        "median_delta": round(o_stats["median"] - b_stats["median"], 6),
                        "iqr_ratio": (
                            round(o_stats["iqr"] / b_stats["iqr"], 6)
                            if b_stats["iqr"] > 0
                            else None
                        ),
                    }

            cat_shifts: dict[str, Any] = {}
            for key in sorted(set(base_cat) & set(other_cat)):
                b_mode = base_cat[key].get("mode")
                o_mode = other_cat[key].get("mode")
                cat_shifts[key] = {
                    "baseline_mode": b_mode,
                    "other_mode": o_mode,
                    "mode_changed": b_mode != o_mode,
                }

            pairwise_vs_baseline[f"{other_method}_vs_{baseline_method}"] = {
                "numeric_deltas": num_deltas,
                "categorical_mode_shifts": cat_shifts,
            }

    return {
        "baseline_method": baseline_method,
        "methods": by_method,
        "comparisons_vs_baseline": pairwise_vs_baseline,
    }
