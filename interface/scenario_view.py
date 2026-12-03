"""Scenario browsing and visualization view."""

from __future__ import annotations

from typing import Any, Optional

from interface import ServiceContext


def load_scenarios_list(
    ctx: ServiceContext,
    *,
    experiment_id: Optional[str] = None,
    method_filter: Optional[str] = None,
    status_filter: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Load scenario summaries filtered by experiment, method, or validation status."""
    if experiment_id and experiment_id != "all":
        scenarios = ctx.scenarios.get_by_experiment(experiment_id)
    elif status_filter and status_filter != "all":
        scenarios = ctx.scenarios.get_by_status(status_filter)
    else:
        scenarios = ctx.scenarios.get_all()

    rows: list[dict[str, Any]] = []
    for sc in scenarios:
        if method_filter and method_filter != "all" and sc.get("generation_method") != method_filter:
            continue
        if status_filter and status_filter != "all" and sc.get("validation_status") != status_filter:
            continue
        rows.append(
            {
                "id": str(sc["id"]),
                "experiment_id": sc.get("experiment_id"),
                "parameter_set_id": sc.get("parameter_set_id"),
                "title": sc.get("title") or "(untitled)",
                "generation_method": sc.get("generation_method"),
                "validation_status": sc.get("validation_status"),
                "random_seed": sc.get("random_seed"),
                "model_name": sc.get("model_name"),
                "created_at": sc.get("created_at"),
            }
        )
    return rows


def load_scenario_detail(ctx: ServiceContext, scenario_id: str) -> Optional[dict[str, Any]]:
    """Load full scenario payload, linked signals, and validation history."""
    sc = ctx.scenarios.get_by_id(scenario_id)
    if sc is None:
        return None
    signals = ctx.scenarios.get_signals(scenario_id)
    validations = ctx.scenarios.get_validation_results(scenario_id)
    return {
        "scenario": sc,
        "signals": signals,
        "validation_results": validations,
    }


def render(ctx: ServiceContext) -> None:
    """Render the Streamlit Scenarios page."""
    import streamlit as st

    st.header("Scenarios")

    experiments = ctx.experiments.get_all()
    exp_options = ["all"] + [str(e["id"]) for e in experiments]

    c1, c2, c3 = st.columns(3)
    with c1:
        exp_filter = st.selectbox("Experiment", exp_options, key="sc_exp_filter")
    with c2:
        method_filter = st.selectbox(
            "Method",
            ["all", "speculative", "evidence_based", "genetic"],
            key="sc_method_filter",
        )
    with c3:
        status_filter = st.selectbox(
            "Validation status",
            ["all", "validated", "rejected", "pending", "archived"],
            key="sc_status_filter",
        )

    rows = load_scenarios_list(
        ctx,
        experiment_id=exp_filter,
        method_filter=method_filter,
        status_filter=status_filter,
    )
    st.dataframe(rows, use_container_width=True)

    if not rows:
        st.info("No scenarios match the selected filters.")
        return

    selected_id = st.selectbox(
        "Inspect scenario",
        [r["id"] for r in rows],
        format_func=lambda sid: next(
            (f"{r['title']} ({r['validation_status']})" for r in rows if r["id"] == sid),
            sid,
        ),
    )
    detail = load_scenario_detail(ctx, selected_id)
    if detail is None:
        return

    sc = detail["scenario"]
    assembled = (sc.get("assembled_data") or {}).get("scenario") or {}

    st.subheader(sc.get("title") or "(untitled)")
    st.write(sc.get("summary") or assembled.get("executive_summary") or "")

    arcs = assembled.get("narrative_arcs") or {}
    if arcs:
        with st.expander("Narrative Arcs", expanded=True):
            for key, val in arcs.items():
                st.markdown(f"**{key.replace('_', ' ').title()}:** {val}")

    implications = assembled.get("implications") or {}
    if implications:
        with st.expander("Implications"):
            for key, val in implications.items():
                st.markdown(f"**{key.title()}:** {val}")

    wildcards = assembled.get("wildcards") or []
    if wildcards:
        with st.expander("Wildcards"):
            for wc in wildcards:
                st.markdown(f"- {wc}")

    if detail["signals"]:
        with st.expander(f"Linked Signals ({len(detail['signals'])})"):
            st.dataframe(detail["signals"], use_container_width=True)

    if detail["validation_results"]:
        with st.expander(f"Validation History ({len(detail['validation_results'])})"):
            st.dataframe(detail["validation_results"], use_container_width=True)
