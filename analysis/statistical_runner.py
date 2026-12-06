"""OASIOS — Statistical Experiment Runner & Comparative Inference."""

from __future__ import annotations

import math
import random
import statistics
from typing import Any, Optional, Sequence

from analysis.evidence_analysis import load_evidence_records
from analysis.parameter_analysis import extract_numeric_and_categorical


def bootstrap_ci(
    values: Sequence[float],
    *,
    n_boot: int = 1000,
    confidence: float = 0.95,
    seed: int = 42,
) -> tuple[float, float]:
    """Compute percentile bootstrap confidence interval for the sample mean."""
    clean = [float(v) for v in values]
    if not clean:
        return (0.0, 0.0)
    if len(clean) == 1:
        return (round(clean[0], 6), round(clean[0], 6))

    rng = random.Random(seed)
    n = len(clean)
    means: list[float] = []
    for _ in range(max(50, n_boot)):
        sample = [clean[rng.randrange(n)] for _ in range(n)]
        means.append(sum(sample) / n)
    means.sort()

    alpha = max(0.001, min(0.5, (1.0 - confidence) / 2.0))
    lo_idx = max(0, min(len(means) - 1, int(math.floor(alpha * len(means)))))
    hi_idx = max(0, min(len(means) - 1, int(math.ceil((1.0 - alpha) * len(means))) - 1))
    return (round(means[lo_idx], 6), round(means[hi_idx], 6))


def cohens_d(group_a: Sequence[float], group_b: Sequence[float]) -> float:
    """Compute pooled-SD Cohen's d effect size (group_b - group_a)."""
    a = [float(x) for x in group_a]
    b = [float(x) for x in group_b]
    if len(a) < 2 or len(b) < 2:
        if a and b:
            return round(statistics.mean(b) - statistics.mean(a), 6)
        return 0.0

    var_a = statistics.variance(a)
    var_b = statistics.variance(b)
    pooled_var = (((len(a) - 1) * var_a) + ((len(b) - 1) * var_b)) / (
        len(a) + len(b) - 2
    )
    pooled_sd = math.sqrt(max(0.0, pooled_var))
    if pooled_sd <= 1e-12:
        return 0.0
    return round((statistics.mean(b) - statistics.mean(a)) / pooled_sd, 6)


def permutation_test(
    group_a: Sequence[float],
    group_b: Sequence[float],
    *,
    n_perm: int = 2000,
    seed: int = 42,
) -> float:
    """Two-sided permutation test p-value for difference in means."""
    a = [float(x) for x in group_a]
    b = [float(x) for x in group_b]
    if not a or not b:
        return 1.0

    obs_diff = abs(statistics.mean(b) - statistics.mean(a))
    if obs_diff <= 1e-12:
        return 1.0

    combined = a + b
    n_a = len(a)
    rng = random.Random(seed)
    extreme = 0
    perms = max(100, n_perm)
    for _ in range(perms):
        shuffled = list(combined)
        rng.shuffle(shuffled)
        diff = abs(statistics.mean(shuffled[n_a:]) - statistics.mean(shuffled[:n_a]))
        if diff >= obs_diff - 1e-12:
            extreme += 1
    return round((extreme + 1) / (perms + 1), 6)


def estimate_required_seeds(
    std_a: float,
    std_b: float,
    min_detectable_diff: float,
    *,
    alpha: float = 0.05,
    power: float = 0.80,
) -> int:
    """Estimate seeds needed per method (two-sample normal approximation)."""
    diff = abs(float(min_detectable_diff))
    if diff <= 1e-9:
        return 1
    pooled_var = max(1e-9, 0.5 * (float(std_a) ** 2 + float(std_b) ** 2))
    # z_{1-alpha/2} ~ 1.96 for 0.05, z_{power} ~ 0.84 for 0.80
    z_alpha = 1.96 if alpha <= 0.05 else 1.645
    z_power = 0.8416 if power >= 0.80 else 0.5244
    n_est = (2.0 * pooled_var * ((z_alpha + z_power) ** 2)) / (diff**2)
    return max(2, int(math.ceil(n_est)))


def run_statistical_comparison(
    experiment_repo: Any,
    parameter_repo: Any,
    signal_repo: Any = None,
    scenario_repo: Any = None,
    *,
    baseline_method: str = "speculative",
    seeds: Optional[Sequence[int]] = None,
    n_boot: int = 1000,
    n_perm: int = 2000,
) -> dict[str, Any]:
    """Compute distributions, bootstrap CIs, effect sizes, and permutation p-values per method."""
    records = load_evidence_records(
        experiment_repo,
        parameter_repo,
        signal_repo,
        seeds=list(seeds) if seeds is not None else None,
    )

    by_method: dict[str, list[dict[str, Any]]] = {}
    for rec in records:
        method = str(rec.get("generation_method") or "unknown")
        by_method.setdefault(method, []).append(rec["parameters"])

    numeric_by_method: dict[str, dict[str, list[float]]] = {}
    all_fields: set[str] = set()
    for method, plist in by_method.items():
        num_cols, _ = extract_numeric_and_categorical(plist)
        numeric_by_method[method] = num_cols
        all_fields.update(num_cols.keys())

    method_summaries: dict[str, Any] = {}
    for method, num_cols in sorted(numeric_by_method.items()):
        fields_out: dict[str, Any] = {}
        for field_name in sorted(all_fields):
            vals = num_cols.get(field_name, [])
            if not vals:
                continue
            mean_val = round(statistics.mean(vals), 6)
            std_val = round(statistics.stdev(vals), 6) if len(vals) >= 2 else 0.0
            ci_lo, ci_hi = bootstrap_ci(vals, n_boot=n_boot)
            fields_out[field_name] = {
                "n": len(vals),
                "mean": mean_val,
                "std": std_val,
                "bootstrap_ci_95": [ci_lo, ci_hi],
            }
        method_summaries[method] = {
            "n_records": len(by_method.get(method, [])),
            "fields": fields_out,
        }

    comparisons_vs_baseline: dict[str, Any] = {}
    base_cols = numeric_by_method.get(baseline_method, {})
    for method, num_cols in sorted(numeric_by_method.items()):
        if method == baseline_method:
            continue
        comp_fields: dict[str, Any] = {}
        for field_name in sorted(all_fields):
            a_vals = base_cols.get(field_name, [])
            b_vals = num_cols.get(field_name, [])
            if not a_vals or not b_vals:
                continue
            std_a = statistics.stdev(a_vals) if len(a_vals) >= 2 else 0.1
            std_b = statistics.stdev(b_vals) if len(b_vals) >= 2 else 0.1
            diff = statistics.mean(b_vals) - statistics.mean(a_vals)
            comp_fields[field_name] = {
                "n_baseline": len(a_vals),
                "n_method": len(b_vals),
                "mean_diff": round(diff, 6),
                "cohens_d": cohens_d(a_vals, b_vals),
                "permutation_p_value": permutation_test(a_vals, b_vals, n_perm=n_perm),
                "estimated_seeds_needed": estimate_required_seeds(
                    std_a,
                    std_b,
                    diff if abs(diff) > 1e-6 else max(0.05, 0.5 * max(std_a, std_b)),
                ),
            }
        comparisons_vs_baseline[f"{method}_vs_{baseline_method}"] = comp_fields

    return {
        "baseline_method": baseline_method,
        "methods": method_summaries,
        "comparisons_vs_baseline": comparisons_vs_baseline,
    }
