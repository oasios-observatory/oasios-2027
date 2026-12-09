"""Trend detection with adequacy gating, MDC checks, permutation nulls, and Benjamini-Hochberg correction."""

from __future__ import annotations

import math
import uuid
from datetime import date
from typing import Any, Optional, Sequence

import numpy as np

from analysis.adequacy import (
    evaluate_indicator_adequacy,
    mann_kendall_p_value,
    theil_sen_slope,
)
from analysis.hypothesis_tests import benjamini_hochberg
from database.repositories.collection_repository import CollectionRepository
from database.repositories.indicator_repository import IndicatorRepository
from database.repositories.trend_repository import TrendRepository


def _iso_week(ts_str: str) -> str:
    dt = date.fromisoformat(str(ts_str)[:10])
    iso = dt.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def build_indicator_series(
    indicator_repository: IndicatorRepository,
    indicator_id: str,
) -> dict[str, Any]:
    """Build time-ordered distinct-period series from indicator_observations."""
    raw = sorted(
        indicator_repository.get_observations(indicator_id),
        key=lambda r: (str(r.get("fetched_at") or ""), str(r.get("id") or "")),
    )
    by_period: dict[tuple[str, str], dict[str, Any]] = {}
    for row in raw:
        by_period[(str(row["period_start"]), str(row["period_end"]))] = row
    ordered = sorted(
        by_period.values(),
        key=lambda r: (str(r["observed_at"]), str(r["period_start"])),
    )
    if not ordered:
        return {
            "dates": [],
            "t_years": np.array([], dtype=float),
            "values": np.array([], dtype=float),
        }
    dates = [date.fromisoformat(str(r["observed_at"])[:10]) for r in ordered]
    t_years = np.array([(d - dates[0]).days / 365.25 for d in dates], dtype=float)
    vals = np.array([float(r["value"]) for r in ordered], dtype=float)
    return {"dates": [d.isoformat() for d in dates], "t_years": t_years, "values": vals}


def build_coverage_adjusted_signal_series(
    trend_repository: TrendRepository,
    collection_repository: CollectionRepository,
    category: str,
) -> dict[str, Any]:
    """Build coverage-adjusted signal share series: (items in category) / (total source items per week)."""
    rows = trend_repository.get_reviewed_signal_week_rows()
    events = collection_repository.get_source_events()
    events_by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for ev in events:
        k = (str(ev["source_id"]), str(ev.get("iso_week") or ""))
        events_by_key.setdefault(k, []).append(
            {
                "event_id": ev["event_id"],
                "source_id": ev["source_id"],
                "iso_week": ev.get("iso_week"),
                "event_type": ev["event_type"],
                "event_date": ev["event_date"],
                "description": ev["description"],
            }
        )

    # Group by (source_name, iso_week) so we always divide by that source's total items that week
    sw_items: dict[tuple[str, str], list[bool]] = {}
    for r in rows:
        src = str(r.get("source_name") or "unknown").strip().lower()
        wk = _iso_week(str(r.get("ts") or "2026-01-01"))
        is_cat = (
            str(r.get("classification") or "").strip().lower()
            == category.strip().lower()
        )
        sw_items.setdefault((src, wk), []).append(is_cat)

    # Aggregate weekly across sources using mean of per-source weekly shares
    by_week: dict[str, list[float]] = {}
    week_sw_keys: dict[str, list[tuple[str, str]]] = {}
    matched_events: list[dict[str, Any]] = []
    for (src, wk), flags in sorted(sw_items.items()):
        total_in_sw = len(flags)
        if total_in_sw == 0:
            continue
        share = sum(1 for f in flags if f) / float(total_in_sw)
        by_week.setdefault(wk, []).append(share)
        week_sw_keys.setdefault(wk, []).append((src, wk))
        if (src, wk) in events_by_key:
            matched_events.extend(events_by_key[(src, wk)])

    weeks = sorted(by_week.keys())
    shares = np.array([float(np.mean(by_week[w])) for w in weeks], dtype=float)
    t_years = np.array([i / 52.0 for i in range(len(weeks))], dtype=float)
    return {
        "weeks": weeks,
        "t_years": t_years,
        "values": shares,
        "sw_items": sw_items,
        "week_sw_keys": week_sw_keys,
        "source_events": matched_events,
    }


def build_tool_health_series(trend_repository: TrendRepository) -> list[dict[str, Any]]:
    """Build operational Tool Health weekly series (kept separate from World Signals)."""
    fit_rows = trend_repository.get_tool_health_fitness_rows()
    by_week: dict[str, list[float]] = {}
    for r in fit_rows:
        wk = _iso_week(str(r.get("created_at") or "2026-01-01"))
        by_week.setdefault(wk, []).append(float(r["fitness"]))
    weeks = sorted(by_week.keys())
    vals = np.array([float(np.mean(by_week[w])) for w in weeks], dtype=float)
    t_years = np.array([i / 52.0 for i in range(len(weeks))], dtype=float)
    return [
        {
            "series_id": "tool_health:mean_fitness",
            "scope": "tool_health",
            "weeks": weeks,
            "t_years": t_years,
            "values": vals,
            "source_events": [],
        }
    ]


def detect_slope_trend(
    t_years: np.ndarray,
    values: np.ndarray,
    *,
    alpha: float = 0.05,
    n_bootstrap: int = 200,
    seed: int = 42,
) -> dict[str, Any]:
    """Theil-Sen slope with Mann-Kendall test and bootstrap 95% CI."""
    n = len(values)
    slope, intercept = theil_sen_slope(t_years, values)
    p_raw = mann_kendall_p_value(values)
    rng = np.random.default_rng(seed)
    boot_slopes: list[float] = []
    if n >= 4:
        for _ in range(n_bootstrap):
            idx = np.sort(rng.integers(0, n, size=n))
            b_t = t_years[idx]
            b_y = values[idx]
            if float(b_t[-1] - b_t[0]) > 0.0:
                bs, _ = theil_sen_slope(b_t, b_y)
                boot_slopes.append(bs)
    if boot_slopes:
        ci_lo = round(float(np.percentile(boot_slopes, 2.5)), 6)
        ci_hi = round(float(np.percentile(boot_slopes, 97.5)), 6)
    else:
        ci_lo = round(slope, 6)
        ci_hi = round(slope, 6)
    return {
        "slope": round(slope, 6),
        "p_value_raw": round(p_raw, 6),
        "interval_low": ci_lo,
        "interval_high": ci_hi,
        "alpha": alpha,
    }


def detect_changepoints_binseg(
    values: np.ndarray,
    *,
    min_seg: int = 5,
    penalty_scale: float = 2.0,
) -> dict[str, Any]:
    """Binary segmentation mean-shift change-point detector with BIC-style penalty."""
    n = len(values)
    if n < 2 * min_seg:
        return {"changepoints": [], "max_shift": 0.0}

    total_var = float(np.var(values))
    if total_var <= 1e-12:
        return {"changepoints": [], "max_shift": 0.0}

    penalty = penalty_scale * math.log(max(n, 2)) * total_var
    cps: list[int] = []
    max_shift = 0.0

    def _split(start: int, end: int) -> None:
        nonlocal max_shift
        seg_len = end - start
        if seg_len < 2 * min_seg:
            return
        seg = values[start:end]
        seg_sse = float(np.sum((seg - np.mean(seg)) ** 2))
        best_gain = -1.0
        best_idx = -1
        best_delta = 0.0
        for cut in range(min_seg, seg_len - min_seg + 1):
            left = seg[:cut]
            right = seg[cut:]
            sse_split = float(
                np.sum((left - np.mean(left)) ** 2)
                + np.sum((right - np.mean(right)) ** 2)
            )
            gain = seg_sse - sse_split
            if gain > best_gain:
                best_gain = gain
                best_idx = start + cut
                best_delta = abs(float(np.mean(right) - np.mean(left)))
        if best_gain > penalty and best_idx >= 0:
            cps.append(best_idx)
            max_shift = max(max_shift, best_delta)
            _split(start, best_idx)
            _split(best_idx, end)

    _split(0, n)
    cps.sort()
    return {"changepoints": cps, "max_shift": round(max_shift, 6)}


def detect_bursts(
    values: np.ndarray,
    *,
    baseline_window: int = 12,
    recent_window: int = 4,
    z_threshold: float = 2.5,
) -> dict[str, Any]:
    """Detect bursts where a recent window deviates from its preceding baseline window."""
    n = len(values)
    if n < baseline_window + recent_window:
        return {"burst_windows": [], "peak_z": 0.0}
    bursts: list[int] = []
    peak_z = 0.0
    for end in range(baseline_window + recent_window, n + 1):
        base = values[end - recent_window - baseline_window : end - recent_window]
        rec = values[end - recent_window : end]
        med = float(np.median(base))
        mad = float(np.median(np.abs(base - med))) * 1.4826
        scale = mad if mad > 1e-9 else float(np.std(base))
        diff = float(np.mean(rec)) - med
        if scale <= 1e-9:
            if abs(diff) <= 1e-9:
                continue
            z = 999.0 if diff > 0 else -999.0
        else:
            z = diff / (scale / math.sqrt(recent_window))
        if abs(z) >= z_threshold:
            bursts.append(end - recent_window)
            peak_z = max(peak_z, abs(z))
    return {"burst_windows": bursts, "peak_z": round(peak_z, 4)}


def null_permutation_fpr(
    values: np.ndarray,
    *,
    alpha: float = 0.05,
    n_null: int = 200,
    seed: int = 42,
) -> float:
    """Measure empirical false-positive rate of Mann-Kendall on shuffled copies."""
    if len(values) < 4 or n_null <= 0:
        return 0.0
    rng = np.random.default_rng(seed)
    fp = 0
    for _ in range(n_null):
        if mann_kendall_p_value(rng.permutation(values)) <= alpha:
            fp += 1
    return round(fp / float(n_null), 4)


def _coverage_resampling_ci(
    cov_series: dict[str, Any],
    *,
    n_cov_boot: int = 200,
    seed: int = 42,
) -> tuple[float, float]:
    """Resample items within each (source, week) to quantify coverage uncertainty on slope."""
    weeks = cov_series["weeks"]
    t_years = cov_series["t_years"]
    sw_items = cov_series["sw_items"]
    week_sw_keys = cov_series["week_sw_keys"]
    if len(weeks) < 2:
        return 0.0, 0.0
    rng = np.random.default_rng(seed)
    slopes: list[float] = []
    for _ in range(n_cov_boot):
        boot_vals = np.zeros(len(weeks), dtype=float)
        for wi, wk in enumerate(weeks):
            shares_w: list[float] = []
            for key in week_sw_keys[wk]:
                flags = sw_items[key]
                m = len(flags)
                idx = rng.integers(0, m, size=m)
                shares_w.append(sum(1 for i in idx if flags[int(i)]) / float(m))
            boot_vals[wi] = float(np.mean(shares_w))
        s, _ = theil_sen_slope(t_years, boot_vals)
        slopes.append(s)
    return round(float(np.percentile(slopes, 2.5)), 6), round(
        float(np.percentile(slopes, 97.5)), 6
    )


def evaluate_series_trend(
    *,
    run_id: str,
    scope: str,
    series_id: str,
    t_years: np.ndarray,
    values: np.ndarray,
    adequacy_status: Optional[str] = None,
    mdc_value: Optional[float] = None,
    source_events: Optional[Sequence[dict[str, Any]]] = None,
    cov_series: Optional[dict[str, Any]] = None,
    min_length: int = 20,
    alpha: float = 0.05,
    n_null: int = 200,
    seed: int = 42,
    snapshot_id: Optional[str] = None,
) -> dict[str, Any]:
    """Run safeguarded trend detection on a single series (before cross-series BH adjustment)."""
    n = int(len(values))
    adequacy_label = "marginal data" if adequacy_status == "marginal" else None
    params_used = {
        "min_length": min_length,
        "alpha": alpha,
        "n_null": n_null,
        "seed": seed,
    }

    if adequacy_status == "insufficient" or n < min_length:
        reason = (
            "adequacy is insufficient"
            if adequacy_status == "insufficient"
            else f"n={n} < min_length={min_length}"
        )
        return {
            "run_id": run_id,
            "snapshot_id": snapshot_id,
            "scope": scope,
            "series_id": series_id,
            "method": "theil_sen_mann_kendall+binseg+burst",
            "n": n,
            "parameters": params_used,
            "statistic": None,
            "change_size": None,
            "interval_low": None,
            "interval_high": None,
            "interval_label": "conditional on the model structure",
            "p_value_raw": None,
            "p_value_adjusted": None,
            "correction_method": "benjamini_hochberg",
            "null_false_positive_rate": None,
            "adequacy_status": adequacy_status,
            "adequacy_label": (
                "insufficient data"
                if adequacy_status == "insufficient"
                else adequacy_label
            ),
            "mdc_value": mdc_value,
            "below_mdc": False,
            "survives_correction": False,
            "status_label": "insufficient_data",
            "changepoints": [],
            "burst_windows": [],
            "source_events": list(source_events or []),
            "notes": f"insufficient data ({reason})",
        }

    slope_res = detect_slope_trend(t_years, values, alpha=alpha, seed=seed)
    cp_res = detect_changepoints_binseg(values)
    burst_res = detect_bursts(values)
    fpr = null_permutation_fpr(values, alpha=alpha, n_null=n_null, seed=seed)

    ci_lo = slope_res["interval_low"]
    ci_hi = slope_res["interval_high"]
    if cov_series is not None:
        cov_lo, cov_hi = _coverage_resampling_ci(cov_series, seed=seed)
        ci_lo = min(ci_lo, cov_lo)
        ci_hi = max(ci_hi, cov_hi)

    below_mdc = mdc_value is not None and abs(float(slope_res["slope"])) < float(
        mdc_value
    )

    return {
        "run_id": run_id,
        "snapshot_id": snapshot_id,
        "scope": scope,
        "series_id": series_id,
        "method": "theil_sen_mann_kendall+binseg+burst",
        "n": n,
        "parameters": params_used,
        "statistic": slope_res["slope"],
        "change_size": slope_res["slope"],
        "interval_low": ci_lo,
        "interval_high": ci_hi,
        "interval_label": "conditional on the model structure",
        "p_value_raw": slope_res["p_value_raw"],
        "p_value_adjusted": slope_res["p_value_raw"],
        "correction_method": "benjamini_hochberg",
        "null_false_positive_rate": fpr,
        "adequacy_status": adequacy_status,
        "adequacy_label": adequacy_label,
        "mdc_value": mdc_value,
        "below_mdc": below_mdc,
        "survives_correction": False,
        "status_label": "pending",
        "changepoints": cp_res["changepoints"],
        "burst_windows": burst_res["burst_windows"],
        "source_events": list(source_events or []),
        "notes": "conditional on the model structure",
    }


def apply_multiple_comparison_safeguards(
    raw_results: Sequence[dict[str, Any]],
    *,
    alpha: float = 0.05,
) -> list[dict[str, Any]]:
    """Apply Benjamini-Hochberg correction across all tested series and finalize status labels."""
    out = [dict(r) for r in raw_results]
    tested_indices = [
        i
        for i, r in enumerate(out)
        if r.get("status_label") != "insufficient_data"
        and r.get("p_value_raw") is not None
    ]
    if tested_indices:
        p_raws = [float(out[i]["p_value_raw"]) for i in tested_indices]
        p_adjs = benjamini_hochberg(p_raws)
        for idx, p_adj in zip(tested_indices, p_adjs):
            r = out[idx]
            r["p_value_adjusted"] = p_adj
            survives = p_adj <= alpha
            r["survives_correction"] = survives
            if r.get("below_mdc"):
                r["status_label"] = "below_detectable_change"
                r["notes"] = (
                    f"below detectable change (|slope| < MDC={r.get('mdc_value')}); conditional on the model structure"
                )
            elif survives:
                r["status_label"] = "trend_detected"
            else:
                r["status_label"] = "not_significant"
    return out


def run_trend_detection(
    *,
    indicator_repository: IndicatorRepository,
    collection_repository: CollectionRepository,
    trend_repository: TrendRepository,
    signal_categories: Sequence[str] = (
        "alignment_and_safety",
        "compute_and_hardware",
        "governance_and_policy",
        "capability_scaling",
    ),
    min_length: int = 20,
    alpha: float = 0.05,
    n_null: int = 200,
    seed: int = 42,
    snapshot_id: Optional[str] = None,
) -> dict[str, Any]:
    """Run safeguarded trend detection across world indicators, coverage-adjusted signals, and Tool Health."""
    run_id = str(uuid.uuid4())
    candidates: list[dict[str, Any]] = []

    # 1. World Indicators
    for ind in indicator_repository.list_indicators():
        iid = str(ind["id"])
        ad = indicator_repository.get_latest_adequacy(iid)
        if ad is None:
            ad = evaluate_indicator_adequacy(indicator_repository, iid, persist=True)
        series = build_indicator_series(indicator_repository, iid)
        candidates.append(
            evaluate_series_trend(
                run_id=run_id,
                scope="world_indicator",
                series_id=iid,
                t_years=series["t_years"],
                values=series["values"],
                adequacy_status=str(ad["adequacy_status"]),
                mdc_value=ad.get("mdc_value"),
                min_length=min_length,
                alpha=alpha,
                n_null=n_null,
                seed=seed,
                snapshot_id=snapshot_id,
            )
        )

    # 2. Coverage-adjusted Signal Series
    for cat in signal_categories:
        cov_s = build_coverage_adjusted_signal_series(
            trend_repository, collection_repository, cat
        )
        candidates.append(
            evaluate_series_trend(
                run_id=run_id,
                scope="world_coverage_signal",
                series_id=f"signal_share:{cat}",
                t_years=cov_s["t_years"],
                values=cov_s["values"],
                adequacy_status=None,
                mdc_value=None,
                source_events=cov_s["source_events"],
                cov_series=cov_s,
                min_length=min_length,
                alpha=alpha,
                n_null=n_null,
                seed=seed,
                snapshot_id=snapshot_id,
            )
        )

    # 3. Tool Health Series (separate)
    for th in build_tool_health_series(trend_repository):
        candidates.append(
            evaluate_series_trend(
                run_id=run_id,
                scope="tool_health",
                series_id=th["series_id"],
                t_years=th["t_years"],
                values=th["values"],
                adequacy_status=None,
                mdc_value=None,
                min_length=min_length,
                alpha=alpha,
                n_null=n_null,
                seed=seed,
                snapshot_id=snapshot_id,
            )
        )

    finalized = apply_multiple_comparison_safeguards(candidates, alpha=alpha)
    persisted = [trend_repository.record_trend_result(r) for r in finalized]
    return {
        "run_id": run_id,
        "count": len(persisted),
        "results": persisted,
    }
