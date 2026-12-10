"""Local Streamlit view for OASIOS Quantitative Simulation & Sensitivity Analysis."""

from __future__ import annotations

from typing import Any

from analysis.chart_builders import build_simulation_trajectory_shell
from database.repositories.indicator_repository import IndicatorRepository
from database.repositories.simulation_repository import SimulationRepository
from interface import ServiceContext
from interface.banners import render_active_banners
from interface.chart_renderer import render_chart_result
from interface.ui_guides import render_page_guide
from simulation import (
    audit_hypothesis_links,
    audit_parameter_provenance,
    compare_trajectory_to_indicators,
    compute_config_hash,
    extract_default_params,
    load_simulation_config,
    morris_sensitivity,
    one_at_a_time_sensitivity,
    run_agent_race,
    run_system_dynamics,
)


def load_simulation_overview(
    ctx: ServiceContext, *, model_name: str = "system_dynamics"
) -> dict[str, Any]:
    """Load simulation config provenance, hypothesis links, sensitivity, and saved runs."""
    cfg = load_simulation_config()
    cfg_hash = compute_config_hash(cfg)
    m_cfg = cfg[model_name]
    specs = m_cfg["parameters"]
    base_p = extract_default_params(specs)
    missing_notes = audit_parameter_provenance(specs)

    sim_repo = SimulationRepository(ctx.database)
    links = sim_repo.get_simulation_parameter_links()
    linked, unlinked = audit_hypothesis_links(specs, links)
    runs = sim_repo.list_simulation_runs(model_name=model_name, limit=20)

    fn = (
        run_system_dynamics
        if model_name == "system_dynamics"
        else (lambda p, seed=42: run_agent_race(p, seed=seed, allow_single_actor=True))
    )
    oat = one_at_a_time_sensitivity(fn, base_p, specs, seed=42)
    morris = morris_sensitivity(fn, base_p, specs, n_trajectories=6, seed=42)

    return {
        "model_name": model_name,
        "model_version": m_cfg["model_version"],
        "config_hash": cfg_hash,
        "missing_source_notes": missing_notes,
        "linked_parameters": linked,
        "unlinked_parameters": unlinked,
        "one_at_a_time": oat,
        "morris": morris,
        "runs": runs,
    }


def render(ctx: ServiceContext) -> None:
    """Render the Simulation page with brief descriptions for every command and table."""
    import streamlit as st

    st.header("Quantitative Simulation & Sensitivity")
    render_page_guide("simulation")
    render_active_banners(has_intervals=True)
    st.caption(
        "Exploratory numeric trajectories from explicit, versioned models (not statements about guaranteed future outcomes)."
    )

    model_name = st.selectbox(
        "Simulation Model",
        ["system_dynamics", "agent_race"],
        help="Choose between the quarterly system-dynamics model (sd_v1.0) or the multi-actor race model (abm_v1.0).",
        key="sim_model_sel",
    )
    ov = load_simulation_overview(ctx, model_name=model_name)
    sim_chart = build_simulation_trajectory_shell(
        {"runs": ov["runs"]},
        {"scope": f"model={model_name}"},
    )
    render_chart_result(st, sim_chart, key="sim_trajectory_shell")

    st.subheader("Commands")
    col1, col2 = st.columns(2)
    with col1:
        seed = st.number_input(
            "Random Seed", min_value=0, value=42, step=1, key="sim_seed"
        )
        st.caption(
            "**Dry-Run Trajectory:** Generates deterministic trajectory and compares against adequate/marginal indicators without saving."
        )
        if st.button("Run Simulation (Dry-Run)", key="sim_dry_btn"):
            cfg = load_simulation_config()
            specs = cfg[model_name]["parameters"]
            params = extract_default_params(specs)
            fn = (
                run_system_dynamics
                if model_name == "system_dynamics"
                else run_agent_race
            )
            traj = fn(params, seed=int(seed), model_version=ov["model_version"])
            comp = compare_trajectory_to_indicators(
                traj, IndicatorRepository(ctx.database), calibrated=False
            )
            st.json(
                {
                    "calibration_label": "uncalibrated",
                    "indicator_comparison": comp,
                    "trajectory": traj,
                }
            )
    with col2:
        st.caption(
            "**Persist Simulation Run:** Saves an uncalibrated simulation run with config_hash, model_version, and provenance audits."
        )
        from interface.safeguards import (
            assert_writable_db,
            is_demo_db,
            require_acting_person,
            require_confirmation,
        )

        sim_actor = st.text_input(
            "Acting person's name (required)", value="", key="sim_actor"
        )
        sim_confirm = st.checkbox("Confirm: persist simulation run", key="sim_confirm")
        if st.button(
            "Run & Save Simulation",
            key="sim_save_btn",
            disabled=is_demo_db(ctx.db_path),
        ):
            try:
                assert_writable_db(ctx.db_path)
                require_acting_person(sim_actor, "saving a simulation run")
                require_confirmation(sim_confirm, "saving a simulation run")
            except Exception as exc:
                st.error(str(exc))
                return
            cfg = load_simulation_config()
            specs = cfg[model_name]["parameters"]
            params = extract_default_params(specs)
            fn = (
                run_system_dynamics
                if model_name == "system_dynamics"
                else run_agent_race
            )
            traj = fn(params, seed=int(seed), model_version=ov["model_version"])
            comp = compare_trajectory_to_indicators(
                traj, IndicatorRepository(ctx.database), calibrated=False
            )
            saved = SimulationRepository(ctx.database).save_simulation_run(
                model_name=model_name,
                model_version=ov["model_version"],
                config_hash=ov["config_hash"],
                random_seed=int(seed),
                parameters=params,
                trajectory=traj,
                calibrated=False,
                indicator_comparison=comp,
                unlinked_parameters=ov["unlinked_parameters"],
                missing_source_notes=ov["missing_source_notes"],
            )
            st.success(f"Saved simulation run {saved['id'][:8]}")
            st.rerun()

    st.subheader("Parameter Provenance & Hypothesis Links")
    st.caption(
        "Audits config/simulation_models.yaml: every parameter must cite a source or 'assumption' with an author (missing_source_notes), and unlinked_parameters flags assumptions not yet tied to an active causal hypothesis."
    )
    st.write(
        {
            "config_hash": ov["config_hash"],
            "missing_source_notes": ov["missing_source_notes"],
            "unlinked_parameters": ov["unlinked_parameters"],
        }
    )

    st.subheader("One-at-a-Time (OAT) Sensitivity")
    st.caption(
        "Perturbs each parameter across its [min, max] range and ranks by final_capability_index swing."
    )
    st.dataframe(ov["one_at_a_time"]["rankings"], width="stretch")

    st.subheader("Morris Elementary-Effects Sensitivity")
    st.caption(
        f"Global sensitivity across n={ov['morris']['n_trajectories']} trajectories (mu_star = mean absolute effect, sigma = interaction/nonlinearity)."
    )
    st.dataframe(ov["morris"]["rankings"], width="stretch")

    st.subheader("Persisted Simulation Runs")
    st.caption(
        "Stored simulation runs showing model_version, config_hash, seed, and calibration_label."
    )
    if ov["runs"]:
        st.dataframe(
            [
                {
                    "id": str(r["id"])[:8],
                    "model_name": r["model_name"],
                    "model_version": r["model_version"],
                    "config_hash": str(r["config_hash"])[:12],
                    "random_seed": r["random_seed"],
                    "calibration_label": r["calibration_label"],
                    "created_at": r["created_at"],
                }
                for r in ov["runs"]
            ],
            width="stretch",
        )
    else:
        st.info("No simulation runs persisted yet.")
