"""OASIOS Claims Calibration and Proper Scoring Rules."""

from __future__ import annotations

import math
from datetime import date
from pathlib import Path
from typing import Any, Optional, Sequence

UNCERTAINTY_LABEL = "conditional on the model structure, which is assumed"
BINARY_OUTCOMES = frozenset({"occurred", "did_not_occur"})
NON_BINARY_OUTCOMES = frozenset({"ambiguous", "unresolvable"})
_POSITIVE_PREDICTED = frozenset({"occurred", "yes", "true", "1", "hit"})


def brier_score(probs: Sequence[float], outcomes: Sequence[int]) -> float:
    """Compute mean Brier score: (1/N) * sum((p_i - y_i)^2). Lower is better."""
    if len(probs) != len(outcomes):
        raise ValueError("probs and outcomes must have the same length.")
    if not probs:
        raise ValueError("Cannot compute Brier score on empty inputs.")
    total = 0.0
    for p, y in zip(probs, outcomes):
        pf = float(p)
        if not (0.0 <= pf <= 1.0):
            raise ValueError(f"Probability out of [0, 1]: {pf}")
        yi = int(y)
        if yi not in (0, 1):
            raise ValueError(f"Binary outcome must be 0 or 1, got {yi}")
        total += (pf - yi) ** 2
    return total / len(probs)


def log_score(
    probs: Sequence[float], outcomes: Sequence[int], *, eps: float = 1e-6
) -> float:
    """Compute mean negative log-likelihood (log score). Lower is better."""
    if len(probs) != len(outcomes):
        raise ValueError("probs and outcomes must have the same length.")
    if not probs:
        raise ValueError("Cannot compute log score on empty inputs.")
    total = 0.0
    for p, y in zip(probs, outcomes):
        pf = float(p)
        if not (0.0 <= pf <= 1.0):
            raise ValueError(f"Probability out of [0, 1]: {pf}")
        yi = int(y)
        if yi not in (0, 1):
            raise ValueError(f"Binary outcome must be 0 or 1, got {yi}")
        clipped = min(1.0 - eps, max(eps, pf))
        total += -(yi * math.log(clipped) + (1 - yi) * math.log(1.0 - clipped))
    return total / len(probs)


def skill_score(model_score: float, baseline_score: float) -> Optional[float]:
    """Compute skill score 1 - (model_score / baseline_score). Positive beats baseline."""
    if baseline_score <= 0.0:
        return None
    return 1.0 - (float(model_score) / float(baseline_score))


def wilson_interval(
    successes: int, total: int, *, z: float = 1.96
) -> tuple[float, float]:
    """Compute 95% Wilson score confidence interval for a binomial proportion."""
    if total <= 0:
        return (0.0, 1.0)
    p_hat = successes / total
    z2 = z * z
    denom = 1.0 + z2 / total
    center = (p_hat + z2 / (2.0 * total)) / denom
    half = (z * math.sqrt((p_hat * (1.0 - p_hat) + z2 / (4.0 * total)) / total)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def compute_reliability_table(
    probs: Sequence[float],
    outcomes: Sequence[int],
    *,
    num_bins: int = 10,
    min_resolved: int = 20,
) -> dict[str, Any]:
    """
    Build binned reliability table with Wilson confidence intervals.
    Refuses to build a curve when len(probs) < min_resolved.
    """
    n = len(probs)
    if n != len(outcomes):
        raise ValueError("probs and outcomes must have the same length.")
    if n < min_resolved:
        return {
            "status": "insufficient_data",
            "message": f"insufficient data: {n} resolved probabilistic claims < minimum {min_resolved} required for reliability curve",
            "n": n,
            "min_resolved": min_resolved,
            "num_bins": num_bins,
            "bins": [],
            "uncertainty_label": UNCERTAINTY_LABEL,
        }

    buckets: list[list[tuple[float, int]]] = [[] for _ in range(num_bins)]
    for p, y in zip(probs, outcomes):
        pf = float(p)
        idx = min(num_bins - 1, max(0, int(pf * num_bins)))
        buckets[idx].append((pf, int(y)))

    bins_out: list[dict[str, Any]] = []
    for idx, items in enumerate(buckets):
        low = idx / num_bins
        high = (idx + 1) / num_bins
        cnt = len(items)
        if cnt == 0:
            continue
        mean_p = sum(p for p, _ in items) / cnt
        succ = sum(y for _, y in items)
        obs_freq = succ / cnt
        ci_low, ci_high = wilson_interval(succ, cnt)
        bins_out.append(
            {
                "bin_index": idx,
                "bin_low": round(low, 4),
                "bin_high": round(high, 4),
                "count": cnt,
                "mean_predicted": round(mean_p, 4),
                "observed_frequency": round(obs_freq, 4),
                "ci_low": round(ci_low, 4),
                "ci_high": round(ci_high, 4),
                "uncertainty_label": UNCERTAINTY_LABEL,
            }
        )

    return {
        "status": "ok",
        "message": "Reliability curve computed.",
        "n": n,
        "min_resolved": min_resolved,
        "num_bins": num_bins,
        "bins": bins_out,
        "uncertainty_label": UNCERTAINTY_LABEL,
    }


def plot_calibration_curve(
    reliability: dict[str, Any], output_path: Path | str
) -> Optional[Path]:
    """Render reliability diagram to PNG if status == 'ok'; return None otherwise."""
    if reliability.get("status") != "ok" or not reliability.get("bins"):
        return None

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    bins = reliability["bins"]
    xs = [b["mean_predicted"] for b in bins]
    ys = [b["observed_frequency"] for b in bins]
    err_low = [max(0.0, b["observed_frequency"] - b["ci_low"]) for b in bins]
    err_high = [max(0.0, b["ci_high"] - b["observed_frequency"]) for b in bins]

    fig, ax = plt.subplots(figsize=(5.5, 4.2))
    ax.plot(
        [0.0, 1.0],
        [0.0, 1.0],
        linestyle="--",
        color="gray",
        label="Perfect calibration",
    )
    ax.errorbar(
        xs,
        ys,
        yerr=[err_low, err_high],
        fmt="o-",
        capsize=4,
        color="#1f77b4",
        label=f"Observed (n={reliability['n']})",
    )
    for b in bins:
        ax.annotate(
            f"n={b['count']}",
            (b["mean_predicted"], b["observed_frequency"]),
            textcoords="offset points",
            xytext=(0, 7),
            ha="center",
            fontsize=7,
        )
    ax.set_xlim(-0.03, 1.03)
    ax.set_ylim(-0.03, 1.03)
    ax.set_xlabel("Mean Stated Probability")
    ax.set_ylabel("Observed Frequency")
    ax.set_title(
        f"Calibration Curve (n={reliability['n']})\n95% Wilson CI: {UNCERTAINTY_LABEL}",
        fontsize=9,
    )
    ax.legend(loc="upper left", fontsize=8)
    ax.grid(alpha=0.25)
    fig.tight_layout()

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(str(out), dpi=150)
    plt.close(fig)
    return out


def _horizon_bucket(claim: dict[str, Any]) -> str:
    created = str(claim.get("created_at") or "")[:10]
    res_date = str(claim.get("resolution_date") or "")[:10]
    if not created or not res_date:
        return "unknown"
    try:
        d0 = date.fromisoformat(created)
        d1 = date.fromisoformat(res_date)
    except ValueError:
        return "unknown"
    days = (d1 - d0).days
    if days < 30:
        return "<30d"
    if days <= 90:
        return "30-90d"
    return ">90d"


def _is_hit(predicted_outcome: str, actual_outcome: str) -> bool:
    pred_pos = str(predicted_outcome or "").strip().lower() in _POSITIVE_PREDICTED
    actual_pos = actual_outcome == "occurred"
    return pred_pos == actual_pos


def _score_subset(
    records: Sequence[dict[str, Any]],
    *,
    external_probabilities: Optional[dict[str, float]] = None,
) -> dict[str, Any]:
    """Score a slice of resolved binary probabilistic claims."""
    n = len(records)
    if n == 0:
        return {
            "n": 0,
            "brier_score": None,
            "log_score": None,
            "observed_rate": None,
            "baselines": {},
            "skill_scores": {},
        }

    probs = [float(r["predicted_probability"]) for r in records]
    outcomes = [int(r["binary_outcome"]) for r in records]
    obs_rate = sum(outcomes) / n
    bs = brier_score(probs, outcomes)
    ls = log_score(probs, outcomes)

    # 4 Baselines: 50%, base_rate, naive_extrapolation, last_value
    p_50 = [0.5] * n
    p_base = [
        (
            float(r["baseline_value"])
            if r.get("baseline_method") == "base_rate"
            and r.get("baseline_value") is not None
            and 0.0 <= float(r["baseline_value"]) <= 1.0
            else obs_rate
        )
        for r in records
    ]
    p_naive = [
        (
            float(r["baseline_value"])
            if r.get("baseline_method") == "naive_extrapolation"
            and r.get("baseline_value") is not None
            and 0.0 <= float(r["baseline_value"]) <= 1.0
            else 0.5
        )
        for r in records
    ]
    p_last = [
        (
            float(r["baseline_value"])
            if r.get("baseline_method") == "last_value"
            and r.get("baseline_value") is not None
            and 0.0 <= float(r["baseline_value"]) <= 1.0
            else 0.5
        )
        for r in records
    ]

    baseline_series: list[tuple[str, list[float]]] = [
        ("50_percent", p_50),
        ("base_rate", p_base),
        ("naive_extrapolation", p_naive),
        ("last_value", p_last),
    ]
    ext_coverage_n = 0
    if external_probabilities:
        ext_map = {str(k): float(v) for k, v in external_probabilities.items()}
        p_ext: list[float] = []
        for r in records:
            cid = str(r.get("id") or "")
            if cid in ext_map:
                ext_coverage_n += 1
                p_ext.append(ext_map[cid])
            else:
                p_ext.append(0.5)
        if ext_coverage_n > 0:
            baseline_series.append(("external_forecast", p_ext))

    baselines: dict[str, dict[str, Any]] = {}
    skill_scores: dict[str, dict[str, Optional[float]]] = {}
    for b_name, b_probs in baseline_series:
        b_bs = brier_score(b_probs, outcomes)
        b_ls = log_score(b_probs, outcomes)
        baselines[b_name] = {
            "brier_score": round(b_bs, 6),
            "log_score": round(b_ls, 6),
        }
        ss_bs = skill_score(bs, b_bs)
        ss_ls = skill_score(ls, b_ls)
        skill_scores[b_name] = {
            "brier_skill": round(ss_bs, 6) if ss_bs is not None else None,
            "log_skill": round(ss_ls, 6) if ss_ls is not None else None,
        }

    return {
        "n": n,
        "brier_score": round(bs, 6),
        "log_score": round(ls, 6),
        "observed_rate": round(obs_rate, 6),
        "baselines": baselines,
        "skill_scores": skill_scores,
        "external_coverage_n": ext_coverage_n,
    }


def _slice_records(
    records: Sequence[dict[str, Any]], key_fn: Any
) -> dict[str, dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for rec in records:
        k = str(key_fn(rec) or "unknown")
        groups.setdefault(k, []).append(rec)
    return {k: _score_subset(v) for k, v in sorted(groups.items())}


def score_claims(
    claims: Sequence[dict[str, Any]],
    *,
    min_resolved_for_curve: int = 20,
    num_bins: int = 10,
    external_probabilities: Optional[dict[str, float]] = None,
) -> dict[str, Any]:
    """
    Score resolved claims against outcomes and baselines, keeping assessed_by='llm'
    strictly separated from human_expert and external_forecast.
    """
    total_claims = len(claims)
    excluded_unresolved = 0
    excluded_non_binary = 0
    correction_histories: list[dict[str, Any]] = []

    prob_records: list[dict[str, Any]] = []
    hit_miss_records: list[dict[str, Any]] = []

    for claim in claims:
        resolutions = list(claim.get("resolutions") or [])
        latest = claim.get("latest_resolution")
        if latest is None and resolutions:
            latest = resolutions[-1]

        if latest is None:
            excluded_unresolved += 1
            continue

        if len(resolutions) > 1:
            correction_histories.append(
                {
                    "claim_id": claim.get("id"),
                    "title": claim.get("title"),
                    "latest_outcome": latest.get("outcome"),
                    "resolution_count": len(resolutions),
                    "history": [
                        {
                            "id": r.get("id"),
                            "outcome": r.get("outcome"),
                            "resolved_at": r.get("resolved_at"),
                            "supersedes_id": r.get("supersedes_id"),
                            "recorded_by": r.get("recorded_by"),
                        }
                        for r in resolutions
                    ],
                }
            )

        outcome = str(latest.get("outcome") or "").strip()
        if outcome in NON_BINARY_OUTCOMES or outcome not in BINARY_OUTCOMES:
            excluded_non_binary += 1
            continue

        binary_y = 1 if outcome == "occurred" else 0
        prob = claim.get("predicted_probability")
        if prob is None:
            hit = _is_hit(str(claim.get("predicted_outcome") or ""), outcome)
            hit_miss_records.append(
                {
                    "claim_id": claim.get("id"),
                    "title": claim.get("title"),
                    "assessed_by": str(claim.get("assessed_by") or "human_expert"),
                    "predicted_outcome": claim.get("predicted_outcome"),
                    "actual_outcome": outcome,
                    "hit": hit,
                }
            )
            continue

        prob_records.append(
            {
                **claim,
                "binary_outcome": binary_y,
                "predicted_probability": float(prob),
                "horizon_bucket": _horizon_bucket(claim),
            }
        )

    # Separate LLM-predicted claims from human/external claims
    llm_records = [r for r in prob_records if r.get("assessed_by") == "llm"]
    non_llm_records = [r for r in prob_records if r.get("assessed_by") != "llm"]

    overall_all = _score_subset(
        prob_records, external_probabilities=external_probabilities
    )
    overall_llm = _score_subset(
        llm_records, external_probabilities=external_probabilities
    )
    overall_non_llm = _score_subset(
        non_llm_records, external_probabilities=external_probabilities
    )

    reliability = compute_reliability_table(
        [r["predicted_probability"] for r in prob_records],
        [r["binary_outcome"] for r in prob_records],
        num_bins=num_bins,
        min_resolved=min_resolved_for_curve,
    )

    hits = sum(1 for r in hit_miss_records if r["hit"])
    misses = len(hit_miss_records) - hits
    hit_only_summary = {
        "n": len(hit_miss_records),
        "hits": hits,
        "misses": misses,
        "hit_rate": (
            round(hits / len(hit_miss_records), 4) if hit_miss_records else None
        ),
        "records": hit_miss_records,
    }

    n_prob = len(prob_records)
    small_n_warning: Optional[str] = None
    if n_prob < min_resolved_for_curve:
        small_n_warning = (
            f"Small sample warning: only {n_prob} resolved probabilistic claims "
            f"(minimum {min_resolved_for_curve} required for reliability curve)."
        )

    return {
        "total_claims": total_claims,
        "n_resolved_probabilistic": n_prob,
        "n_resolved_hit_only": len(hit_miss_records),
        "excluded_unresolved": excluded_unresolved,
        "excluded_non_binary": excluded_non_binary,
        "small_n_warning": small_n_warning,
        "uncertainty_label": UNCERTAINTY_LABEL,
        "overall": overall_all,
        "llm_assessed": overall_llm,
        "human_and_external": overall_non_llm,
        "hit_only": hit_only_summary,
        "reliability": reliability,
        "slices": {
            "assessed_by": _slice_records(
                prob_records, lambda r: r.get("assessed_by") or "unknown"
            ),
            "claim_type": _slice_records(
                prob_records,
                lambda r: r.get("claim_type") or r.get("baseline_method") or "unknown",
            ),
            "time_horizon": _slice_records(
                prob_records, lambda r: r.get("horizon_bucket") or "unknown"
            ),
            "archetype": _slice_records(
                prob_records, lambda r: r.get("archetype") or "unlinked"
            ),
        },
        "correction_histories": correction_histories,
    }
