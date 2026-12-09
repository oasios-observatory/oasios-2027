"""Time-Series Workbench: data audit, 6 pre-registerable recipes, and synthetic practice mode."""

from __future__ import annotations

import math
from datetime import date
from pathlib import Path
from typing import Any, Optional, Sequence

import numpy as np

from analysis.adequacy import (
    _FREQ_CYCLE_OBS,
    _FREQ_INTERVAL_DAYS,
    estimate_mdc,
    load_adequacy_config,
    mann_kendall_p_value,
)
from analysis.hypothesis_tests import benjamini_hochberg, spearman_corr
from analysis.trend_detection import detect_bursts, detect_changepoints_binseg

DEFAULT_RECIPES_PATH = Path(__file__).resolve().parents[1] / "config" / "recipes.yaml"
UNCERTAINTY_LABEL = "conditional on the model structure"
CAUSATION_LABEL = "association, not causation"


def load_recipes_config(path: Optional[Path | str] = None) -> dict[str, Any]:
    target = Path(path) if path is not None else DEFAULT_RECIPES_PATH
    defaults: dict[str, Any] = {
        "growth_doubling": {
            "name": "Growth & Doubling Time",
            "min_n": 8,
            "assumptions": [],
            "caveats": [],
        },
        "change_points": {
            "name": "Mean-Shift Change Points",
            "min_n": 10,
            "assumptions": [],
            "caveats": [],
        },
        "growth_curve_comparison": {
            "name": "Growth-Curve Comparison",
            "min_n": 9,
            "min_train": 6,
            "min_test": 3,
            "assumptions": [],
            "caveats": [],
        },
        "lagged_association": {
            "name": "Lagged Spearman Association",
            "min_n": 10,
            "assumptions": [],
            "caveats": [],
        },
        "forecast_baselines": {
            "name": "Forecast Baselines",
            "min_n": 8,
            "assumptions": [],
            "caveats": [],
        },
        "decomposition": {
            "name": "Seasonal-Trend Decomposition",
            "min_n": 8,
            "min_cycles": 2,
            "assumptions": [],
            "caveats": [],
        },
    }
    if not target.exists():
        return defaults
    text = target.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        raw = yaml.safe_load(text) or {}
        loaded = raw.get("recipes") or {}
        for k, v in loaded.items():
            if isinstance(v, dict):
                defaults[k] = {**defaults.get(k, {}), **v}
        return defaults
    except ImportError:
        return defaults


def _base_labels(
    *,
    mode: str,
    adequacy_status: str,
    n: int,
    planned_status: str = "exploratory, unplanned",
    plan_hash: Optional[str] = None,
) -> dict[str, Any]:
    return {
        "mode": mode,
        "adequacy_status": adequacy_status,
        "n": int(n),
        "uncertainty_label": UNCERTAINTY_LABEL,
        "causation_label": CAUSATION_LABEL,
        "planned_status": planned_status,
        "plan_hash": plan_hash,
    }


def audit_series(
    observations: Sequence[dict[str, Any]],
    *,
    frequency: str = "monthly",
    adequacy_config: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Audit a time series for length, gaps, outliers, revisions, adequacy/MDC, mode share, and cautions."""
    ordered = sorted(
        observations,
        key=lambda r: (
            str(r.get("observed_at") or r.get("period_end") or ""),
            str(r.get("period_start") or ""),
        ),
    )
    n = len(ordered)
    if n == 0:
        return {
            "n": 0,
            "start_date": None,
            "end_date": None,
            "gaps_count": 0,
            "outliers": [],
            "revisions_count": 0,
            "adequacy_status": "insufficient",
            "mdc_value": None,
            "retrospective_share": 0.0,
            "real_time_share": 0.0,
            "mode": "retrospective",
            "caution_flags": ["very_short"],
            "summary": "Series has 0 observations; no analysis can be run.",
        }

    cfg = adequacy_config or load_adequacy_config()
    dates = [
        date.fromisoformat(str(r.get("observed_at") or r.get("period_end"))[:10])
        for r in ordered
    ]
    vals = np.array([float(r["value"]) for r in ordered], dtype=float)
    t_years = np.array([(d - dates[0]).days / 365.25 for d in dates], dtype=float)

    expected_days = _FREQ_INTERVAL_DAYS.get(frequency.lower(), 30.4375)
    gaps: list[dict[str, Any]] = []
    for i in range(1, n):
        diff = (dates[i] - dates[i - 1]).days
        if diff > expected_days * 1.75:
            gaps.append(
                {
                    "from": dates[i - 1].isoformat(),
                    "to": dates[i].isoformat(),
                    "days": diff,
                }
            )

    # Outliers via robust MAD z-score > 3.5
    med = float(np.median(vals))
    mad = float(np.median(np.abs(vals - med))) * 1.4826
    outliers: list[dict[str, Any]] = []
    if mad > 1e-12:
        for i, v in enumerate(vals):
            z = abs(float(v) - med) / mad
            if z > 3.5:
                outliers.append(
                    {
                        "index": i,
                        "date": dates[i].isoformat(),
                        "value": float(v),
                        "z_mad": round(z, 3),
                    }
                )

    # Revisions: duplicate period_start keys
    period_counts: dict[str, int] = {}
    retro_n = 0
    rt_n = 0
    for r in ordered:
        ps = str(r.get("period_start") or r.get("observed_at") or "")
        period_counts[ps] = period_counts.get(ps, 0) + 1
        m = str(
            r.get("mode") or ("retrospective" if r.get("backfilled") else "real_time")
        )
        if m == "retrospective":
            retro_n += 1
        else:
            rt_n += 1
    revisions_count = sum(max(0, c - 1) for c in period_counts.values())

    history_days = (dates[-1] - dates[0]).days
    min_obs = int(cfg.get("min_observations", 20))
    min_days = int(cfg.get("min_history_days", 365))
    if n >= 6:
        mdc_val, _ = estimate_mdc(
            t_years,
            vals,
            alpha=float(cfg.get("alpha", 0.05)),
            target_power=float(cfg.get("target_power", 0.80)),
            n_runs=min(300, int(cfg.get("simulation_runs", 500))),
            seed=int(cfg.get("seed", 42)),
        )
    else:
        mdc_val = None
    mdc_res = {"mdc_value": mdc_val}

    if n < min_obs or history_days < min_days:
        adeq_status = "insufficient"
    elif len(gaps) > 0 or revisions_count / max(n, 1) > float(
        cfg.get("max_revision_rate", 0.30)
    ):
        adeq_status = "marginal"
    else:
        adeq_status = "adequate"

    cautions: list[str] = []
    if n < 12:
        cautions.append("very_short")
    if len(set(round(float(v), 8) for v in vals)) <= 3:
        cautions.append("few_distinct_values")
    if n >= 3:
        diffs = np.abs(np.diff(vals))
        diff_med = float(np.median(diffs))
        diff_mad = float(np.median(np.abs(diffs - diff_med))) * 1.4826
        scale = diff_mad if diff_mad > 1e-9 else float(np.std(diffs))
        if scale > 1e-9 and float(np.max(diffs)) > 4.0 * scale + diff_med:
            cautions.append("sudden_level_jump")

    retro_share = retro_n / n
    rt_share = rt_n / n
    dominant_mode = "retrospective" if retro_share >= rt_share else "real_time"
    summary = (
        f"Audited {n} {frequency} observations ({dates[0].isoformat()} to {dates[-1].isoformat()}); "
        f"adequacy={adeq_status}, mode={dominant_mode} ({retro_share:.0%} retrospective), "
        f"gaps={len(gaps)}, outliers={len(outliers)}, cautions={', '.join(cautions) or 'none'}."
    )
    return {
        "n": n,
        "start_date": dates[0].isoformat(),
        "end_date": dates[-1].isoformat(),
        "history_days": history_days,
        "gaps_count": len(gaps),
        "gaps": gaps,
        "outliers": outliers,
        "revisions_count": revisions_count,
        "adequacy_status": adeq_status,
        "mdc_value": mdc_res.get("mdc_value"),
        "retrospective_share": round(retro_share, 4),
        "real_time_share": round(rt_share, 4),
        "mode": dominant_mode,
        "caution_flags": cautions,
        "summary": summary,
    }


def _extract_xy(
    observations: Sequence[dict[str, Any]], frequency: str
) -> tuple[list[str], np.ndarray, np.ndarray]:
    ordered = sorted(
        observations,
        key=lambda r: (
            str(r.get("observed_at") or r.get("period_end") or ""),
            str(r.get("period_start") or ""),
        ),
    )
    dates = [
        str(r.get("observed_at") or r.get("period_end") or "")[:10] for r in ordered
    ]
    vals = np.array([float(r["value"]) for r in ordered], dtype=float)
    t = np.arange(len(vals), dtype=float)
    return dates, t, vals


def recipe_growth_doubling(
    observations: Sequence[dict[str, Any]],
    *,
    frequency: str = "monthly",
    min_n: int = 8,
    seed: int = 42,
    planned_status: str = "exploratory, unplanned",
    plan_hash: Optional[str] = None,
) -> dict[str, Any]:
    """Log-linear growth rate and doubling time with bootstrap CI and residual checks."""
    audit = audit_series(observations, frequency=frequency)
    labels = _base_labels(
        mode=audit["mode"],
        adequacy_status=audit["adequacy_status"],
        n=audit["n"],
        planned_status=planned_status,
        plan_hash=plan_hash,
    )
    if audit["n"] < min_n:
        return {
            **labels,
            "recipe": "growth_doubling",
            "status": "refused",
            "reason": f"Series too short (n={audit['n']} < min_n={min_n}).",
        }
    dates, t, y = _extract_xy(observations, frequency)
    if np.any(y <= 0.0):
        return {
            **labels,
            "recipe": "growth_doubling",
            "status": "refused",
            "reason": "Log-linear fit requires strictly positive values (> 0).",
        }

    log_y = np.log(y)
    slope, intercept = np.polyfit(t, log_y, 1)
    pred_log = intercept + slope * t
    resid = log_y - pred_log
    ss_res = float(np.sum(resid**2))
    ss_tot = float(np.sum((log_y - np.mean(log_y)) ** 2))
    r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 1e-12 else 0.0

    # Residual lag-1 autocorrelation
    lag1_ac = (
        float(np.corrcoef(resid[:-1], resid[1:])[0, 1])
        if len(resid) > 3 and np.std(resid) > 1e-12
        else 0.0
    )

    rng = np.random.default_rng(seed)
    boot_slopes: list[float] = []
    n = len(t)
    for _ in range(250):
        idx = rng.integers(0, n, size=n)
        bt, by = t[idx], log_y[idx]
        if np.std(bt) > 1e-12:
            bs, _ = np.polyfit(bt, by, 1)
            boot_slopes.append(float(bs))
    ci_lo = float(np.percentile(boot_slopes, 2.5)) if boot_slopes else float(slope)
    ci_hi = float(np.percentile(boot_slopes, 97.5)) if boot_slopes else float(slope)

    doubling_periods = (
        (math.log(2.0) / float(slope)) if abs(float(slope)) > 1e-9 else None
    )
    p_mk = mann_kendall_p_value(y)

    return {
        **labels,
        "recipe": "growth_doubling",
        "status": "ok",
        "growth_rate_per_period": round(float(slope), 6),
        "growth_rate_ci_95": [round(ci_lo, 6), round(ci_hi, 6)],
        "doubling_periods": (
            round(doubling_periods, 4) if doubling_periods is not None else None
        ),
        "r2_log": round(r2, 4),
        "residual_std": round(float(np.std(resid)), 6),
        "residual_lag1_autocorr": round(lag1_ac, 4),
        "null_comparison": {"mann_kendall_p": round(p_mk, 6)},
        "dates": dates,
        "fitted": [round(float(math.exp(v)), 6) for v in pred_log],
        "caveats": [UNCERTAINTY_LABEL, CAUSATION_LABEL],
    }


def recipe_change_points(
    observations: Sequence[dict[str, Any]],
    *,
    frequency: str = "monthly",
    min_n: int = 10,
    min_seg: int = 4,
    n_permutations: int = 200,
    seed: int = 42,
    planned_status: str = "exploratory, unplanned",
    plan_hash: Optional[str] = None,
) -> dict[str, Any]:
    """Mean-shift change points via binary segmentation with permutation null comparison."""
    audit = audit_series(observations, frequency=frequency)
    labels = _base_labels(
        mode=audit["mode"],
        adequacy_status=audit["adequacy_status"],
        n=audit["n"],
        planned_status=planned_status,
        plan_hash=plan_hash,
    )
    if audit["n"] < min_n:
        return {
            **labels,
            "recipe": "change_points",
            "status": "refused",
            "reason": f"Series too short (n={audit['n']} < min_n={min_n}).",
        }
    dates, _, vals = _extract_xy(observations, frequency)
    cp_res = detect_changepoints_binseg(vals, min_seg=min_seg)
    burst_res = detect_bursts(vals)

    rng = np.random.default_rng(seed)
    null_shifts: list[float] = []
    for _ in range(n_permutations):
        perm = rng.permutation(vals)
        pr = detect_changepoints_binseg(perm, min_seg=min_seg)
        null_shifts.append(float(pr["max_shift"]))
    obs_shift = float(cp_res["max_shift"])
    p_null = (
        (1.0 + sum(1 for s in null_shifts if s >= obs_shift)) / (1.0 + n_permutations)
        if cp_res["changepoints"]
        else 1.0
    )

    cp_dates = [dates[i] for i in cp_res["changepoints"] if 0 <= i < len(dates)]
    return {
        **labels,
        "recipe": "change_points",
        "status": "ok",
        "changepoint_indices": cp_res["changepoints"],
        "changepoint_dates": cp_dates,
        "max_shift": obs_shift,
        "burst_windows": burst_res["burst_windows"],
        "null_comparison": {
            "null_model": "shuffled_permutation",
            "n_permutations": n_permutations,
            "p_value": round(p_null, 6),
        },
        "caveats": [UNCERTAINTY_LABEL, CAUSATION_LABEL],
    }


def _aic_bic(n: int, sse: float, k_params: int) -> tuple[float, float]:
    mse = max(sse / max(n, 1), 1e-12)
    aic = n * math.log(mse) + 2 * k_params
    bic = n * math.log(mse) + k_params * math.log(max(n, 1))
    return round(aic, 4), round(bic, 4)


def recipe_growth_curve_comparison(
    observations: Sequence[dict[str, Any]],
    *,
    frequency: str = "monthly",
    cutoff_date: Optional[str] = None,
    min_train: int = 6,
    min_test: int = 3,
    planned_status: str = "exploratory, unplanned",
    plan_hash: Optional[str] = None,
) -> dict[str, Any]:
    """Fit linear, exponential, and logistic curves strictly before cut-off and score held-out remainder."""
    audit = audit_series(observations, frequency=frequency)
    labels = _base_labels(
        mode=audit["mode"],
        adequacy_status=audit["adequacy_status"],
        n=audit["n"],
        planned_status=planned_status,
        plan_hash=plan_hash,
    )
    dates, t, y = _extract_xy(observations, frequency)
    n = len(y)
    if n < min_train + min_test:
        return {
            **labels,
            "recipe": "growth_curve_comparison",
            "status": "refused",
            "reason": f"Series too short (n={n} < {min_train + min_test} required for train+test split).",
        }

    if cutoff_date:
        split_idx = sum(1 for d in dates if d <= cutoff_date[:10])
    else:
        split_idx = int(math.floor(n * 0.7))

    if split_idx < min_train or (n - split_idx) < min_test:
        return {
            **labels,
            "recipe": "growth_curve_comparison",
            "status": "refused",
            "reason": f"Insufficient points around cut-off (train={split_idx} < {min_train} or test={n - split_idx} < {min_test}).",
        }

    t_tr, y_tr = t[:split_idx], y[:split_idx]
    t_te, y_te = t[split_idx:], y[split_idx:]

    models: dict[str, dict[str, Any]] = {}

    # 1. Linear
    b_lin, a_lin = np.polyfit(t_tr, y_tr, 1)
    pred_tr_lin = a_lin + b_lin * t_tr
    pred_te_lin = a_lin + b_lin * t_te
    sse_tr_lin = float(np.sum((y_tr - pred_tr_lin) ** 2))
    aic_lin, bic_lin = _aic_bic(len(y_tr), sse_tr_lin, 2)
    models["linear"] = {
        "train_rmse": round(float(np.sqrt(sse_tr_lin / len(y_tr))), 4),
        "test_rmse": round(float(np.sqrt(np.mean((y_te - pred_te_lin) ** 2))), 4),
        "test_mae": round(float(np.mean(np.abs(y_te - pred_te_lin))), 4),
        "aic": aic_lin,
        "bic": bic_lin,
    }

    # 2. Exponential (fit on positive training values only)
    if np.all(y_tr > 0):
        b_exp, log_a_exp = np.polyfit(t_tr, np.log(y_tr), 1)
        a_exp = math.exp(float(log_a_exp))
        pred_tr_exp = a_exp * np.exp(np.clip(float(b_exp) * t_tr, -50, 50))
        pred_te_exp = a_exp * np.exp(np.clip(float(b_exp) * t_te, -50, 50))
        sse_tr_exp = float(np.sum((y_tr - pred_tr_exp) ** 2))
        aic_exp, bic_exp = _aic_bic(len(y_tr), sse_tr_exp, 2)
        models["exponential"] = {
            "train_rmse": round(float(np.sqrt(sse_tr_exp / len(y_tr))), 4),
            "test_rmse": round(float(np.sqrt(np.mean((y_te - pred_te_exp) ** 2))), 4),
            "test_mae": round(float(np.mean(np.abs(y_te - pred_te_exp))), 4),
            "aic": aic_exp,
            "bic": bic_exp,
        }
    else:
        models["exponential"] = {"status": "skipped_non_positive"}

    # 3. Logistic: K / (1 + exp(-r * (t - t0))) via deterministic grid search on training set ONLY
    y_max_tr = float(np.max(y_tr))
    y_min_tr = float(np.min(y_tr))
    best_sse = float("inf")
    best_params = (max(y_max_tr * 1.1, 1.0), 0.2, float(np.median(t_tr)))
    for k_mult in (1.05, 1.25, 1.5, 2.0, 3.0):
        K = max(y_max_tr * k_mult, y_min_tr + 1.0)
        for r_val in (0.05, 0.1, 0.2, 0.35, 0.5, 0.8):
            for t0 in np.linspace(float(t_tr[0]), float(t_tr[-1]) * 1.5, 8):
                pred = K / (1.0 + np.exp(-np.clip(r_val * (t_tr - t0), -50, 50)))
                sse = float(np.sum((y_tr - pred) ** 2))
                if sse < best_sse:
                    best_sse = sse
                    best_params = (K, r_val, float(t0))
    K_b, r_b, t0_b = best_params
    pred_te_log = K_b / (1.0 + np.exp(-np.clip(r_b * (t_te - t0_b), -50, 50)))
    aic_log, bic_log = _aic_bic(len(y_tr), best_sse, 3)
    models["logistic"] = {
        "K": round(K_b, 4),
        "r": round(r_b, 4),
        "t0": round(t0_b, 4),
        "train_rmse": round(float(np.sqrt(best_sse / len(y_tr))), 4),
        "test_rmse": round(float(np.sqrt(np.mean((y_te - pred_te_log) ** 2))), 4),
        "test_mae": round(float(np.mean(np.abs(y_te - pred_te_log))), 4),
        "aic": aic_log,
        "bic": bic_log,
    }

    valid_models = {k: v for k, v in models.items() if "test_rmse" in v}
    best_model = (
        min(valid_models, key=lambda k: valid_models[k]["test_rmse"])
        if valid_models
        else None
    )

    return {
        **labels,
        "recipe": "growth_curve_comparison",
        "status": "ok",
        "cutoff_date": dates[split_idx - 1],
        "n_train": split_idx,
        "n_test": n - split_idx,
        "models": models,
        "best_heldout_model": best_model,
        "caveats": [UNCERTAINTY_LABEL, CAUSATION_LABEL],
    }


def recipe_lagged_association(
    cause_observations: Sequence[dict[str, Any]],
    effect_observations: Sequence[dict[str, Any]],
    *,
    lags: Sequence[int] = (0, 1, 2, 3),
    n_permutations: int = 300,
    alpha: float = 0.05,
    min_n: int = 10,
    seed: int = 42,
    planned_status: str = "exploratory, unplanned",
    plan_hash: Optional[str] = None,
) -> dict[str, Any]:
    """Lagged Spearman association with shuffled permutation null and BH-FDR correction."""
    c_map = {
        str(r.get("period_start") or r.get("observed_at"))[:10]: float(r["value"])
        for r in cause_observations
    }
    e_map = {
        str(r.get("period_start") or r.get("observed_at"))[:10]: float(r["value"])
        for r in effect_observations
    }
    common = sorted(set(c_map.keys()) & set(e_map.keys()))
    audit = audit_series(cause_observations)
    labels = _base_labels(
        mode=audit["mode"],
        adequacy_status=audit["adequacy_status"],
        n=len(common),
        planned_status=planned_status,
        plan_hash=plan_hash,
    )
    if len(common) < min_n:
        return {
            **labels,
            "recipe": "lagged_association",
            "status": "refused",
            "reason": f"Aligned series too short (n={len(common)} < min_n={min_n}).",
        }

    x_all = np.array([c_map[k] for k in common], dtype=float)
    y_all = np.array([e_map[k] for k in common], dtype=float)
    rng = np.random.default_rng(seed)
    lag_rows: list[dict[str, Any]] = []
    raw_ps: list[float] = []

    for lag in lags:
        if lag < 0 or len(x_all) - lag < 5:
            continue
        x = x_all[: len(x_all) - lag] if lag > 0 else x_all
        y = y_all[lag:] if lag > 0 else y_all
        rho = spearman_corr(x, y)
        ge = 0
        for _ in range(n_permutations):
            yp = rng.permutation(y)
            if abs(spearman_corr(x, yp)) >= abs(rho):
                ge += 1
        p_raw = (1.0 + ge) / (1.0 + n_permutations)
        raw_ps.append(p_raw)
        lag_rows.append(
            {
                "lag": int(lag),
                "n": len(x),
                "spearman_rho": round(rho, 4),
                "p_raw": round(p_raw, 6),
            }
        )

    adj_ps = benjamini_hochberg(raw_ps)
    for row, pa in zip(lag_rows, adj_ps):
        row["p_adjusted"] = pa
        row["significant"] = pa <= alpha

    best_lag = max(lag_rows, key=lambda r: abs(r["spearman_rho"])) if lag_rows else None
    return {
        **labels,
        "recipe": "lagged_association",
        "status": "ok",
        "lags": lag_rows,
        "best_lag": best_lag,
        "null_comparison": {
            "null_model": "shuffled_permutation_bh_fdr",
            "n_permutations": n_permutations,
            "alpha": alpha,
        },
        "caveats": [UNCERTAINTY_LABEL, CAUSATION_LABEL],
    }


def recipe_forecast_baselines(
    observations: Sequence[dict[str, Any]],
    *,
    frequency: str = "monthly",
    min_n: int = 8,
    planned_status: str = "exploratory, unplanned",
    plan_hash: Optional[str] = None,
) -> dict[str, Any]:
    """Rolling-origin evaluation of naive, drift, and seasonal_naive baselines."""
    audit = audit_series(observations, frequency=frequency)
    labels = _base_labels(
        mode=audit["mode"],
        adequacy_status=audit["adequacy_status"],
        n=audit["n"],
        planned_status=planned_status,
        plan_hash=plan_hash,
    )
    if audit["n"] < min_n:
        return {
            **labels,
            "recipe": "forecast_baselines",
            "status": "refused",
            "reason": f"Series too short (n={audit['n']} < min_n={min_n}).",
        }

    _, _, y = _extract_xy(observations, frequency)
    n = len(y)
    cycle = _FREQ_CYCLE_OBS.get(frequency.lower(), 12)
    start_origin = max(3, n // 2)

    errs: dict[str, list[float]] = {"naive": [], "drift": [], "seasonal_naive": []}
    for orig in range(start_origin, n - 1):
        actual = float(y[orig + 1])
        # Naive
        errs["naive"].append(actual - float(y[orig]))
        # Drift
        drift_slope = (float(y[orig]) - float(y[0])) / max(orig, 1)
        errs["drift"].append(actual - (float(y[orig]) + drift_slope))
        # Seasonal naive
        s_idx = orig + 1 - cycle
        s_pred = float(y[s_idx]) if s_idx >= 0 else float(y[orig])
        errs["seasonal_naive"].append(actual - s_pred)

    baselines: list[dict[str, Any]] = []
    latest_forecasts = {
        "naive": float(y[-1]),
        "drift": float(y[-1]) + ((float(y[-1]) - float(y[0])) / max(n - 1, 1)),
        "seasonal_naive": float(y[-cycle]) if n >= cycle else float(y[-1]),
    }
    for meth, e_list in errs.items():
        arr = np.array(e_list, dtype=float)
        baselines.append(
            {
                "method": meth,
                "horizon": 1,
                "rmse": round(float(np.sqrt(np.mean(arr**2))), 4),
                "mae": round(float(np.mean(np.abs(arr))), 4),
                "latest_forecast": round(latest_forecasts[meth], 4),
                "n_origins": len(e_list),
            }
        )

    return {
        **labels,
        "recipe": "forecast_baselines",
        "status": "ok",
        "baselines": baselines,
        "caveats": [UNCERTAINTY_LABEL, CAUSATION_LABEL],
    }


def recipe_decomposition(
    observations: Sequence[dict[str, Any]],
    *,
    frequency: str = "monthly",
    min_cycles: int = 2,
    planned_status: str = "exploratory, unplanned",
    plan_hash: Optional[str] = None,
) -> dict[str, Any]:
    """Additive trend + seasonal + residual decomposition gated on >= 2 full cycles."""
    audit = audit_series(observations, frequency=frequency)
    cycle = max(2, _FREQ_CYCLE_OBS.get(frequency.lower(), 12))
    req_n = min_cycles * cycle
    labels = _base_labels(
        mode=audit["mode"],
        adequacy_status=audit["adequacy_status"],
        n=audit["n"],
        planned_status=planned_status,
        plan_hash=plan_hash,
    )
    if audit["n"] < req_n:
        return {
            **labels,
            "recipe": "decomposition",
            "status": "refused",
            "reason": f"Requires at least {min_cycles} full cycles ({req_n} points for {frequency}; found {audit['n']}).",
        }

    dates, _, y = _extract_xy(observations, frequency)
    n = len(y)
    half = cycle // 2
    trend = np.empty(n, dtype=float)
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        trend[i] = float(np.mean(y[lo:hi]))

    detrended = y - trend
    seasonal_means = np.zeros(cycle, dtype=float)
    for c_idx in range(cycle):
        seasonal_means[c_idx] = float(np.mean(detrended[c_idx::cycle]))
    seasonal_means -= float(np.mean(seasonal_means))
    seasonal = np.array([seasonal_means[i % cycle] for i in range(n)], dtype=float)
    residual = y - trend - seasonal

    return {
        **labels,
        "recipe": "decomposition",
        "status": "ok",
        "cycle_length": cycle,
        "dates": dates,
        "trend": [round(float(v), 4) for v in trend],
        "seasonal": [round(float(v), 4) for v in seasonal],
        "residual": [round(float(v), 4) for v in residual],
        "residual_std": round(float(np.std(residual)), 4),
        "caveats": [UNCERTAINTY_LABEL, CAUSATION_LABEL],
    }


def generate_practice_series(
    kind: str,
    *,
    n: int = 36,
    seed: int = 42,
) -> dict[str, Any]:
    """Generate clearly-labeled synthetic practice series (never persisted to real tables)."""
    rng = np.random.default_rng(seed)
    t = np.arange(n, dtype=float)
    dates: list[str] = []
    y_num, m_num = 2023, 1
    for _ in range(n):
        dates.append(f"{y_num:04d}-{m_num:02d}-28")
        m_num += 1
        if m_num > 12:
            m_num = 1
            y_num += 1

    if kind == "exponential":
        vals = 10.0 * np.exp(0.10 * t) + rng.normal(0.0, 0.3, size=n)
        vals = np.maximum(vals, 0.1)
        planted = {
            "truth": "exponential",
            "growth_rate": 0.10,
            "doubling_periods": round(math.log(2.0) / 0.10, 3),
        }
    elif kind == "change_point":
        cp = n // 2
        vals = np.concatenate([np.full(cp, 10.0), np.full(n - cp, 25.0)]) + rng.normal(
            0.0, 0.8, size=n
        )
        planted = {"truth": "change_point", "changepoint_index": cp, "shift": 15.0}
    elif kind == "saturation":
        vals = 100.0 / (1.0 + np.exp(-0.25 * (t - n * 0.4))) + rng.normal(
            0.0, 0.5, size=n
        )
        planted = {"truth": "logistic_saturation", "K": 100.0, "r": 0.25}
    elif kind == "lag":
        cause = np.cumsum(rng.normal(0.2, 1.0, size=n)) + 20.0
        effect = np.roll(cause, 2) * 1.5 + rng.normal(0.0, 0.4, size=n)
        effect[:2] = cause[0] * 1.5
        planted = {"truth": "lagged_association", "lag": 2}
        return {
            "synthetic": True,
            "kind": kind,
            "planted": planted,
            "observations": [
                {
                    "period_start": d[:7] + "-01",
                    "period_end": d,
                    "observed_at": d,
                    "value": float(v),
                    "mode": "retrospective",
                    "backfilled": 1,
                }
                for d, v in zip(dates, cause)
            ],
            "effect_observations": [
                {
                    "period_start": d[:7] + "-01",
                    "period_end": d,
                    "observed_at": d,
                    "value": float(v),
                    "mode": "retrospective",
                    "backfilled": 1,
                }
                for d, v in zip(dates, effect)
            ],
        }
    else:  # pure_noise
        vals = 50.0 + rng.normal(0.0, 2.0, size=n)
        planted = {"truth": "pure_noise"}

    return {
        "synthetic": True,
        "kind": kind,
        "planted": planted,
        "observations": [
            {
                "period_start": d[:7] + "-01",
                "period_end": d,
                "observed_at": d,
                "value": float(v),
                "mode": "retrospective",
                "backfilled": 1,
            }
            for d, v in zip(dates, vals)
        ],
    }
