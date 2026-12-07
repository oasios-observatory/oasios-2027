"""Agent-based race simulation model extended to N actors with capability distribution, alignment, and interaction regime."""

from __future__ import annotations

import math
import random
from collections import Counter
from typing import Any, Optional, Sequence

from simulation.config_loader import (
    audit_parameter_provenance,
    compute_config_hash,
    load_simulation_config,
)
from simulation.system_dynamics import SimulationValidationError

AGENT_RACE_VERSION = "abm_v2.0"

AGENT_RACE_UNITS = {
    "times_years": "years",
    "frontier_compute_log10_flops": "log10_FLOPs",
    "frontier_capability_index": "index_0_to_100",
    "mean_capability_index": "index_0_to_100",
    "safety_ratio": "share_0_to_1",
}

VALID_CAP_DISTS = frozenset(
    {"one_dominant", "roughly_equal", "power_law", "not_applicable"}
)
VALID_ALIGNMENTS = frozenset({"aligned", "partial", "misaligned", "not_applicable"})
VALID_INTERACTIONS = frozenset(
    {"cooperative", "competitive", "mixed", "isolated", "not_applicable"}
)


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


def _initial_actor_computes(
    n_actors: int,
    init_comp: float,
    capability_distribution: str,
    rng: random.Random,
) -> list[float]:
    if n_actors == 1:
        return [init_comp]
    if capability_distribution == "one_dominant":
        out = [init_comp + 0.9 + rng.uniform(0.0, 0.1)]
        out.extend(
            init_comp - 0.8 + rng.uniform(-0.2, 0.2) for _ in range(n_actors - 1)
        )
        return out
    if capability_distribution == "power_law":
        return [
            init_comp + 0.6 - 0.45 * math.log1p(i) + rng.uniform(-0.1, 0.1)
            for i in range(n_actors)
        ]
    # roughly_equal or not_applicable
    return [init_comp + rng.uniform(-0.18, 0.18) for _ in range(n_actors)]


def _classify_outcome_regime(
    final_caps: Sequence[float],
    *,
    inter_actor_alignment: str,
    interaction_regime: str,
) -> str:
    if len(final_caps) <= 1:
        return "one_dominant"
    ranked = sorted(final_caps, reverse=True)
    gap = ranked[0] - ranked[1]
    if gap >= 8.0:
        return "one_dominant"
    if inter_actor_alignment in ("aligned", "partial") and interaction_regime in (
        "cooperative",
        "mixed",
        "isolated",
    ):
        return "stable_multiple"
    return "no_stable_outcome"


def run_agent_race(
    params: dict[str, Any],
    *,
    seed: int = 42,
    model_version: str = AGENT_RACE_VERSION,
    param_specs: Optional[dict[str, dict[str, Any]]] = None,
    allow_single_actor: bool = False,
) -> dict[str, Any]:
    """Run deterministic N-actor agent-based race trajectory (model output under assumptions)."""
    horizon = float(params.get("horizon_years", 10.0))
    dt = float(params.get("dt_years", 0.25))
    n_actors = int(params.get("n_actors", 4))
    min_actors = 1 if allow_single_actor else 2
    if horizon <= 0.0 or dt <= 0.0 or n_actors < min_actors:
        raise SimulationValidationError(
            f"horizon_years > 0, dt_years > 0, and n_actors >= {min_actors} required."
        )

    cap_dist = str(params.get("capability_distribution") or "roughly_equal")
    alignment = str(params.get("inter_actor_alignment") or "partial")
    interaction = str(params.get("interaction_regime") or "competitive")
    if cap_dist not in VALID_CAP_DISTS:
        raise SimulationValidationError(
            f"Invalid capability_distribution: {cap_dist!r}"
        )
    if alignment not in VALID_ALIGNMENTS:
        raise SimulationValidationError(f"Invalid inter_actor_alignment: {alignment!r}")
    if interaction not in VALID_INTERACTIONS:
        raise SimulationValidationError(f"Invalid interaction_regime: {interaction!r}")

    if param_specs is None:
        try:
            cfg = load_simulation_config()
            param_specs = dict((cfg.get("agent_race") or {}).get("parameters") or {})
        except Exception:
            param_specs = {}

    unsourced = audit_parameter_provenance(param_specs)
    provenance_warnings = [
        f"Parameter {name!r} is missing source_note or author." for name in unsourced
    ]
    config_hash = compute_config_hash(
        {
            "model_version": model_version,
            "params": params,
            "param_specs": param_specs,
        }
    )

    init_comp = float(params.get("initial_compute_log10_flops", 25.5))
    comp_intensity = max(0.0, min(1.0, float(params.get("competition_intensity", 0.6))))
    safety_share = max(
        0.0, min(0.8, float(params.get("safety_investment_share", 0.15)))
    )
    a_rate = float(params.get("algo_efficiency_gain_per_year", 0.30))

    # Modulate effective competition and safety by alignment and interaction regime
    regime_comp_mult = {
        "cooperative": 0.65,
        "mixed": 0.90,
        "isolated": 0.80,
        "competitive": 1.15,
        "not_applicable": 1.0,
    }[interaction]
    align_safety_mult = {
        "aligned": 1.20,
        "partial": 1.00,
        "misaligned": 0.70,
        "not_applicable": 1.00,
    }[alignment]

    rng = random.Random(int(seed))
    actor_computes = _initial_actor_computes(n_actors, init_comp, cap_dist, rng)
    actor_algos = [0.0 for _ in range(n_actors)]

    steps = max(1, int(round(horizon / dt)))
    times: list[float] = []
    frontier_comp: list[float] = []
    frontier_cap: list[float] = []
    mean_cap: list[float] = []
    safety_series: list[float] = []
    final_caps: list[float] = []

    for step in range(steps + 1):
        t = round(step * dt, 4)
        caps = [
            100.0 / (1.0 + math.exp(-0.85 * ((c + a) - 27.5)))
            for c, a in zip(actor_computes, actor_algos)
        ]
        final_caps = [round(c, 4) for c in caps]
        times.append(t)
        frontier_comp.append(round(max(actor_computes), 4))
        frontier_cap.append(round(max(caps), 4))
        mean_cap.append(round(sum(caps) / len(caps), 4))
        eff_safety = max(
            0.0,
            min(
                1.0,
                safety_share
                * align_safety_mult
                * (1.0 - 0.35 * comp_intensity * regime_comp_mult),
            ),
        )
        safety_series.append(round(eff_safety, 4))

        push_factor = (0.35 + 0.55 * comp_intensity * regime_comp_mult) * (
            1.0 - safety_share
        )
        for i in range(n_actors):
            jitter = 1.0 + rng.uniform(-0.1, 0.1)
            actor_computes[i] = min(
                31.0, actor_computes[i] + 0.45 * push_factor * jitter * dt
            )
            actor_algos[i] += a_rate * push_factor * jitter * dt

    outcome_regime = _classify_outcome_regime(
        final_caps,
        inter_actor_alignment=alignment,
        interaction_regime=interaction,
    )

    trajectory = {
        "model_name": "agent_race",
        "model_version": model_version,
        "epistemic_label": "model output under assumptions",
        "config_hash": config_hash,
        "provenance_warnings": provenance_warnings,
        "seed": int(seed),
        "n_actors": n_actors,
        "capability_distribution": cap_dist,
        "inter_actor_alignment": alignment,
        "interaction_regime": interaction,
        "outcome_regime": outcome_regime,
        "final_actor_capabilities": final_caps,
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


def run_multi_asi_simulation_batch(
    configurations: Sequence[dict[str, Any]],
    *,
    seeds: Sequence[int] = (42, 43, 44, 45, 46),
    param_specs: Optional[dict[str, dict[str, Any]]] = None,
) -> dict[str, Any]:
    """
    Run N-actor simulations across configurations and report outcome-regime counts and shares
    explicitly as 'model output under assumptions'.
    """
    results: list[dict[str, Any]] = []
    for cfg in configurations:
        label = str(cfg.get("label") or cfg.get("id") or "config")
        params = dict(cfg.get("params") or {})
        counts: Counter[str] = Counter()
        runs: list[dict[str, Any]] = []
        for s in seeds:
            out = run_agent_race(
                params, seed=int(s), param_specs=param_specs, allow_single_actor=True
            )
            counts[out["outcome_regime"]] += 1
            runs.append(out)
        n = max(1, len(seeds))
        results.append(
            {
                "configuration": label,
                "n_runs": len(seeds),
                "config_hash": runs[0]["config_hash"] if runs else None,
                "provenance_warnings": runs[0]["provenance_warnings"] if runs else [],
                "outcome_counts": {
                    "one_dominant": counts["one_dominant"],
                    "stable_multiple": counts["stable_multiple"],
                    "no_stable_outcome": counts["no_stable_outcome"],
                },
                "outcome_shares": {
                    "one_dominant": round(counts["one_dominant"] / n, 4),
                    "stable_multiple": round(counts["stable_multiple"] / n, 4),
                    "no_stable_outcome": round(counts["no_stable_outcome"] / n, 4),
                },
            }
        )
    return {
        "epistemic_label": "model output under assumptions",
        "configurations": results,
    }


def actor_count_sensitivity(
    base_params: dict[str, Any],
    *,
    actor_counts: Sequence[int] = (1, 2, 3, 5, 8),
    seeds: Sequence[int] = (42, 43, 44),
    param_specs: Optional[dict[str, dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Evaluate sensitivity of agent-race outcomes to n_actors under fixed assumptions."""
    sweep: list[dict[str, Any]] = []
    for n_act in actor_counts:
        p = dict(base_params)
        p["n_actors"] = int(n_act)
        counts: Counter[str] = Counter()
        frontiers: list[float] = []
        for s in seeds:
            res = run_agent_race(
                p, seed=int(s), param_specs=param_specs, allow_single_actor=True
            )
            counts[res["outcome_regime"]] += 1
            frontiers.append(float(res["final_capability_index"]))
        sweep.append(
            {
                "n_actors": int(n_act),
                "n_runs": len(seeds),
                "mean_final_frontier_capability": round(
                    sum(frontiers) / max(1, len(frontiers)), 4
                ),
                "outcome_counts": {
                    "one_dominant": counts["one_dominant"],
                    "stable_multiple": counts["stable_multiple"],
                    "no_stable_outcome": counts["no_stable_outcome"],
                },
            }
        )
    return {
        "epistemic_label": "model output under assumptions",
        "sweep": sweep,
    }
