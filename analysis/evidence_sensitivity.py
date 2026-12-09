"""OASIOS — Evidence Sensitivity Study using Switchable Influence Model."""

from __future__ import annotations

import statistics
from collections import defaultdict
from typing import Any, Optional, Sequence

from analysis.parameter_analysis import (
    extract_numeric_and_categorical,
    flatten_parameters,
)
from analysis.statistical_runner import bootstrap_ci, cohens_d
from genetic_algorithm.fitness import _DEFAULT_NUMERIC_BOUNDS
from parameter_engine.evidence_generator import EvidenceParameterGenerator

_PARAM_RANGE_MAP: dict[str, float] = {
    f"{sec}.{fld}": float(hi - lo)
    for (sec, fld), (lo, hi) in _DEFAULT_NUMERIC_BOUNDS.items()
    if hi > lo
}


def compute_normalized_delta(parameter_name: str, mean_delta: float) -> float:
    span = _PARAM_RANGE_MAP.get(parameter_name, 1.0)
    return round(float(mean_delta) / (span if span > 0 else 1.0), 6)


def run_evidence_sensitivity_study(
    signals: Sequence[dict[str, Any]],
    *,
    parameter_generator: Optional[EvidenceParameterGenerator] = None,
    base_seed: int = 200,
    n_seeds: int = 5,
) -> dict[str, Any]:
    """Measure per-category parameter shifts vs influence_enabled=False baseline and spot dead signals."""
    gen = (
        parameter_generator
        if parameter_generator is not None
        else EvidenceParameterGenerator()
    )
    items = [dict(s) for s in signals]
    if not items:
        return {
            "n_seeds": n_seeds,
            "total_signals": 0,
            "dead_signal_count": 0,
            "dead_signals": [],
            "category_effects": [],
            "tornado_rows": [],
        }

    # Baseline (influence_enabled=False) across n_seeds
    base_params_list = [
        gen.generate_parameters(
            random_seed=base_seed + i,
            signals=items,
            influence_enabled=False,
        )
        for i in range(n_seeds)
    ]
    base_num, _ = extract_numeric_and_categorical(
        [flatten_parameters(p) for p in base_params_list]
    )

    by_cls: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for sig in items:
        cls_name = str(sig.get("classification") or "unclassified").strip()
        by_cls[cls_name].append(sig)

    category_effects: list[dict[str, Any]] = []
    tornado_rows: list[dict[str, Any]] = []
    dead_classifications: set[str] = set()

    for cls_name, cls_signals in sorted(by_cls.items()):
        on_params_list = [
            gen.generate_parameters(
                random_seed=base_seed + i,
                signals=cls_signals,
                influence_enabled=True,
                influence_strength=1.0,
            )
            for i in range(n_seeds)
        ]
        on_num, _ = extract_numeric_and_categorical(
            [flatten_parameters(p) for p in on_params_list]
        )

        max_abs_delta = 0.0
        for field_name in sorted(base_num.keys()):
            b_vals = base_num.get(field_name, [])
            o_vals = on_num.get(field_name, [])
            if not b_vals or not o_vals:
                continue
            diffs = [o - b for o, b in zip(o_vals, b_vals)]
            mean_delta = round(statistics.mean(diffs), 6)
            diff_std = statistics.pstdev(diffs) if len(diffs) > 1 else 0.0
            zero_var = diff_std <= 1e-12
            if zero_var:
                ci_val = None
                d_val = None
                var_note = "deterministic effect: no variance"
            elif n_seeds < 10:
                ci_val = None
                d_val = None
                var_note = f"n_seeds={n_seeds} < 10: CI and Cohen's d omitted"
            else:
                ci_lo, ci_hi = bootstrap_ci(diffs, n_boot=300)
                ci_val = [ci_lo, ci_hi]
                d_val = cohens_d(b_vals, o_vals)
                var_note = "bootstrap 95% CI"

            max_abs_delta = max(max_abs_delta, abs(mean_delta))
            if abs(mean_delta) > 1e-6:
                param_range = _PARAM_RANGE_MAP.get(field_name, 1.0)
                norm_delta = compute_normalized_delta(field_name, mean_delta)
                row = {
                    "classification": cls_name,
                    "parameter": field_name,
                    "mean_delta": mean_delta,
                    "parameter_range": param_range,
                    "normalized_delta": norm_delta,
                    "abs_normalized_delta": round(abs(norm_delta), 6),
                    "ci_95": ci_val,
                    "cohens_d": d_val,
                    "variance_note": var_note,
                    "n_seeds": n_seeds,
                }
                tornado_rows.append(row)

        is_dead = max_abs_delta <= 1e-6
        if is_dead:
            dead_classifications.add(cls_name)
        category_effects.append(
            {
                "classification": cls_name,
                "signal_count": len(cls_signals),
                "max_abs_delta": round(max_abs_delta, 6),
                "is_dead": is_dead,
            }
        )

    dead_signals = [
        {
            "id": str(s.get("id") or ""),
            "title": s.get("title"),
            "classification": s.get("classification"),
        }
        for s in items
        if str(s.get("classification") or "unclassified").strip()
        in dead_classifications
    ]
    tornado_rows.sort(key=lambda r: abs(r["normalized_delta"]), reverse=True)

    top_eff = tornado_rows[0] if tornado_rows else None
    return {
        "source_origin": "corpus (persisted database signals)",
        "n_seeds": n_seeds,
        "total_signals": len(items),
        "dead_signal_count": len(dead_signals),
        "dead_signals": dead_signals,
        "category_effects": category_effects,
        "tornado_rows": tornado_rows,
        "top_effect": top_eff,
    }


def compare_reviewed_vs_full_sensitivity(
    signals: Sequence[dict[str, Any]],
    scenarios: Sequence[dict[str, Any]] = (),
    *,
    target_model: str = "Gemma3:4b",
    base_seed: int = 200,
    n_seeds: int = 5,
) -> dict[str, Any]:
    """Compare Step 19 evidence sensitivity on reviewed-only vs full corpus, with pinned-model cohort audit."""
    from analysis.model_filter import partition_scenarios_by_model

    active_signals = [dict(s) for s in signals if not s.get("excluded")]
    reviewed_signals = [
        s
        for s in active_signals
        if str(s.get("review_status_at_collection") or "").lower() == "reviewed"
    ]

    model_parts = partition_scenarios_by_model(scenarios, target_model=target_model)
    pinned_count = len(model_parts["pinned_target"])
    unpinned_count = len(model_parts["unpinned_target_latest"])
    other_count = len(model_parts["other_models"])

    reviewed_study = run_evidence_sensitivity_study(
        reviewed_signals, base_seed=base_seed, n_seeds=n_seeds
    )
    full_study = run_evidence_sensitivity_study(
        active_signals, base_seed=base_seed, n_seeds=n_seeds
    )

    from analysis.chart_builders import has_effect_variance

    delta_vals = [
        float(v)
        for study in (reviewed_study, full_study)
        for v in (study.get("mean_deltas") or {}).values()
        if isinstance(v, (int, float))
    ]
    has_var = has_effect_variance(delta_vals)
    reasons: list[str] = []
    if pinned_count < 30:
        reasons.append(
            f"{pinned_count} pinned {target_model} scenarios (< 30 required)"
        )
    if int(n_seeds) < 20:
        reasons.append(f"n_seeds={n_seeds} (< 20 required)")
    if not has_var:
        reasons.append("zero variance across effect deltas")
    is_exploratory = bool(reasons)
    return {
        "target_model": target_model,
        "pinned_target_scenarios": pinned_count,
        "unpinned_latest_scenarios": unpinned_count,
        "other_model_scenarios": other_count,
        "n_seeds": int(n_seeds),
        "has_variance": has_var,
        "step19_status": "exploratory" if is_exploratory else "confirmatory",
        "exploratory": is_exploratory,
        "exploratory_reason": (
            f"Exploratory: {'; '.join(reasons)}." if is_exploratory else None
        ),
        "reviewed_only": reviewed_study,
        "full_corpus": full_study,
    }
