"""Indicator adequacy evaluator and Minimum Detectable Change (MDC) simulator."""

from __future__ import annotations

import math
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np

from database.repositories.indicator_repository import IndicatorRepository

DEFAULT_ADEQUACY_THRESHOLDS: dict[str, Any] = {
    "min_observations": 20,
    "min_history_days": 365,
    "max_missing_rate": 0.25,
    "max_revision_rate": 0.30,
    "alpha": 0.05,
    "target_power": 0.80,
    "simulation_runs": 2000,
    "seed": 42,
    "method": "theil_sen_mann_kendall",
    "marginal_mdc_range_share": 0.50,
    "marginal_margin_ratio": 0.10,
}

_FREQ_INTERVAL_DAYS: dict[str, float] = {
    "daily": 1.0,
    "weekly": 7.0,
    "monthly": 30.4375,
    "quarterly": 91.3125,
    "annual": 365.25,
    "yearly": 365.25,
}

_FREQ_CYCLE_OBS: dict[str, int] = {
    "daily": 7,
    "weekly": 52,
    "monthly": 12,
    "quarterly": 4,
    "annual": 1,
    "yearly": 1,
}


def _parse_adequacy_yaml(text: str) -> dict[str, Any]:
    try:
        import yaml  # type: ignore

        raw = yaml.safe_load(text) or {}
        return {
            "defaults": dict(raw.get("defaults") or {}),
            "overrides": dict(raw.get("overrides") or {}),
        }
    except ImportError:
        pass

    result: dict[str, Any] = {"defaults": {}, "overrides": {}}
    section: Optional[str] = None
    cur_override: Optional[str] = None
    for raw_line in text.splitlines():
        if not raw_line.strip() or raw_line.strip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        stripped = raw_line.strip()
        if indent == 0 and stripped.endswith(":"):
            key = stripped[:-1].strip()
            if key in result:
                section = key
                cur_override = None
            continue
        if indent == 0 and ":" in stripped:
            key, rest = stripped.split(":", 1)
            if key.strip() == "overrides" and rest.strip() == "{}":
                result["overrides"] = {}
                section = None
            continue
        if section == "defaults" and ":" in stripped:
            k, v = stripped.split(":", 1)
            result["defaults"][k.strip()] = _coerce_scalar(v.strip())
        elif section == "overrides":
            if indent <= 2 and stripped.endswith(":"):
                cur_override = stripped[:-1].strip()
                result["overrides"][cur_override] = {}
            elif cur_override is not None and ":" in stripped:
                k, v = stripped.split(":", 1)
                result["overrides"][cur_override][k.strip()] = _coerce_scalar(v.strip())
    return result


def _coerce_scalar(raw: str) -> Any:
    if (raw.startswith('"') and raw.endswith('"')) or (
        raw.startswith("'") and raw.endswith("'")
    ):
        return raw[1:-1]
    if raw.lower() == "true":
        return True
    if raw.lower() == "false":
        return False
    try:
        return int(raw)
    except ValueError:
        pass
    try:
        return float(raw)
    except ValueError:
        return raw


def load_adequacy_config(
    config_path: str | Path = Path("config/adequacy.yaml"),
    *,
    indicator_id: Optional[str] = None,
) -> dict[str, Any]:
    """Load default thresholds and optional per-indicator overrides from config/adequacy.yaml."""
    merged = dict(DEFAULT_ADEQUACY_THRESHOLDS)
    path = Path(config_path)
    if path.exists():
        parsed = _parse_adequacy_yaml(path.read_text(encoding="utf-8"))
        merged.update(parsed.get("defaults") or {})
        if indicator_id and indicator_id in (parsed.get("overrides") or {}):
            merged.update(parsed["overrides"][indicator_id])
    return merged


def theil_sen_slope(t_years: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Compute Theil-Sen median slope (per year) and intercept."""
    n = len(y)
    if n < 2:
        return 0.0, float(y[0]) if n == 1 else 0.0
    i_idx, j_idx = np.triu_indices(n, k=1)
    dt = t_years[j_idx] - t_years[i_idx]
    valid = dt > 0
    if not np.any(valid):
        return 0.0, float(np.median(y))
    slopes = (y[j_idx[valid]] - y[i_idx[valid]]) / dt[valid]
    slope = float(np.median(slopes))
    intercept = float(np.median(y - slope * t_years))
    return slope, intercept


def mann_kendall_p_value(y: np.ndarray) -> float:
    """Compute two-sided Mann-Kendall trend test p-value (normal approximation with tie correction)."""
    n = len(y)
    if n < 4:
        return 1.0
    i_idx, j_idx = np.triu_indices(n, k=1)
    s = int(np.sum(np.sign(y[j_idx] - y[i_idx])))

    _, counts = np.unique(y, return_counts=True)
    tie_term = int(np.sum(counts * (counts - 1) * (2 * counts + 5)))
    var_s = (n * (n - 1) * (2 * n + 5) - tie_term) / 18.0
    if var_s <= 0.0:
        return 1.0
    if s > 0:
        z = (s - 1.0) / math.sqrt(var_s)
    elif s < 0:
        z = (s + 1.0) / math.sqrt(var_s)
    else:
        return 1.0
    return float(math.erfc(abs(z) / math.sqrt(2.0)))


def _mann_kendall_power_batch(
    t_years: np.ndarray,
    residuals: np.ndarray,
    slope_per_year: float,
    *,
    alpha: float,
    n_runs: int,
    rng: np.random.Generator,
) -> float:
    """Vectorized empirical detection power of Mann-Kendall under resampled residual noise."""
    n = len(t_years)
    if n < 4:
        return 0.0
    i_idx, j_idx = np.triu_indices(n, k=1)
    var_s_base = n * (n - 1) * (2 * n + 5) / 18.0
    sd_s = math.sqrt(var_s_base)
    # Normal two-sided critical Z for alpha
    # Approximate inverse normal via binary search on erfc for exactness with zero scipy dep
    lo_z, hi_z = 0.0, 6.0
    for _ in range(40):
        mid = 0.5 * (lo_z + hi_z)
        if math.erfc(mid / math.sqrt(2.0)) > alpha:
            lo_z = mid
        else:
            hi_z = mid
    z_crit = 0.5 * (lo_z + hi_z)
    s_crit = z_crit * sd_s + 1.0

    trend_vec = slope_per_year * t_years
    detected = 0
    batch_size = 500
    remaining = n_runs
    while remaining > 0:
        b = min(batch_size, remaining)
        noise = rng.choice(residuals, size=(b, n), replace=True)
        sim_y = noise + trend_vec[None, :]
        diffs = sim_y[:, j_idx] - sim_y[:, i_idx]
        s_vals = np.sum(np.sign(diffs), axis=1)
        detected += int(np.sum(np.abs(s_vals) >= s_crit))
        remaining -= b
    return float(detected / n_runs)


def estimate_mdc(
    t_years: np.ndarray,
    y: np.ndarray,
    *,
    alpha: float,
    target_power: float,
    n_runs: int,
    seed: int,
) -> tuple[Optional[float], float]:
    """Detrend with Theil-Sen, resample residuals, and binary-search MDC (units/year)."""
    n = len(y)
    if n < 4 or float(t_years[-1] - t_years[0]) <= 0.0:
        return None, 0.0

    slope, intercept = theil_sen_slope(t_years, y)
    residuals = y - (slope * t_years + intercept)
    noise_level = float(np.std(residuals, ddof=1)) if n > 1 else 0.0

    if noise_level <= 1e-12:
        return 0.0, 0.0

    span_years = float(t_years[-1] - t_years[0])
    obs_range = float(np.max(y) - np.min(y))
    hi = max(
        25.0 * noise_level / max(span_years, 0.25),
        10.0 * max(obs_range, noise_level) / max(span_years, 0.25),
    )
    lo = 0.0

    rng_check = np.random.default_rng(seed)
    max_power = _mann_kendall_power_batch(
        t_years, residuals, hi, alpha=alpha, n_runs=min(n_runs, 500), rng=rng_check
    )
    if max_power < target_power:
        return None, noise_level

    for _ in range(18):
        mid = 0.5 * (lo + hi)
        rng = np.random.default_rng(seed)
        pwr = _mann_kendall_power_batch(
            t_years, residuals, mid, alpha=alpha, n_runs=n_runs, rng=rng
        )
        if pwr >= target_power:
            hi = mid
        else:
            lo = mid
    return round(float(hi), 6), round(noise_level, 6)


def evaluate_indicator_adequacy(
    indicator_repository: IndicatorRepository,
    indicator_id: str,
    *,
    config_path: str | Path = Path("config/adequacy.yaml"),
    thresholds_override: Optional[dict[str, Any]] = None,
    snapshot_id: Optional[str] = None,
    persist: bool = True,
) -> dict[str, Any]:
    """Evaluate statistical adequacy and Minimum Detectable Change for one indicator."""
    ind = indicator_repository.get_indicator(indicator_id)
    if ind is None:
        raise ValueError(f"Unknown indicator_id: {indicator_id!r}")

    thresholds = load_adequacy_config(config_path, indicator_id=indicator_id)
    if thresholds_override:
        thresholds.update(thresholds_override)

    raw_obs = indicator_repository.get_observations(indicator_id)
    # Order by fetched_at ascending so later revisions replace earlier values for the same period
    raw_sorted = sorted(
        raw_obs, key=lambda r: (str(r.get("fetched_at") or ""), str(r.get("id") or ""))
    )

    n_realtime = sum(1 for r in raw_sorted if int(r.get("backfilled") or 0) == 0)
    n_backfilled = sum(1 for r in raw_sorted if int(r.get("backfilled") or 0) == 1)

    by_period: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in raw_sorted:
        key = (str(row["period_start"]), str(row["period_end"]))
        by_period.setdefault(key, []).append(row)

    distinct_periods = [rows[-1] for rows in by_period.values()]
    distinct_periods.sort(key=lambda r: (str(r["observed_at"]), str(r["period_start"])))

    n_obs = len(distinct_periods)
    revisions_count = sum(1 for rows in by_period.values() if len(rows) > 1)
    revision_rate = round(revisions_count / n_obs, 4) if n_obs > 0 else 0.0

    freq = str(ind.get("update_frequency") or "monthly").strip().lower()
    expected_interval = float(_FREQ_INTERVAL_DAYS.get(freq, 30.4375))

    if n_obs >= 1:
        dates = [
            date.fromisoformat(str(r["observed_at"])[:10]) for r in distinct_periods
        ]
        history_start = dates[0].isoformat()
        history_days = int((dates[-1] - dates[0]).days)
        if n_obs >= 2:
            gaps = [(dates[i] - dates[i - 1]).days for i in range(1, len(dates))]
            median_interval = round(float(np.median(gaps)), 2)
            expected_periods = max(
                n_obs, int(round(history_days / expected_interval)) + 1
            )
            missing_rate = round(max(0.0, 1.0 - (n_obs / expected_periods)), 4)
        else:
            median_interval = None
            missing_rate = 0.0
    else:
        dates = []
        history_start = None
        history_days = 0
        median_interval = None
        missing_rate = 1.0

    # Seasonality check: only testable with >= 2 full cycles
    cycle_len = _FREQ_CYCLE_OBS.get(freq, 12)
    seasonality_period: Optional[int] = None
    seasonality_strength: Optional[float] = None
    seasonality_status = "not testable"

    y_vals = np.array([float(r["value"]) for r in distinct_periods], dtype=float)
    if n_obs >= 2:
        t_years = np.array([(d - dates[0]).days / 365.25 for d in dates], dtype=float)
    else:
        t_years = np.zeros(n_obs, dtype=float)

    if cycle_len > 1 and n_obs >= 2 * cycle_len:
        slope_ts, intercept_ts = theil_sen_slope(t_years, y_vals)
        detrended = y_vals - (slope_ts * t_years + intercept_ts)
        var_tot = float(np.var(detrended))
        if var_tot > 0.0:
            seasonal_means = np.zeros(n_obs, dtype=float)
            for phase in range(cycle_len):
                idx = np.arange(phase, n_obs, cycle_len)
                seasonal_means[idx] = np.mean(detrended[idx])
            var_rem = float(np.var(detrended - seasonal_means))
            seasonality_strength = round(max(0.0, 1.0 - (var_rem / var_tot)), 4)
        else:
            seasonality_strength = 0.0
        seasonality_period = cycle_len
        seasonality_status = "tested"

    mdc_value, noise_level = estimate_mdc(
        t_years,
        y_vals,
        alpha=float(thresholds["alpha"]),
        target_power=float(thresholds["target_power"]),
        n_runs=int(thresholds["simulation_runs"]),
        seed=int(thresholds["seed"]),
    )

    # Status classification & reasons
    insufficient_reasons: list[str] = []
    marginal_reasons: list[str] = []

    min_obs = int(thresholds["min_observations"])
    min_days = int(thresholds["min_history_days"])
    max_miss = float(thresholds["max_missing_rate"])
    max_rev = float(thresholds["max_revision_rate"])
    margin = float(thresholds["marginal_margin_ratio"])
    mdc_range_share = float(thresholds["marginal_mdc_range_share"])

    if n_obs < min_obs:
        insufficient_reasons.append(f"observations below minimum ({n_obs} < {min_obs})")
    elif n_obs < math.ceil(min_obs * (1.0 + margin)):
        marginal_reasons.append(f"observations close to minimum ({n_obs} vs {min_obs})")

    if history_days < min_days:
        insufficient_reasons.append(
            f"history below minimum ({history_days}d < {min_days}d)"
        )
    elif history_days < math.ceil(min_days * (1.0 + margin)):
        marginal_reasons.append(
            f"history close to minimum ({history_days}d vs {min_days}d)"
        )

    if missing_rate > max_miss:
        insufficient_reasons.append(
            f"missing rate above maximum ({missing_rate:.2f} > {max_miss:.2f})"
        )
    elif missing_rate > max_miss * (1.0 - margin) and missing_rate > 0.0:
        marginal_reasons.append(
            f"missing rate close to maximum ({missing_rate:.2f} vs {max_miss:.2f})"
        )

    if revision_rate > max_rev:
        insufficient_reasons.append(
            f"revision rate above maximum ({revision_rate:.2f} > {max_rev:.2f})"
        )
    elif revision_rate > max_rev * (1.0 - margin) and revision_rate > 0.0:
        marginal_reasons.append(
            f"revision rate close to maximum ({revision_rate:.2f} vs {max_rev:.2f})"
        )

    if mdc_value is None:
        insufficient_reasons.append("no MDC found within simulation range")
    elif n_obs >= 2 and history_days > 0:
        obs_range = float(np.max(y_vals) - np.min(y_vals))
        mdc_total = mdc_value * (history_days / 365.25)
        if obs_range > 0.0 and mdc_total > mdc_range_share * obs_range:
            marginal_reasons.append(
                f"MDC over history ({mdc_total:.3g}) exceeds {mdc_range_share:.0%} of observed range ({obs_range:.3g})"
            )

    if insufficient_reasons:
        status = "insufficient"
        reasons = insufficient_reasons
    elif marginal_reasons:
        status = "marginal"
        reasons = marginal_reasons
    else:
        status = "adequate"
        reasons = ["all adequacy thresholds satisfied"]

    evaluation = {
        "indicator_id": indicator_id,
        "evaluated_at": datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z"),
        "snapshot_id": snapshot_id,
        "n_observations": n_obs,
        "n_realtime": n_realtime,
        "n_backfilled": n_backfilled,
        "history_start": history_start,
        "history_days": history_days,
        "expected_interval_days": expected_interval,
        "median_interval_days": median_interval,
        "missing_rate": missing_rate,
        "revision_rate": revision_rate,
        "seasonality_period": seasonality_period,
        "seasonality_strength": seasonality_strength,
        "seasonality_status": seasonality_status,
        "noise_level": noise_level,
        "mdc_value": mdc_value,
        "mdc_unit": ind.get("unit"),
        "mdc_per": "per year",
        "mdc_method": str(thresholds["method"]),
        "mdc_alpha": float(thresholds["alpha"]),
        "mdc_power": float(thresholds["target_power"]),
        "mdc_runs": int(thresholds["simulation_runs"]),
        "mdc_seed": int(thresholds["seed"]),
        "adequacy_status": status,
        "reasons": reasons,
        "thresholds": thresholds,
    }
    if persist:
        return indicator_repository.record_adequacy_evaluation(evaluation)
    return evaluation


def evaluate_all_indicators(
    indicator_repository: IndicatorRepository,
    *,
    config_path: str | Path = Path("config/adequacy.yaml"),
    snapshot_id: Optional[str] = None,
    persist: bool = True,
) -> list[dict[str, Any]]:
    """Evaluate adequacy for every indicator in the registry."""
    results: list[dict[str, Any]] = []
    for ind in indicator_repository.list_indicators():
        results.append(
            evaluate_indicator_adequacy(
                indicator_repository,
                str(ind["id"]),
                config_path=config_path,
                snapshot_id=snapshot_id,
                persist=persist,
            )
        )
    return results
