"""One-at-a-time and Morris sensitivity analysis for OASIOS simulation models."""

from __future__ import annotations

import math
import random
from typing import Any, Callable


def one_at_a_time_sensitivity(
    model_fn: Callable[..., dict[str, Any]],
    base_params: dict[str, Any],
    param_specs: dict[str, dict[str, Any]],
    *,
    seed: int = 42,
    target_metric: str = "final_capability_index",
) -> dict[str, Any]:
    """Perturb each parameter across its [min, max] range and rank by output swing."""
    base_out = float(model_fn(base_params, seed=seed)[target_metric])
    results: list[dict[str, Any]] = []
    n_runs = 1

    for name, spec in sorted(param_specs.items()):
        if not isinstance(spec, dict) or "min" not in spec or "max" not in spec:
            continue
        if name in ("dt_years", "horizon_years"):
            continue
        p_lo = dict(base_params)
        p_lo[name] = (
            type(base_params[name])(spec["min"])
            if isinstance(base_params.get(name), int)
            else float(spec["min"])
        )
        p_hi = dict(base_params)
        p_hi[name] = (
            type(base_params[name])(spec["max"])
            if isinstance(base_params.get(name), int)
            else float(spec["max"])
        )

        out_lo = float(model_fn(p_lo, seed=seed)[target_metric])
        out_hi = float(model_fn(p_hi, seed=seed)[target_metric])
        n_runs += 2
        swing = abs(out_hi - out_lo)
        results.append(
            {
                "parameter": name,
                "min_val": spec["min"],
                "max_val": spec["max"],
                "output_at_min": round(out_lo, 4),
                "output_at_max": round(out_hi, 4),
                "swing": round(swing, 4),
            }
        )

    results.sort(key=lambda r: (-r["swing"], r["parameter"]))
    return {
        "method": "one_at_a_time",
        "target_metric": target_metric,
        "baseline_output": round(base_out, 4),
        "n_parameters": len(results),
        "n_runs": n_runs,
        "rankings": results,
    }


def morris_sensitivity(
    model_fn: Callable[..., dict[str, Any]],
    base_params: dict[str, Any],
    param_specs: dict[str, dict[str, Any]],
    *,
    n_trajectories: int = 10,
    seed: int = 42,
    target_metric: str = "final_capability_index",
) -> dict[str, Any]:
    """Deterministic Morris elementary-effects sensitivity analysis."""
    varying = [
        (name, spec)
        for name, spec in sorted(param_specs.items())
        if isinstance(spec, dict)
        and "min" in spec
        and "max" in spec
        and name not in ("dt_years", "horizon_years")
    ]
    rng = random.Random(int(seed))
    effects: dict[str, list[float]] = {name: [] for name, _ in varying}
    n_runs = 0

    for _ in range(int(n_trajectories)):
        cur = dict(base_params)
        for name, spec in varying:
            lo, hi = float(spec["min"]), float(spec["max"])
            val = rng.uniform(lo, hi)
            cur[name] = (
                int(round(val)) if isinstance(base_params.get(name), int) else val
            )

        y_cur = float(model_fn(cur, seed=seed)[target_metric])
        n_runs += 1

        order = list(varying)
        rng.shuffle(order)
        for name, spec in order:
            lo, hi = float(spec["min"]), float(spec["max"])
            span = hi - lo
            if span <= 0:
                continue
            delta = 0.25 * span
            old_val = float(cur[name])
            new_val = old_val + delta if old_val + delta <= hi else old_val - delta
            step_frac = (new_val - old_val) / span
            if abs(step_frac) < 1e-9:
                continue
            nxt = dict(cur)
            nxt[name] = (
                int(round(new_val))
                if isinstance(base_params.get(name), int)
                else new_val
            )
            y_nxt = float(model_fn(nxt, seed=seed)[target_metric])
            n_runs += 1
            ee = (y_nxt - y_cur) / step_frac
            effects[name].append(ee)
            cur = nxt
            y_cur = y_nxt

    rankings: list[dict[str, Any]] = []
    for name, vals in effects.items():
        if not vals:
            continue
        n_eff = len(vals)
        mu = sum(vals) / n_eff
        mu_star = sum(abs(v) for v in vals) / n_eff
        var = sum((v - mu) ** 2 for v in vals) / max(1, n_eff - 1)
        rankings.append(
            {
                "parameter": name,
                "n": n_eff,
                "mu_star": round(mu_star, 4),
                "sigma": round(math.sqrt(var), 4),
            }
        )
    rankings.sort(key=lambda r: (-r["mu_star"], r["parameter"]))
    return {
        "method": "morris",
        "target_metric": target_metric,
        "n_trajectories": int(n_trajectories),
        "n_runs": n_runs,
        "rankings": rankings,
    }
