"""Deterministic signpost evaluator and per-archetype indicator alignment summary (no LLM calls)."""

from __future__ import annotations

from typing import Any, Optional

import numpy as np

from analysis.adequacy import evaluate_indicator_adequacy
from database.repositories.indicator_repository import IndicatorRepository
from database.repositories.signpost_repository import SignpostRepository
from database.repositories.trend_repository import TrendRepository

ALIGNMENT_DISCLAIMER = (
    "Indicator alignment is evidence status for each archetype separately. "
    "Several archetypes can align at once, and values are not normalized across archetypes. "
    "Conditional on the signpost definitions and hypotheses, which are assumptions."
)


def _compare_interval_to_threshold(
    interval_low: float,
    interval_high: float,
    operator: str,
    threshold: float,
) -> str:
    lo = min(float(interval_low), float(interval_high))
    hi = max(float(interval_low), float(interval_high))
    thr = float(threshold)
    if operator == ">=":
        if lo >= thr:
            return "triggered"
        if hi < thr:
            return "not_triggered"
        return "uncertain"
    if operator == ">":
        if lo > thr:
            return "triggered"
        if hi <= thr:
            return "not_triggered"
        return "uncertain"
    if operator == "<=":
        if hi <= thr:
            return "triggered"
        if lo > thr:
            return "not_triggered"
        return "uncertain"
    if operator == "<":
        if hi < thr:
            return "triggered"
        if lo >= thr:
            return "not_triggered"
        return "uncertain"
    raise ValueError(f"Unsupported threshold operator: {operator!r}")


def _evaluate_signal_share_signpost(
    *,
    category: str,
    signal_repository: Any,
    operator: str,
    threshold: float,
    n_boot: int = 200,
    seed: int = 42,
) -> dict[str, Any]:
    """Propagate classification_confidence into coverage-adjusted category share via fixed-seed resampling."""
    all_sigs = signal_repository.get_all(include_excluded=False, reviewed_only=True)
    if len(all_sigs) < 2:
        return {
            "status": "insufficient_data",
            "evidence_value": None,
            "interval_low": None,
            "interval_high": None,
            "uncertainty_label": "conditional on the classifier",
            "adequacy_status": "insufficient",
            "adequacy_label": "insufficient data",
            "inputs": {"n_signals": len(all_sigs)},
        }

    target_cat = category.strip().lower()
    confs = np.array(
        [
            float(
                s.get("classification_confidence")
                if s.get("classification_confidence") is not None
                else 0.7
            )
            for s in all_sigs
        ],
        dtype=float,
    )
    confs = np.clip(confs, 0.0, 1.0)
    is_target = np.array(
        [
            str(s.get("classification") or "").strip().lower() == target_cat
            for s in all_sigs
        ],
        dtype=bool,
    )
    point_share = float(np.mean(is_target))

    rng = np.random.default_rng(seed)
    boot_shares = np.empty(n_boot, dtype=float)
    for b in range(n_boot):
        draws = rng.random(len(all_sigs))
        # When draw <= confidence, keep assigned label; otherwise flip to non-target/uncertain
        kept_target = np.where(
            is_target, draws <= confs, draws > (confs + (1.0 - confs) * 0.9)
        )
        boot_shares[b] = float(np.mean(kept_target))

    ci_lo = round(float(np.percentile(boot_shares, 2.5)), 6)
    ci_hi = round(float(np.percentile(boot_shares, 97.5)), 6)
    status = _compare_interval_to_threshold(ci_lo, ci_hi, operator, threshold)
    return {
        "status": status,
        "evidence_value": round(point_share, 6),
        "interval_low": ci_lo,
        "interval_high": ci_hi,
        "uncertainty_label": "conditional on the classifier",
        "adequacy_status": "adequate",
        "adequacy_label": None,
        "inputs": {
            "n_signals": len(all_sigs),
            "n_boot": n_boot,
            "seed": seed,
            "category": target_cat,
        },
    }


def evaluate_signpost(
    signpost: dict[str, Any],
    *,
    indicator_repository: IndicatorRepository,
    trend_repository: TrendRepository,
    signal_repository: Optional[Any] = None,
    snapshot_id: Optional[str] = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Evaluate a single active signpost purely from indicator values, trend results, and intervals."""
    if signpost.get("status") != "active":
        raise ValueError(
            f"Signpost {signpost.get('id')!r} is '{signpost.get('status')}' and cannot be evaluated."
        )

    ind_id = str(signpost["indicator_id"])
    cond_type = str(signpost.get("condition_type") or "threshold")
    op = str(signpost["threshold_operator"])
    thr = float(signpost["threshold_value"])

    if ind_id.startswith("signal_share:") and signal_repository is not None:
        cat = ind_id.split(":", 1)[1]
        res = _evaluate_signal_share_signpost(
            category=cat,
            signal_repository=signal_repository,
            operator=op,
            threshold=thr,
            seed=seed,
        )
        return {
            "signpost_id": str(signpost["id"]),
            "snapshot_id": snapshot_id,
            "trend_result_id": None,
            **res,
        }

    ad = indicator_repository.get_latest_adequacy(ind_id)
    if ad is None and indicator_repository.get_indicator(ind_id) is not None:
        ad = evaluate_indicator_adequacy(indicator_repository, ind_id, persist=True)

    adequacy_status = str(ad["adequacy_status"]) if ad else "insufficient"
    adequacy_label = (
        "marginal data"
        if adequacy_status == "marginal"
        else ("insufficient data" if adequacy_status == "insufficient" else None)
    )

    if adequacy_status == "insufficient":
        return {
            "signpost_id": str(signpost["id"]),
            "snapshot_id": snapshot_id,
            "status": "insufficient_data",
            "evidence_value": None,
            "interval_low": None,
            "interval_high": None,
            "uncertainty_label": "conditional on the model structure",
            "trend_result_id": None,
            "adequacy_status": adequacy_status,
            "adequacy_label": adequacy_label,
            "inputs": {"reason": "indicator adequacy is insufficient"},
        }

    if cond_type == "trend":
        trends = [
            t
            for t in trend_repository.list_trend_results(scope="world_indicator")
            if t["series_id"] == ind_id
        ]
        latest_t = trends[0] if trends else None
        if (
            latest_t is None
            or latest_t["status_label"] == "insufficient_data"
            or latest_t.get("interval_low") is None
        ):
            return {
                "signpost_id": str(signpost["id"]),
                "snapshot_id": snapshot_id,
                "status": "insufficient_data",
                "evidence_value": None,
                "interval_low": None,
                "interval_high": None,
                "uncertainty_label": "conditional on the model structure",
                "trend_result_id": str(latest_t["id"]) if latest_t else None,
                "adequacy_status": adequacy_status,
                "adequacy_label": adequacy_label,
                "inputs": {"reason": "no adequate trend result"},
            }
        ev_val = float(latest_t["statistic"])
        ci_lo = float(latest_t["interval_low"])
        ci_hi = float(latest_t["interval_high"])
        st = _compare_interval_to_threshold(ci_lo, ci_hi, op, thr)
        return {
            "signpost_id": str(signpost["id"]),
            "snapshot_id": snapshot_id,
            "status": st,
            "evidence_value": ev_val,
            "interval_low": ci_lo,
            "interval_high": ci_hi,
            "uncertainty_label": "conditional on the model structure",
            "trend_result_id": str(latest_t["id"]),
            "adequacy_status": adequacy_status,
            "adequacy_label": adequacy_label,
            "inputs": {"trend_result_id": latest_t["id"], "threshold": f"{op} {thr}"},
        }

    # Threshold condition on indicator value + noise interval
    obs = indicator_repository.get_observations(ind_id)
    if len(obs) < 2:
        return {
            "signpost_id": str(signpost["id"]),
            "snapshot_id": snapshot_id,
            "status": "insufficient_data",
            "evidence_value": None,
            "interval_low": None,
            "interval_high": None,
            "uncertainty_label": "conditional on the model structure",
            "trend_result_id": None,
            "adequacy_status": adequacy_status,
            "adequacy_label": adequacy_label,
            "inputs": {"n_observations": len(obs)},
        }

    latest_val = float(obs[-1]["value"])
    noise = float(ad.get("noise_level") or 0.0) if ad else 0.0
    half_width = 1.96 * noise
    ci_lo = round(latest_val - half_width, 6)
    ci_hi = round(latest_val + half_width, 6)
    st = _compare_interval_to_threshold(ci_lo, ci_hi, op, thr)
    return {
        "signpost_id": str(signpost["id"]),
        "snapshot_id": snapshot_id,
        "status": st,
        "evidence_value": round(latest_val, 6),
        "interval_low": ci_lo,
        "interval_high": ci_hi,
        "uncertainty_label": "conditional on the model structure",
        "trend_result_id": None,
        "adequacy_status": adequacy_status,
        "adequacy_label": adequacy_label,
        "inputs": {
            "latest_observed_at": obs[-1]["observed_at"],
            "noise_level": noise,
            "threshold": f"{op} {thr}",
        },
    }


def evaluate_all_signposts(
    *,
    signpost_repository: SignpostRepository,
    indicator_repository: IndicatorRepository,
    trend_repository: TrendRepository,
    signal_repository: Optional[Any] = None,
    snapshot_id: Optional[str] = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Evaluate all active signposts (draft signposts are skipped) and compute alignment summary."""
    active_sps = signpost_repository.list_signposts(status="active")
    evaluated: list[dict[str, Any]] = []
    for sp in active_sps:
        ev = evaluate_signpost(
            sp,
            indicator_repository=indicator_repository,
            trend_repository=trend_repository,
            signal_repository=signal_repository,
            snapshot_id=snapshot_id,
            seed=seed,
        )
        recorded = signpost_repository.record_status(ev)
        evaluated.append({**sp, "latest_status": recorded})

    alignment = compute_alignment_summary(signpost_repository=signpost_repository)
    return {
        "evaluated_count": len(evaluated),
        "evaluated": evaluated,
        "alignment": alignment,
    }


def compute_alignment_summary(
    *,
    signpost_repository: SignpostRepository,
    include_non_discriminating: bool = False,
) -> dict[str, Any]:
    """Summarize indicator alignment per archetype separately without normalizing or ranking."""
    active_sps = signpost_repository.list_signposts(status="active")
    by_archetype: dict[str, dict[str, Any]] = {}
    non_disc: list[dict[str, Any]] = []

    for sp in active_sps:
        latest = signpost_repository.get_latest_status(str(sp["id"]))
        enriched = {**sp, "latest_status": latest}
        if sp.get("is_non_discriminating") and not include_non_discriminating:
            non_disc.append(enriched)
            continue

        arch = str(sp["archetype_id"])
        entry = by_archetype.setdefault(
            arch,
            {
                "archetype_id": arch,
                "discriminating_signposts_count": 0,
                "supporting_triggered": 0,
                "supporting_uncertain": 0,
                "supporting_insufficient": 0,
                "opposing_triggered": 0,
                "opposing_uncertain": 0,
                "opposing_insufficient": 0,
                "aligned": False,
            },
        )
        entry["discriminating_signposts_count"] += 1
        st = str((latest or {}).get("status") or "insufficient_data")
        prefix = "supporting" if sp["direction"] == "supports" else "opposing"
        if st == "triggered":
            entry[f"{prefix}_triggered"] += 1
        elif st == "uncertain":
            entry[f"{prefix}_uncertain"] += 1
        elif st == "insufficient_data":
            entry[f"{prefix}_insufficient"] += 1

    for entry in by_archetype.values():
        entry["aligned"] = bool(
            entry["supporting_triggered"] > 0 and entry["opposing_triggered"] == 0
        )

    return {
        "disclaimer": ALIGNMENT_DISCLAIMER,
        "archetypes": [by_archetype[k] for k in sorted(by_archetype.keys())],
        "non_discriminating_signposts": non_disc,
    }
