"""Signal provenance and ablation delta analysis for OASIOS experiments."""

from __future__ import annotations

import math
import statistics
from collections import Counter
from typing import Any

from analysis.parameter_analysis import (
    _get_field,
    _is_cold_experiment,
    _is_population_pool_row,
    _parse_json_dict,
    flatten_parameters,
)


def _extract_weights_and_relevance(
    signals: list[Any],
) -> tuple[list[float], list[float], Counter[str]]:
    weights: list[float] = []
    relevances: list[float] = []
    classifications: Counter[str] = Counter()

    for sig in signals:
        cls_val = _get_field(
            sig, "classification", "signal_classification", "category", "type"
        )
        if cls_val is not None and str(cls_val) != "":
            classifications[str(cls_val)] += 1

        for w_name in ("influence_weight", "weight", "effective_weight"):
            w_val = _get_field(sig, w_name)
            if (
                isinstance(w_val, (int, float))
                and not isinstance(w_val, bool)
                and math.isfinite(float(w_val))
            ):
                weights.append(float(w_val))
                break

        for r_name in ("relevance_score", "relevance", "similarity_score", "score"):
            r_val = _get_field(sig, r_name)
            if (
                isinstance(r_val, (int, float))
                and not isinstance(r_val, bool)
                and math.isfinite(float(r_val))
            ):
                relevances.append(float(r_val))
                break

    return weights, relevances, classifications


def _load_signals_for_record(
    signal_repo: Any, param_set_id: Any, exp_id: Any
) -> list[Any]:
    if signal_repo is None:
        return []
    for method_name, arg in (
        ("get_by_parameter_set", param_set_id),
        ("get_for_parameter_set", param_set_id),
        ("get_by_experiment", exp_id),
        ("get_for_experiment", exp_id),
    ):
        if arg and hasattr(signal_repo, method_name):
            rows = getattr(signal_repo, method_name)(arg)
            if isinstance(rows, list):
                return rows
    return []


def summarize_provenance(
    signals: list[Any], metadata: dict[str, Any], config: dict[str, Any]
) -> dict[str, Any]:
    """Summarize signal counts, weights, relevance, and ablation filter settings."""
    weights, relevances, classifications = _extract_weights_and_relevance(signals)
    ablation_keys = (
        "signal_classification",
        "min_relevance",
        "max_signals",
        "top_k",
        "ablation",
    )
    ablation_params: dict[str, Any] = {}
    for key in ablation_keys:
        if key in metadata and metadata[key] is not None:
            ablation_params[key] = metadata[key]
        elif key in config and config[key] is not None:
            ablation_params[key] = config[key]

    return {
        "signal_count": len(signals),
        "classifications": dict(classifications.most_common()),
        "influence_weight": {
            "count": len(weights),
            "mean": round(statistics.mean(weights), 6) if weights else None,
            "sum": round(sum(weights), 6) if weights else 0.0,
            "min": min(weights) if weights else None,
            "max": max(weights) if weights else None,
        },
        "relevance": {
            "count": len(relevances),
            "mean": round(statistics.mean(relevances), 6) if relevances else None,
            "min": min(relevances) if relevances else None,
            "max": max(relevances) if relevances else None,
        },
        "ablation_config": ablation_params,
    }


def load_evidence_records(
    experiment_repo: Any,
    parameter_repo: Any,
    signal_repo: Any = None,
    *,
    seeds: set[int] | list[int] | None = None,
    cold_only: bool | None = None,
    methods: set[str] | list[str] | None = None,
) -> list[dict[str, Any]]:
    """Load parameter records enriched with signal provenance and run metadata."""
    seed_filter = set(seeds) if seeds is not None else None
    method_filter = set(methods) if methods is not None else None

    experiments = (
        experiment_repo.get_all() if hasattr(experiment_repo, "get_all") else []
    )
    records: list[dict[str, Any]] = []

    for exp in experiments:
        exp_id = _get_field(exp, "id", "experiment_id")
        if not exp_id:
            continue
        exp_seed = _get_field(exp, "random_seed", "seed")
        if seed_filter is not None and exp_seed not in seed_filter:
            continue
        is_cold = _is_cold_experiment(exp)
        if cold_only is not None and is_cold is not cold_only:
            continue

        exp_method = _get_field(exp, "generation_method", default="unknown")
        exp_config = _parse_json_dict(_get_field(exp, "configuration"))

        p_sets = (
            parameter_repo.get_by_experiment(exp_id)
            if hasattr(parameter_repo, "get_by_experiment")
            else []
        )
        for ps in p_sets:
            ps_method = _get_field(ps, "generation_method", default=exp_method)
            if method_filter is not None and ps_method not in method_filter:
                continue
            if ps_method == "genetic" and _is_population_pool_row(ps):
                continue

            raw_params = _get_field(ps, "parameters", "parameters_json")
            flat_params = flatten_parameters(raw_params)
            if not flat_params:
                continue

            ps_id = _get_field(ps, "id")
            meta = _parse_json_dict(_get_field(ps, "generation_metadata"))
            signals = _load_signals_for_record(signal_repo, ps_id, exp_id)
            if not signals and isinstance(meta.get("signals"), list):
                signals = meta["signals"]

            records.append(
                {
                    "experiment_id": exp_id,
                    "experiment_name": _get_field(exp, "name"),
                    "parameter_set_id": ps_id,
                    "generation_method": ps_method,
                    "seed": _get_field(ps, "random_seed", "seed", default=exp_seed),
                    "cold": is_cold,
                    "parameters": flat_params,
                    "provenance": summarize_provenance(signals, meta, exp_config),
                }
            )

    return records


def compute_parameter_delta(
    target_params: dict[str, Any],
    baseline_params: dict[str, Any],
) -> dict[str, Any]:
    """Compute numeric deltas and categorical shifts between two flattened parameter dicts."""
    numeric_deltas: dict[str, dict[str, float | None]] = {}
    categorical_shifts: dict[str, dict[str, Any]] = {}

    for key in sorted(set(target_params) & set(baseline_params)):
        t_val = target_params[key]
        b_val = baseline_params[key]

        t_is_num = isinstance(t_val, (int, float)) and not isinstance(t_val, bool)
        b_is_num = isinstance(b_val, (int, float)) and not isinstance(b_val, bool)

        if t_is_num and b_is_num:
            tf = float(t_val)
            bf = float(b_val)
            if math.isfinite(tf) and math.isfinite(bf):
                diff = tf - bf
                pct_change = (diff / bf) if bf != 0.0 else None
                numeric_deltas[key] = {
                    "baseline": bf,
                    "target": tf,
                    "delta": round(diff, 6),
                    "abs_delta": round(abs(diff), 6),
                    "rel_change": (
                        round(pct_change, 6) if pct_change is not None else None
                    ),
                }
        else:
            t_str = str(t_val).lower() if isinstance(t_val, bool) else str(t_val)
            b_str = str(b_val).lower() if isinstance(b_val, bool) else str(b_val)
            categorical_shifts[key] = {
                "baseline": b_str,
                "target": t_str,
                "changed": t_str != b_str,
            }

    return {
        "numeric_deltas": numeric_deltas,
        "categorical_shifts": categorical_shifts,
    }


def analyze_seed200_cold_ablations(
    experiment_repo: Any,
    parameter_repo: Any,
    signal_repo: Any = None,
    *,
    seed: int = 200,
    cold_only: bool = True,
    baseline_method: str = "speculative",
) -> dict[str, Any]:
    """Compute provenance metrics and parameter deltas on seed=200 cold runs."""
    records = load_evidence_records(
        experiment_repo,
        parameter_repo,
        signal_repo,
        seeds={seed},
        cold_only=cold_only,
    )

    baseline_rec = next(
        (r for r in records if r["generation_method"] == baseline_method), None
    )
    if baseline_rec is None:
        baseline_rec = next(iter(records), None)

    ablations: list[dict[str, Any]] = []
    for rec in records:
        if (
            baseline_rec is not None
            and rec["parameter_set_id"] == baseline_rec["parameter_set_id"]
            and len(records) > 1
        ):
            continue
        delta_block = (
            compute_parameter_delta(rec["parameters"], baseline_rec["parameters"])
            if baseline_rec is not None
            else {"numeric_deltas": {}, "categorical_shifts": {}}
        )
        top_abs_numeric = sorted(
            (
                (k, v["abs_delta"])
                for k, v in delta_block["numeric_deltas"].items()
                if v.get("abs_delta") is not None
            ),
            key=lambda item: item[1],
            reverse=True,
        )[:10]

        changed_cats = [
            k for k, v in delta_block["categorical_shifts"].items() if v.get("changed")
        ]

        ablations.append(
            {
                "experiment_id": rec["experiment_id"],
                "experiment_name": rec["experiment_name"],
                "parameter_set_id": rec["parameter_set_id"],
                "generation_method": rec["generation_method"],
                "provenance": rec["provenance"],
                "top_numeric_abs_deltas": top_abs_numeric,
                "changed_categorical_fields": changed_cats,
                "deltas": delta_block,
            }
        )

    return {
        "seed": seed,
        "cold_only": cold_only,
        "record_count": len(records),
        "baseline": (
            {
                "experiment_id": baseline_rec["experiment_id"],
                "generation_method": baseline_rec["generation_method"],
                "parameter_set_id": baseline_rec["parameter_set_id"],
                "provenance": baseline_rec["provenance"],
            }
            if baseline_rec
            else None
        ),
        "runs": ablations,
    }


__all__ = [
    "analyze_seed200_cold_ablations",
    "compute_parameter_delta",
    "load_evidence_records",
    "summarize_provenance",
]
