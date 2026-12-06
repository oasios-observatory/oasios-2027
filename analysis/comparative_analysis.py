"""Cross-cohort comparative analysis combining parameters, evidence provenance, and scenarios."""

from __future__ import annotations

import math
import statistics
from collections import Counter, defaultdict
from typing import Any

from analysis.evidence_analysis import compute_parameter_delta, load_evidence_records
from analysis.parameter_analysis import (
    _get_field,
    extract_numeric_and_categorical,
    summarize_categorical,
    summarize_numeric,
)


def _cohort_key_label(record: dict[str, Any], cohort_fields: tuple[str, ...]) -> str:
    if len(cohort_fields) == 1:
        val = record.get(cohort_fields[0])
        return "unknown" if val is None else str(val)
    parts = [f"{f}={record.get(f)}" for f in cohort_fields]
    return " | ".join(parts)


def _load_scenarios_by_experiment(scenario_repo: Any) -> dict[str, list[Any]]:
    by_exp: dict[str, list[Any]] = defaultdict(list)
    if scenario_repo is None:
        return by_exp

    rows: list[Any] = []
    if hasattr(scenario_repo, "get_all"):
        fetched = scenario_repo.get_all()
        if isinstance(fetched, list):
            rows = fetched

    for row in rows:
        exp_id = _get_field(row, "experiment_id", "exp_id")
        if exp_id is not None:
            by_exp[str(exp_id)].append(row)

    return by_exp


def _summarize_scenarios(scenarios: list[Any]) -> dict[str, Any]:
    if not scenarios:
        return {
            "scenario_count": 0,
            "numeric_metrics": {},
        }

    metric_values: dict[str, list[float]] = defaultdict(list)
    metric_keys = (
        "quality_score",
        "coherence_score",
        "plausibility_score",
        "novelty_score",
        "score",
    )

    for scen in scenarios:
        for key in metric_keys:
            val = _get_field(scen, key)
            if (
                isinstance(val, (int, float))
                and not isinstance(val, bool)
                and math.isfinite(float(val))
            ):
                metric_values[key].append(float(val))

    return {
        "scenario_count": len(scenarios),
        "numeric_metrics": {
            k: summarize_numeric(vals) for k, vals in sorted(metric_values.items())
        },
    }


def _representative_profile(
    num_summary: dict[str, dict[str, Any]],
    cat_summary: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    profile: dict[str, Any] = {}
    for key, stats in num_summary.items():
        if stats.get("mean") is not None:
            profile[key] = stats["mean"]
    for key, stats in cat_summary.items():
        if stats.get("mode") is not None:
            profile[key] = stats["mode"]
    return profile


def compare_cohorts(
    experiment_repo: Any,
    parameter_repo: Any,
    signal_repo: Any = None,
    scenario_repo: Any = None,
    *,
    cohort_fields: tuple[str, ...] = ("generation_method",),
    baseline_cohort: str | None = "speculative",
    seeds: set[int] | list[int] | None = None,
    cold_only: bool | None = None,
) -> dict[str, Any]:
    """Compare parameter regimes, evidence provenance, and scenarios across cohorts."""
    records = load_evidence_records(
        experiment_repo,
        parameter_repo,
        signal_repo,
        seeds=seeds,
        cold_only=cold_only,
    )
    scenarios_by_exp = _load_scenarios_by_experiment(scenario_repo)

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rec in records:
        label = _cohort_key_label(rec, cohort_fields)
        grouped[label].append(rec)

    cohort_summaries: dict[str, dict[str, Any]] = {}
    profiles: dict[str, dict[str, Any]] = {}

    for label, group_recs in sorted(grouped.items()):
        flat_params_list = [r["parameters"] for r in group_recs]
        num_cols, cat_cols = extract_numeric_and_categorical(flat_params_list)

        num_summary = {
            k: summarize_numeric(vals) for k, vals in sorted(num_cols.items())
        }
        cat_summary = {
            k: summarize_categorical(vals) for k, vals in sorted(cat_cols.items())
        }

        signal_counts = [
            float(r["provenance"]["signal_count"])
            for r in group_recs
            if r.get("provenance", {}).get("signal_count") is not None
        ]
        class_counter: Counter[str] = Counter()
        exp_ids: list[str] = []
        for r in group_recs:
            eid = r.get("experiment_id")
            if eid is not None and str(eid) not in exp_ids:
                exp_ids.append(str(eid))
            for cls_name, cnt in (
                r.get("provenance", {}).get("classifications", {}).items()
            ):
                class_counter[str(cls_name)] += int(cnt)

        group_scenarios: list[Any] = []
        for eid in exp_ids:
            group_scenarios.extend(scenarios_by_exp.get(eid, []))

        scenario_summary = _summarize_scenarios(group_scenarios)
        mean_signals = (
            round(statistics.mean(signal_counts), 6) if signal_counts else 0.0
        )

        cohort_summaries[label] = {
            "record_count": len(group_recs),
            "experiment_count": len(exp_ids),
            "numeric_parameters": num_summary,
            "categorical_parameters": cat_summary,
            "provenance": {
                "total_signals": int(sum(signal_counts)),
                "mean_signals_per_record": mean_signals,
                "classifications": dict(class_counter.most_common()),
            },
            "scenarios": scenario_summary,
        }
        profiles[label] = _representative_profile(num_summary, cat_summary)

    chosen_baseline = (
        baseline_cohort
        if baseline_cohort in profiles
        else (sorted(profiles.keys())[0] if profiles else None)
    )

    pairwise_vs_baseline: dict[str, dict[str, Any]] = {}
    if chosen_baseline is not None:
        base_profile = profiles[chosen_baseline]
        base_stats = cohort_summaries[chosen_baseline]
        for label, prof in sorted(profiles.items()):
            if label == chosen_baseline:
                continue
            target_stats = cohort_summaries[label]
            param_delta = compute_parameter_delta(prof, base_profile)
            pairwise_vs_baseline[f"{label}_vs_{chosen_baseline}"] = {
                "parameter_deltas": param_delta,
                "mean_signal_delta": round(
                    target_stats["provenance"]["mean_signals_per_record"]
                    - base_stats["provenance"]["mean_signals_per_record"],
                    6,
                ),
                "scenario_count_delta": (
                    target_stats["scenarios"]["scenario_count"]
                    - base_stats["scenarios"]["scenario_count"]
                ),
            }

    return {
        "cohort_fields": list(cohort_fields),
        "baseline_cohort": chosen_baseline,
        "cohorts": cohort_summaries,
        "comparisons_vs_baseline": pairwise_vs_baseline,
    }


__all__ = [
    "compare_cohorts",
]
