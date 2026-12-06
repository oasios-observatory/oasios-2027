"""System-dynamics simulation model (compute, algorithmic efficiency, investment, capability)."""

from __future__ import annotations

import math
import random
from typing import Any

SYSTEM_DYNAMICS_VERSION = "sd_v1.0"

SYSTEM_DYNAMICS_UNITS = {
    "times_years": "years",
    "compute_log10_flops": "log10_FLOPs",
    "algorithmic_efficiency_log10": "log10_multiplier",
    "investment_usd_billions": "USD_billions/year",
    "capability_index": "index_0_to_100",
    "electricity_demand_twh": "TWh/year",
}


class SimulationValidationError(ValueError):
    """Raised when simulation inputs or outputs violate range or unit constraints."""


def validate_trajectory_outputs(trajectory: dict[str, Any]) -> None:
    """Verify output units and physical/domain bounds on system-dynamics trajectories."""
    if trajectory.get("units") != SYSTEM_DYNAMICS_UNITS:
        raise SimulationValidationError("Unexpected or missing trajectory units.")
    for cap in trajectory.get("capability_index") or []:
        if not math.isfinite(cap) or cap < 0.0 or cap > 100.0:
            raise SimulationValidationError(f"capability_index out of [0, 100]: {cap}")
    for comp in trajectory.get("compute_log10_flops") or []:
        if not math.isfinite(comp) or comp < 10.0 or comp > 40.0:
            raise SimulationValidationError(
                f"compute_log10_flops out of [10, 40]: {comp}"
            )
    for inv in trajectory.get("investment_usd_billions") or []:
        if not math.isfinite(inv) or inv < 0.0:
            raise SimulationValidationError(
                f"investment_usd_billions must be >= 0: {inv}"
            )
    for elec in trajectory.get("electricity_demand_twh") or []:
        if not math.isfinite(elec) or elec < 0.0:
            raise SimulationValidationError(
                f"electricity_demand_twh must be >= 0: {elec}"
            )


def run_system_dynamics(
    params: dict[str, Any],
    *,
    seed: int = 42,
    model_version: str = SYSTEM_DYNAMICS_VERSION,
) -> dict[str, Any]:
    """
    Run deterministic system-dynamics trajectory over horizon_years.
    Trajectories are exploratory scenario quantifications, not statements about guaranteed future outcomes.
    """
    horizon = float(params.get("horizon_years", 10.0))
    dt = float(params.get("dt_years", 0.25))
    if horizon <= 0.0 or dt <= 0.0:
        raise SimulationValidationError("horizon_years and dt_years must be > 0.")

    rng = random.Random(int(seed))
    # Deterministic micro-perturbation bounded at 0 for exact reproducibility
    _ = rng.random()

    compute = float(params.get("initial_compute_log10_flops", 25.5))
    c_rate = float(params.get("compute_growth_rate_per_year", 0.45))
    c_sat = float(params.get("compute_saturation_log10_flops", 29.5))
    algo = float(params.get("initial_algo_efficiency_log10", 0.0))
    a_rate = float(params.get("algo_efficiency_gain_per_year", 0.30))
    inv = float(params.get("initial_investment_usd_billions", 50.0))
    i_rate = float(params.get("investment_growth_rate", 0.25))
    kwh_scale = float(params.get("kwh_per_1e25_flops", 5.0))

    steps = max(1, int(round(horizon / dt)))
    times: list[float] = []
    comp_series: list[float] = []
    algo_series: list[float] = []
    inv_series: list[float] = []
    cap_series: list[float] = []
    elec_series: list[float] = []

    for step in range(steps + 1):
        t = round(step * dt, 4)
        eff_compute = compute + algo
        # Smooth logistic capability index in [0, 100] centered around 27.5 log10 FLOPs
        cap = 100.0 / (1.0 + math.exp(-0.85 * (eff_compute - 27.5)))
        # Stylized electricity demand scaling with compute above 25.0 log10 FLOPs (capped cleanly)
        elec = max(
            0.0, kwh_scale * (10.0 ** min(3.0, max(-2.0, (compute - 25.0) * 0.5)))
        )

        times.append(t)
        comp_series.append(round(compute, 4))
        algo_series.append(round(algo, 4))
        inv_series.append(round(inv, 4))
        cap_series.append(round(cap, 4))
        elec_series.append(round(elec, 4))

        # Logistic-damped compute growth modulated by investment ratio
        inv_mult = min(2.0, max(0.25, (inv / 50.0) ** 0.25))
        d_compute = c_rate * inv_mult * max(0.0, 1.0 - (compute / c_sat) ** 4) * dt
        compute = min(c_sat, compute + d_compute)
        algo += a_rate * dt
        inv = min(2000.0, max(0.1, inv * math.exp(i_rate * dt)))

    trajectory = {
        "model_name": "system_dynamics",
        "model_version": model_version,
        "seed": int(seed),
        "units": dict(SYSTEM_DYNAMICS_UNITS),
        "times_years": times,
        "compute_log10_flops": comp_series,
        "algorithmic_efficiency_log10": algo_series,
        "investment_usd_billions": inv_series,
        "capability_index": cap_series,
        "electricity_demand_twh": elec_series,
        "final_capability_index": cap_series[-1],
    }
    validate_trajectory_outputs(trajectory)
    return trajectory
