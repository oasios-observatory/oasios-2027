"""Lagged Spearman association tests with permutation null and adequacy gating."""

from __future__ import annotations

from typing import Any, Optional, Sequence

import numpy as np

from analysis.adequacy import evaluate_indicator_adequacy
from database.repositories.hypothesis_repository import (
    HypothesisRepository,
    HypothesisValidationError,
)
from database.repositories.indicator_repository import IndicatorRepository


def _rankdata(arr: np.ndarray) -> np.ndarray:
    """Compute average ranks (1-based) in pure NumPy."""
    n = len(arr)
    order = np.argsort(arr, kind="mergesort")
    ranks = np.empty(n, dtype=float)
    sorted_vals = arr[order]
    i = 0
    while i < n:
        j = i + 1
        while j < n and sorted_vals[j] == sorted_vals[i]:
            j += 1
        avg_rank = 0.5 * (i + j - 1) + 1.0
        ranks[order[i:j]] = avg_rank
        i = j
    return ranks


def spearman_corr(x: np.ndarray, y: np.ndarray) -> float:
    """Compute Spearman rank correlation between 1D arrays x and y."""
    if len(x) < 3 or len(x) != len(y):
        return 0.0
    rx = _rankdata(x)
    ry = _rankdata(y)
    dx = rx - np.mean(rx)
    dy = ry - np.mean(ry)
    denom = float(np.sqrt(np.sum(dx * dx) * np.sum(dy * dy)))
    if denom <= 1e-12:
        return 0.0
    return float(np.sum(dx * dy) / denom)


def benjamini_hochberg(p_values: Sequence[float]) -> list[float]:
    """Apply Benjamini-Hochberg FDR multiple-comparison correction."""
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda pair: pair[1])
    adjusted = [1.0] * m
    prev = 1.0
    for rank_idx in range(m - 1, -1, -1):
        orig_idx, p = indexed[rank_idx]
        rank = rank_idx + 1
        val = min(prev, float(p) * m / rank)
        val = max(0.0, min(1.0, val))
        adjusted[orig_idx] = val
        prev = val
    return [round(v, 6) for v in adjusted]


def _aligned_indicator_series(
    indicator_repository: IndicatorRepository,
    cause_id: str,
    effect_id: str,
) -> tuple[np.ndarray, np.ndarray]:
    def _latest_by_period(ind_id: str) -> dict[tuple[str, str], float]:
        rows = sorted(
            indicator_repository.get_observations(ind_id),
            key=lambda r: (str(r.get("fetched_at") or ""), str(r.get("id") or "")),
        )
        out: dict[tuple[str, str], float] = {}
        for r in rows:
            out[(str(r["period_start"]), str(r["period_end"]))] = float(r["value"])
        return out

    c_map = _latest_by_period(cause_id)
    e_map = _latest_by_period(effect_id)
    common_keys = sorted(set(c_map.keys()) & set(e_map.keys()))
    if not common_keys:
        return np.array([], dtype=float), np.array([], dtype=float)
    x = np.array([c_map[k] for k in common_keys], dtype=float)
    y = np.array([e_map[k] for k in common_keys], dtype=float)
    return x, y


def run_hypothesis_association_test(
    hypothesis_repository: HypothesisRepository,
    indicator_repository: IndicatorRepository,
    key_or_id: str,
    *,
    lags: Sequence[int] = (0, 1, 2, 3),
    n_permutations: int = 500,
    n_bootstrap: int = 300,
    alpha: float = 0.05,
    seed: int = 42,
    snapshot_id: Optional[str] = None,
    persist: bool = True,
) -> list[dict[str, Any]]:
    """Run lagged Spearman permutation tests for an indicator->indicator hypothesis."""
    hyp = hypothesis_repository.get_latest_version(key_or_id)
    if hyp is None:
        raise HypothesisValidationError(f"Unknown hypothesis: {key_or_id!r}")
    if hyp["cause_type"] != "indicator" or hyp["effect_type"] != "indicator":
        raise HypothesisValidationError(
            "Association tests are only supported when both cause_type and effect_type are 'indicator'."
        )

    cause_id = str(hyp["cause_ref"])
    effect_id = str(hyp["effect_ref"])

    ad_c = indicator_repository.get_latest_adequacy(cause_id)
    if ad_c is None and indicator_repository.get_indicator(cause_id) is not None:
        ad_c = evaluate_indicator_adequacy(indicator_repository, cause_id, persist=True)
    ad_e = indicator_repository.get_latest_adequacy(effect_id)
    if ad_e is None and indicator_repository.get_indicator(effect_id) is not None:
        ad_e = evaluate_indicator_adequacy(
            indicator_repository, effect_id, persist=True
        )

    cause_status = str(ad_c["adequacy_status"]) if ad_c else "insufficient"
    effect_status = str(ad_e["adequacy_status"]) if ad_e else "insufficient"

    if cause_status not in ("adequate", "marginal") or effect_status not in (
        "adequate",
        "marginal",
    ):
        note = (
            f"association, not causation; refused: inadequate indicator "
            f"(cause={cause_status}, effect={effect_status})"
        )
        rec = {
            "hypothesis_id": str(hyp["id"]),
            "method": "lagged_spearman_permutation",
            "lag": 0,
            "n": 0,
            "statistic": None,
            "interval_low": None,
            "interval_high": None,
            "p_value_raw": None,
            "p_value_adjusted": None,
            "null_model": "permutation",
            "adequacy_cause_status": cause_status,
            "adequacy_effect_status": effect_status,
            "result_label": "insufficient_data",
            "notes": note,
            "snapshot_id": snapshot_id,
        }
        if persist:
            return [hypothesis_repository.record_test_result(**rec)]
        return [rec]

    x_all, y_all = _aligned_indicator_series(indicator_repository, cause_id, effect_id)
    rng = np.random.default_rng(seed)

    raw_results: list[dict[str, Any]] = []
    for lag in lags:
        if lag < 0:
            continue
        if len(x_all) - lag < 6:
            raw_results.append(
                {
                    "hypothesis_id": str(hyp["id"]),
                    "method": "lagged_spearman_permutation",
                    "lag": int(lag),
                    "n": max(0, len(x_all) - lag),
                    "statistic": None,
                    "interval_low": None,
                    "interval_high": None,
                    "p_value_raw": 1.0,
                    "null_model": "permutation",
                    "adequacy_cause_status": cause_status,
                    "adequacy_effect_status": effect_status,
                    "result_label": "insufficient_data",
                    "notes": f"association, not causation; insufficient aligned pairs at lag={lag}",
                    "snapshot_id": snapshot_id,
                }
            )
            continue

        x = x_all[: len(x_all) - lag] if lag > 0 else x_all
        y = y_all[lag:] if lag > 0 else y_all
        n = len(x)
        obs_rho = spearman_corr(x, y)

        # Permutation null
        exceed = 0
        for _ in range(n_permutations):
            y_perm = rng.permutation(y)
            if abs(spearman_corr(x, y_perm)) >= abs(obs_rho) - 1e-12:
                exceed += 1
        p_raw = (exceed + 1.0) / (n_permutations + 1.0)

        # Bootstrap 95% CI
        boot_rhos: list[float] = []
        for _ in range(n_bootstrap):
            idx = rng.integers(0, n, size=n)
            boot_rhos.append(spearman_corr(x[idx], y[idx]))
        ci_lo = round(float(np.percentile(boot_rhos, 2.5)), 4)
        ci_hi = round(float(np.percentile(boot_rhos, 97.5)), 4)

        raw_results.append(
            {
                "hypothesis_id": str(hyp["id"]),
                "method": "lagged_spearman_permutation",
                "lag": int(lag),
                "n": int(n),
                "statistic": round(float(obs_rho), 4),
                "interval_low": ci_lo,
                "interval_high": ci_hi,
                "p_value_raw": round(float(p_raw), 6),
                "null_model": f"permutation (n={n_permutations}, seed={seed})",
                "adequacy_cause_status": cause_status,
                "adequacy_effect_status": effect_status,
                "result_label": "pending",
                "notes": "association, not causation; conditional on the model structure, which is assumed",
                "snapshot_id": snapshot_id,
            }
        )

    p_raw_list = [float(r["p_value_raw"]) for r in raw_results]
    p_adj_list = benjamini_hochberg(p_raw_list)
    direction = str(hyp["direction"])

    persisted: list[dict[str, Any]] = []
    for r, p_adj in zip(raw_results, p_adj_list):
        r["p_value_adjusted"] = p_adj
        if r["result_label"] != "insufficient_data":
            rho = float(r["statistic"] or 0.0)
            dir_ok = (
                (direction == "increases" and rho > 0.0)
                or (direction == "decreases" and rho < 0.0)
                or direction in ("shifts", "unclear")
            )
            r["result_label"] = (
                "consistent" if (p_adj <= alpha and dir_ok) else "not_consistent"
            )
        if persist:
            persisted.append(hypothesis_repository.record_test_result(**r))
        else:
            persisted.append(r)
    return persisted
