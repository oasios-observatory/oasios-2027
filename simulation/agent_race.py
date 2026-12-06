"""Agent-based race simulation model with a handful of competing actors."""

from __future__ import annotations

import math
import random
from typing import Any

from simulation.system_dynamics import SimulationValidationError

AGENT_RACE_VERSION = "abm_v1.0"

AGENT_RACE_UNITS = {
    "times_years": "years",
    "frontier_compute_log10_flops": "log10_FLOPs",
    "frontier_capability_index": "index_0_to_100",
    "mean_capability_index": "index_0_to_100",
    "safety_ratio": "share_0_to_1",
}


def validate_agent_outputs(trajectory: dict[str, Any]) -> None:
    if trajectory.get("units") != AGENT_RACE_UNITS:
        raise SimulationValidationError("Unexpected or missing agent-race units.")
    for key in ("frontier_capability_index", "mean_capability_index"):
        for val in trajectory.get(key) or []:
            if not math.isfinite(val) or val < 0.0 or val > 100.0:
                raise SimulationValidationError(f"{key} out of [0, 100]: {val}")
    for val in trajectory.get("safety_ratio") or []:
        if not math.isfinite(val) or val < 0.0 or val > 1.0:
            raise SimulationValidationError(f"safety_ratio out of [0, 1]: {val}")


def run_agent_race(
    params: dict[str, Any],
    *,
    seed: int = 42,
    model_version: str = AGENT_RACE_VERSION,
) -> dict[str, Any]:
    """Run deterministic agent-based race trajectory across n_actors."""
    horizon = float(params.get("horizon_years", 10.0))
    dt = float(params.get("dt_years", 0.25))
    n_actors = int(params.get("n_actors", 4))
    if horizon <= 0.0 or dt <= 0.0 or n_actors < 2:
        raise SimulationValidationError(
            "horizon_years > 0, dt_years > 0, and n_actors >= 2 required."
        )

    init_comp = float(params.get("initial_compute_log10_flops", 25.5))
    comp_intensity = max(0.0, min(1.0, float(params.get("competition_intensity", 0.6))))
    safety_share = max(
        0.0, min(0.8, float(params.get("safety_investment_share", 0.15)))
    )
    a_rate = float(params.get("algo_efficiency_gain_per_year", 0.30))

    rng = random.Random(int(seed))
    actor_computes = [init_comp + rng.uniform(-0.3, 0.3) for _ in range(n_actors)]
    actor_algos = [0.0 for _ in range(n_actors)]

    steps = max(1, int(round(horizon / dt)))
    times: list[float] = []
    frontier_comp: list[float] = []
    frontier_cap: list[float] = []
    mean_cap: list[float] = []
    safety_series: list[float] = []

    for step in range(steps + 1):
        t = round(step * dt, 4)
        caps = [
            100.0 / (1.0 + math.exp(-0.85 * ((c + a) - 27.5)))
            for c, a in zip(actor_computes, actor_algos)
        ]
        times.append(t)
        frontier_comp.append(round(max(actor_computes), 4))
        frontier_cap.append(round(max(caps), 4))
        mean_cap.append(round(sum(caps) / len(caps), 4))
        eff_safety = max(0.0, min(1.0, safety_share * (1.0 - 0.35 * comp_intensity)))
        safety_series.append(round(eff_safety, 4))

        push_factor = (0.35 + 0.55 * comp_intensity) * (1.0 - safety_share)
        for i in range(n_actors):
            jitter = 1.0 + rng.uniform(-0.1, 0.1)
            actor_computes[i] = min(
                31.0, actor_computes[i] + 0.45 * push_factor * jitter * dt
            )
            actor_algos[i] += a_rate * push_factor * jitter * dt

    trajectory = {
        "model_name": "agent_race",
        "model_version": model_version,
        "seed": int(seed),
        "n_actors": n_actors,
        "units": dict(AGENT_RACE_UNITS),
        "times_years": times,
        "frontier_compute_log10_flops": frontier_comp,
        "frontier_capability_index": frontier_cap,
        "mean_capability_index": mean_cap,
        "safety_ratio": safety_series,
        "final_capability_index": frontier_cap[-1],
    }
    validate_agent_outputs(trajectory)
    return trajectory
