"""Scenario-to-model input mapping and adequacy-gated indicator comparison."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Optional

from database.repositories.indicator_repository import IndicatorRepository

ADEQUATE_FOR_COMPARISON = frozenset({"adequate", "marginal"})

MODEL_OUTPUT_TO_INDICATOR = {
    "compute_log10_flops": "training_compute_notable_models",
    "frontier_compute_log10_flops": "training_compute_notable_models",
    "electricity_demand_twh": "data_centre_electricity_demand",
}

_COMPUTE_SCALING_RATES = {
    "plateauing": 0.15,
    "linear": 0.35,
    "exponential": 0.55,
    "paradigm_shift": 0.75,
}


def map_scenario_params_to_model_inputs(
    scenario_params: dict[str, Any],
    base_params: dict[str, Any],
    *,
    model_name: str = "system_dynamics",
) -> dict[str, Any]:
    """Map OASIOS scenario parameters onto simulation model inputs."""
    mapped = dict(base_params)
    cap_prog = scenario_params.get("ai_capability_progression") or {}
    tech_dev = scenario_params.get("technological_development") or {}
    geo_comp = scenario_params.get("geopolitical_competition") or {}
    tech_conc = scenario_params.get("technological_concentration") or {}
    align = scenario_params.get("alignment_and_control") or {}

    if "horizon_years" in cap_prog and "horizon_years" in mapped:
        mapped["horizon_years"] = float(
            max(1.0, min(30.0, float(cap_prog["horizon_years"])))
        )

    if (
        "algorithmic_efficiency_gain" in tech_dev
        and "algo_efficiency_gain_per_year" in mapped
    ):
        mapped["algo_efficiency_gain_per_year"] = round(
            0.10 + 0.60 * float(tech_dev["algorithmic_efficiency_gain"]), 4
        )

    if model_name == "system_dynamics":
        c_scale = str(tech_dev.get("compute_scaling") or "").lower()
        if c_scale in _COMPUTE_SCALING_RATES:
            mapped["compute_growth_rate_per_year"] = _COMPUTE_SCALING_RATES[c_scale]
    elif model_name == "agent_race":
        if "number_of_major_actors" in tech_conc:
            mapped["n_actors"] = int(
                max(2, min(12, int(tech_conc["number_of_major_actors"])))
            )
        if "arms_race_intensity" in geo_comp:
            mapped["competition_intensity"] = float(geo_comp["arms_race_intensity"])
        if "safety_investment_ratio" in align:
            mapped["safety_investment_share"] = float(
                min(0.8, max(0.0, float(align["safety_investment_ratio"])))
            )

    return mapped


def compare_trajectory_to_indicators(
    trajectory: dict[str, Any],
    indicator_repo: IndicatorRepository,
    *,
    calibrated: bool = False,
    plot_dir: Optional[Path | str] = None,
) -> dict[str, Any]:
    """
    Compare simulated model outputs against registered indicators whose adequacy_status
    is 'adequate' or 'marginal'. Computes fit statistics and optional plots.
    """
    calibration_label = "calibrated" if calibrated else "uncalibrated"
    comparisons: list[dict[str, Any]] = []
    skipped_inadequate: list[dict[str, Any]] = []

    for output_key, indicator_id in MODEL_OUTPUT_TO_INDICATOR.items():
        sim_series = trajectory.get(output_key)
        if not sim_series:
            continue
        ind = indicator_repo.get_indicator(indicator_id)
        if ind is None:
            continue

        ad = indicator_repo.get_latest_adequacy(indicator_id)
        ad_status = str(ad.get("adequacy_status")) if ad else "insufficient"
        if ad_status not in ADEQUATE_FOR_COMPARISON:
            skipped_inadequate.append(
                {
                    "indicator_id": indicator_id,
                    "output_key": output_key,
                    "adequacy_status": ad_status,
                    "reason": "only 'adequate' or 'marginal' indicators may be compared",
                }
            )
            continue

        obs = indicator_repo.get_observations(indicator_id)
        if not obs:
            skipped_inadequate.append(
                {
                    "indicator_id": indicator_id,
                    "output_key": output_key,
                    "adequacy_status": ad_status,
                    "reason": "no observations available",
                }
            )
            continue

        # Align observed points against simulated series up to min length
        obs_vals = [float(r["value"]) for r in obs]
        n = min(len(obs_vals), len(sim_series))
        errors = [float(sim_series[i]) - obs_vals[i] for i in range(n)]
        rmse = math.sqrt(sum(e * e for e in errors) / n)
        mae = sum(abs(e) for e in errors) / n
        bias = sum(errors) / n

        plot_path_str: Optional[str] = None
        if plot_dir is not None:
            import matplotlib

            matplotlib.use("Agg")
            import matplotlib.pyplot as plt

            fig, ax = plt.subplots(figsize=(5.5, 3.8))
            xs = list(range(n))
            ax.plot(xs, obs_vals[:n], "o-", label=f"Observed ({indicator_id})")
            ax.plot(
                xs,
                [float(sim_series[i]) for i in range(n)],
                "s--",
                label=f"Simulated ({calibration_label})",
            )
            ax.set_xlabel("Step Index")
            ax.set_ylabel(str(ind.get("unit") or output_key))
            ax.set_title(
                f"{indicator_id} ({calibration_label}, n={n}, RMSE={rmse:.3f})"
            )
            ax.legend(fontsize=8)
            ax.grid(alpha=0.25)
            fig.tight_layout()
            out_file = Path(plot_dir) / f"sim_vs_{indicator_id}.png"
            out_file.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(str(out_file), dpi=140)
            plt.close(fig)
            plot_path_str = str(out_file)

        comparisons.append(
            {
                "indicator_id": indicator_id,
                "output_key": output_key,
                "adequacy_status": ad_status,
                "calibration_label": calibration_label,
                "n": n,
                "rmse": round(rmse, 4),
                "mae": round(mae, 4),
                "bias": round(bias, 4),
                "plot_path": plot_path_str,
            }
        )

    return {
        "calibration_label": calibration_label,
        "calibrated": bool(calibrated),
        "comparisons": comparisons,
        "skipped_inadequate": skipped_inadequate,
    }
