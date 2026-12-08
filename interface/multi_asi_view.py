"""Streamlit view for OASIOS Multi-ASI Exploration, Stratified Planning, and Parent Composition."""

from __future__ import annotations

from typing import Any

from analysis.multi_asi_exploration import (
    MultiAsiComparisonError,
    build_multi_asi_exploration_data,
    compare_three_way_methods,
)
from composition.composer import plan_composition_dry_run
from interface import ServiceContext
from interface.banners import render_active_banners
from interface.docs_helper import render_term_help
from interface.safeguards import render_security_banner
from interface.ui_guides import render_page_guide
from parameter_engine.multi_asi import plan_multi_asi_run


def load_multi_asi_overview(
    ctx: ServiceContext,
    *,
    min_per_cell: int = 30,
    seed: int = 42,
) -> dict[str, Any]:
    """Load Multi-ASI strata coverage, cell comparisons, composition dry-run, and three-way status."""
    exploration = build_multi_asi_exploration_data(
        ctx, min_per_cell=min_per_cell, seed=seed
    )

    scenarios = ctx.scenarios.get_all()
    psets = ctx.parameters.get_all()
    try:
        three_way = {
            "status": "ready",
            "report": compare_three_way_methods(
                scenarios, psets, min_per_cell=min_per_cell, seed=seed
            ),
        }
    except (MultiAsiComparisonError, ValueError) as exc:
        three_way = {
            "status": "blocked",
            "reason": str(exc),
            "counts": {
                m: sum(
                    1
                    for sc in scenarios
                    if str(sc.get("generation_method") or "").strip().lower() == m
                )
                for m in ("direct", "perturbed", "composed")
            },
        }

    return {
        "exploration": exploration,
        "three_way": three_way,
    }


def render(ctx: ServiceContext) -> None:
    """Render the Multi-ASI Exploration & Composition page."""
    import streamlit as st

    st.header("Multi-ASI Exploration & Parent Composition")
    render_security_banner(ctx)
    render_page_guide("multi_asi")
    render_term_help("Indicator alignment")
    st.caption(
        "Explore Multi-ASI strata coverage, dry-run parent composition, three-way method comparisons, "
        "actor-count sensitivity, and narrative audits."
    )

    ov = load_multi_asi_overview(ctx)
    exp = ov["exploration"]
    three_way = ov["three_way"]

    quota = exp.get("quota_coverage") or {}
    counts_list = [int(v.get("observed_count") or 0) for v in quota.values()]
    render_active_banners(
        per_condition_counts=counts_list or [0],
        has_intervals=True,
        is_signpost_view=True,
    )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Multi-ASI Scenarios", exp.get("multi_asi_scenario_count", 0))
    c2.metric("Strata Defined", len(quota))
    c3.metric("Consistency Matrix", str(exp.get("matrix_coherence") or "unknown"))
    c4.metric("Three-Way Status", str(three_way.get("status") or "blocked"))

    t_exp, t_comp, t_three, t_sim, t_aud = st.tabs(
        [
            "Exploration & Strata",
            "Parent Composition (Dry-Run)",
            "Three-Way Comparison",
            "Actor Sensitivity & Alignment",
            "Narrative Audit",
        ]
    )

    with t_exp:
        st.subheader("Strata Quota Coverage")
        if quota:
            quota_rows = [
                {
                    "stratum_id": sid,
                    "observed_count": info.get("observed_count", 0),
                    "min_count": info.get("min_count", 0),
                }
                for sid, info in sorted(quota.items())
            ]
            st.dataframe(quota_rows, width="stretch")
        else:
            st.info("No Multi-ASI strata configured.")

        st.subheader("Cell Comparison (`one` vs `two_to_three` vs `many`)")
        cell_comp = exp.get("comparison") or {}
        if cell_comp.get("status") == "blocked" or exp.get("comparison_error"):
            st.warning(
                str(
                    cell_comp.get("reason")
                    or exp.get("comparison_error")
                    or "Cell comparison blocked."
                )
            )
        elif cell_comp:
            st.json(cell_comp)
        else:
            st.info("No Multi-ASI cell comparison data available yet.")

        st.subheader("Stratified Run Planner (Dry-Run)")
        p_c1, p_c2 = st.columns(2)
        with p_c1:
            plan_count = int(
                st.number_input(
                    "Planned scenario count",
                    min_value=1,
                    max_value=200,
                    value=12,
                    key="masi_plan_count",
                )
            )
        with p_c2:
            plan_seed = int(
                st.number_input(
                    "Base random seed",
                    min_value=0,
                    max_value=100000,
                    value=42,
                    key="masi_plan_seed",
                )
            )
        if st.button("Preview Stratified Plan (Dry-Run)", key="masi_plan_btn"):
            plan = plan_multi_asi_run(count=plan_count, seed=plan_seed)
            st.json(plan)

    with t_comp:
        st.subheader("Parent Composition Planner (Read-Only Dry-Run)")
        st.caption(
            "Selects compatible single-ASI parent scenarios and previews composed Multi-ASI "
            "parameter profiles without writing to the database."
        )
        cc1, cc2, cc3 = st.columns(3)
        with cc1:
            arity = int(
                st.selectbox("Parent arity", [2, 3], index=0, key="masi_comp_arity")
            )
        with cc2:
            limit = int(
                st.number_input(
                    "Max parent groups",
                    min_value=1,
                    max_value=50,
                    value=5,
                    key="masi_comp_limit",
                )
            )
        with cc3:
            comp_seed = int(
                st.number_input(
                    "Composition seed",
                    min_value=0,
                    max_value=100000,
                    value=42,
                    key="masi_comp_seed",
                )
            )
        comp_digest = st.text_input(
            "Pinned model digest (required)",
            value="",
            placeholder="e.g., sha256:...",
            help="Pinned Ollama model digest (cannot be empty or 'latest').",
            key="masi_comp_digest",
        )
        if st.button("Preview Composition Plan (Dry-Run)", key="masi_comp_btn"):
            try:
                plan = plan_composition_dry_run(
                    ctx.db_path,
                    model_digest=comp_digest.strip() or None,
                    arity=arity,
                    limit=limit,
                    seed=comp_seed,
                )
                st.json(plan)
            except Exception as exc:
                st.error(str(exc))

    with t_three:
        st.subheader(
            "Three-Way Method Comparison (`direct` vs `perturbed` vs `composed`)"
        )
        if three_way["status"] == "blocked":
            st.warning(three_way["reason"])
            st.dataframe(
                [
                    {"method": k, "scenario_count": v}
                    for k, v in (three_way.get("counts") or {}).items()
                ],
                width="stretch",
            )
        else:
            st.json(three_way["report"])

    with t_sim:
        st.subheader("Actor-Count Sensitivity & Archetype Alignment")
        actor_sens = exp.get("simulation_actor_sensitivity") or []
        if actor_sens:
            st.dataframe(actor_sens, width="stretch")
        else:
            st.info("No actor-count sensitivity rows available.")

        alignment = exp.get("signpost_alignment") or {}
        if alignment.get("archetypes"):
            st.dataframe(alignment["archetypes"], width="stretch")
        else:
            st.info("No active discriminating signpost alignment data.")

    with t_aud:
        st.subheader("Multi-ASI Narrative Audit")
        from pathlib import Path as _Path

        from tools.audit_multi_asi import run_multi_asi_audit
        from tools.evaluate_multi_asi_audit import evaluate_multi_asi_labels

        if st.button("Run Multi-ASI Narrative Audit", key="masi_audit_btn"):
            try:
                aud_res = run_multi_asi_audit(db_path=ctx.db_path)
                st.json(aud_res)
            except Exception as exc:
                st.error(str(exc))

        sample_csv = _Path("data/multi_asi_label_sample.csv")
        if sample_csv.exists() and st.button(
            "Evaluate Human Label Sample", key="masi_eval_lbl_btn"
        ):
            try:
                st.json(evaluate_multi_asi_labels(sample_csv))
            except Exception as exc:
                st.error(str(exc))
