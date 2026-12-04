"""OASIOS — Evidence Sensitivity Study using Switchable Influence Model."""

from __future__ import annotations

import statistics
from collections import defaultdict
from typing import Any, Optional, Sequence

from analysis.parameter_analysis import extract_numeric_and_categorical, flatten_parameters
from analysis.statistical_runner import bootstrap_ci, cohens_d
from parameter_engine.evidence_generator import EvidenceParameterGenerator


def run_evidence_sensitivity_study(
    signals: Sequence[dict[str, Any]],
    *,
    parameter_generator: Optional[EvidenceParameterGenerator] = None,
    base_seed: int = 200,
    n_seeds: int = 5,
) -> dict[str, Any]:
    """Measure per-category parameter shifts vs influence_enabled=False baseline and spot dead signals."""
    gen = parameter_generator if parameter_generator is not None else EvidenceParameterGenerator()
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
    base_num, _ = extract_numeric_and_categorical([flatten_parameters(p) for p in base_params_list])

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
        on_num, _ = extract_numeric_and_categorical([flatten_parameters(p) for p in on_params_list])

        max_abs_delta = 0.0
        for field_name in sorted(base_num.keys()):
            b_vals = base_num.get(field_name, [])
            o_vals = on_num.get(field_name, [])
            if not b_vals or not o_vals:
                continue
            diffs = [o - b for o, b in zip(o_vals, b_vals)]
            mean_delta = round(statistics.mean(diffs), 6)
            ci_lo, ci_hi = bootstrap_ci(diffs, n_boot=300)
            d_eff = cohens_d(b_vals, o_vals)
            max_abs_delta = max(max_abs_delta, abs(mean_delta))
            if abs(mean_delta) > 1e-6:
                row = {
                    "classification": cls_name,
                    "parameter": field_name,
                    "mean_delta": mean_delta,
                    "ci_95": [ci_lo, ci_hi],
                    "cohens_d": d_eff,
                    "n_seeds": n_seeds,
                }
                tornado_rows.append(row)

        is_dead = max_abs_delta <= 1e-6
        if is_dead:
            dead_classifications.add(cls_name)
        category_effects.append({
            "classification": cls_name,
            "signal_count": len(cls_signals),
            "max_abs_delta": round(max_abs_delta, 6),
            "is_dead": is_dead,
        })

    dead_signals = [
        {"id": str(s.get("id") or ""), "title": s.get("title"), "classification": s.get("classification")}
        for s in items
        if str(s.get("classification") or "unclassified").strip() in dead_classifications
    ]
    tornado_rows.sort(key=lambda r: abs(r["mean_delta"]), reverse=True)

    return {
        "n_seeds": n_seeds,
        "total_signals": len(items),
        "dead_signal_count": len(dead_signals),
        "dead_signals": dead_signals,
        "category_effects": category_effects,
        "tornado_rows": tornado_rows,
    }
