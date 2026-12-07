"""Scenario browsing and visualization view."""

from __future__ import annotations

from collections import Counter
from typing import Any, Optional

from interface import ServiceContext
from interface.ui_guides import render_page_guide


def load_scenarios_list(
    ctx: ServiceContext,
    *,
    experiment_id: Optional[str] = None,
    method_filter: Optional[str] = None,
    status_filter: Optional[str] = None,
    search_text: Optional[str] = None,
    takeoff_filter: Optional[str] = None,
    min_horizon: Optional[int] = None,
    max_horizon: Optional[int] = None,
    min_signals: int = 0,
    seed_filter: Optional[int] = None,
    multi_asi_filter: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Load scenario summaries enriched with horizon, narrative depth, and signal counts."""
    if experiment_id and experiment_id != "all":
        scenarios = ctx.scenarios.get_by_experiment(experiment_id)
    elif status_filter and status_filter != "all":
        scenarios = ctx.scenarios.get_by_status(status_filter)
    else:
        scenarios = ctx.scenarios.get_all()

    from parameter_engine.parameter_mapper import ParameterMapper

    _mapper = ParameterMapper()
    pset_cache = {str(p["id"]): p for p in ctx.parameters.get_all()}

    rows: list[dict[str, Any]] = []
    for sc in scenarios:
        if sc.get("excluded"):
            continue
        if (
            method_filter
            and method_filter != "all"
            and sc.get("generation_method") != method_filter
        ):
            continue
        sc_status = sc.get("status") or sc.get("validation_status") or "draft"
        if status_filter and status_filter != "all" and sc_status != status_filter:
            continue

        assembled = (sc.get("assembled_data") or {}).get("scenario") or {}
        structured = sc.get("structured_data") or {}
        pset_row = pset_cache.get(str(sc.get("parameter_set_id") or "")) or {}
        pset_params = pset_row.get("parameters") or {}
        schema_ver = str(
            sc.get("schema_version") or pset_row.get("schema_version") or "1.0"
        )
        m_block = (
            pset_params.get("multi_asi")
            if isinstance(pset_params, dict)
            and isinstance(pset_params.get("multi_asi"), dict)
            else {}
        )
        num_asis = m_block.get("number_of_asis") if isinstance(m_block, dict) else None
        is_multi_asi = bool(
            schema_ver == "2.0" or num_asis in ("one", "two_to_three", "many")
        )
        if multi_asi_filter == "multi_asi_only" and not is_multi_asi:
            continue
        if multi_asi_filter == "single_asi_only" and is_multi_asi:
            continue
        horizon = assembled.get("target_horizon_years") or structured.get(
            "target_horizon_years"
        )
        emergence = (
            assembled.get("emergence_profile")
            or structured.get("emergence_profile")
            or {}
        )
        takeoff_speed = emergence.get("takeoff_speed")
        if (
            (horizon is None or takeoff_speed is None)
            and isinstance(pset_params, dict)
            and pset_params
        ):
            try:
                spec = _mapper.map_to_scenario_specification(parameters=pset_params)
                if horizon is None:
                    horizon = spec.get("target_horizon_years")
                if takeoff_speed is None:
                    takeoff_speed = (spec.get("emergence_profile") or {}).get(
                        "takeoff_speed"
                    )
            except Exception:
                pass
        if horizon is None and isinstance(pset_params, dict):
            horizon = (pset_params.get("ai_capability_progression") or {}).get(
                "horizon_years"
            )
        narrative_text = sc.get("narrative") or ""
        linked_signals = len(ctx.scenarios.get_signals(str(sc["id"])))

        if seed_filter is not None and sc.get("random_seed") != seed_filter:
            continue
        if (
            takeoff_filter
            and takeoff_filter != "all"
            and (takeoff_speed or "unknown") != takeoff_filter
        ):
            continue
        if min_horizon is not None and (horizon is None or int(horizon) < min_horizon):
            continue
        if max_horizon is not None and (horizon is None or int(horizon) > max_horizon):
            continue
        if min_signals > 0 and linked_signals < min_signals:
            continue
        if search_text and search_text.strip():
            q = search_text.strip().lower()
            haystack = " ".join(
                [
                    str(sc.get("id") or ""),
                    str(sc.get("title") or ""),
                    str(sc.get("summary") or ""),
                    narrative_text,
                ]
            ).lower()
            if q not in haystack:
                continue

        rows.append(
            {
                "id": str(sc["id"]),
                "experiment_id": sc.get("experiment_id"),
                "parameter_set_id": sc.get("parameter_set_id"),
                "title": sc.get("title") or "(untitled)",
                "generation_method": sc.get("generation_method") or "unknown",
                "is_multi_asi": is_multi_asi,
                "schema_version": schema_ver,
                "number_of_asis": num_asis or "single",
                "status": sc_status,
                "validation_status": sc_status,
                "random_seed": sc.get("random_seed"),
                "horizon_years": horizon,
                "target_horizon_years": horizon,
                "takeoff_speed": takeoff_speed,
                "narrative_chars": len(narrative_text),
                "linked_signals": linked_signals,
                "model_name": sc.get("model_name"),
                "model_version": sc.get("model_version"),
                "created_at": sc.get("created_at"),
            }
        )
    return rows


def load_scenario_detail(
    ctx: ServiceContext, scenario_id: str
) -> Optional[dict[str, Any]]:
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


def build_scenario_visualizations(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Build datasets for the 3 scenario visualizations."""
    status_counts: Counter[tuple[str, str]] = Counter()
    horizon_rows: list[dict[str, Any]] = []
    depth_rows: list[dict[str, Any]] = []

    for r in rows:
        method = str(r.get("generation_method") or "unknown")
        status = str(r.get("validation_status") or "draft")
        status_counts[(method, status)] += 1

        if isinstance(r.get("target_horizon_years"), (int, float)):
            horizon_rows.append(
                {
                    "title": r.get("title"),
                    "generation_method": method,
                    "target_horizon_years": float(r["target_horizon_years"]),
                    "takeoff_speed": r.get("takeoff_speed") or "unknown",
                }
            )

        depth_rows.append(
            {
                "title": r.get("title"),
                "generation_method": method,
                "narrative_chars": int(r.get("narrative_chars") or 0),
                "linked_signals": int(r.get("linked_signals") or 0),
            }
        )

    status_by_method = [
        {"generation_method": m, "validation_status": s, "count": cnt}
        for (m, s), cnt in sorted(status_counts.items())
    ]
    return {
        "status_by_method": status_by_method,
        "horizon_distribution": horizon_rows,
        "depth_vs_signals": depth_rows,
    }


def _render_scenario_charts(st: Any, viz: dict[str, Any]) -> None:
    """Render 3 scenario visualizations using Plotly (with Streamlit native fallback)."""
    try:
        import plotly.express as px
    except ImportError:
        px = None

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("1. Validation Status by Method")
        st.caption(
            "Shows how many scenarios passed, failed, or remain pending validation across each generation method."
        )
        status_rows = viz["status_by_method"]
        if status_rows:
            if px is not None:
                fig = px.bar(
                    status_rows,
                    x="generation_method",
                    y="count",
                    color="validation_status",
                    barmode="group",
                )
                fig.update_layout(margin=dict(t=10, b=10))
                st.plotly_chart(fig, width="stretch")
            else:
                agg: dict[str, int] = {}
                for r in status_rows:
                    key = f"{r['generation_method']}:{r['validation_status']}"
                    agg[key] = r["count"]
                st.bar_chart(agg)
        else:
            st.info("No scenario status data.")

    with c2:
        st.subheader("2. Target Horizon (Years) by Method")
        st.caption(
            "Compares projected ASI emergence timelines (in years) across speculative, evidence-based, and genetic runs."
        )
        horizon_rows = viz["horizon_distribution"]
        if horizon_rows:
            if px is not None:
                fig = px.box(
                    horizon_rows,
                    x="generation_method",
                    y="target_horizon_years",
                    color="generation_method",
                    points="all",
                    hover_data=["title", "takeoff_speed"],
                )
                fig.update_layout(showlegend=False, margin=dict(t=10, b=10))
                st.plotly_chart(fig, width="stretch")
            else:
                st.bar_chart(
                    {r["title"][:24]: r["target_horizon_years"] for r in horizon_rows}
                )
        else:
            st.info("No target horizon metadata available.")

    st.subheader("3. Narrative Depth vs. Linked Signals")
    st.caption(
        "Plots narrative length against linked weak-signal count to check whether evidence grounding changes output detail."
    )
    depth_rows = viz["depth_vs_signals"]
    if depth_rows:
        if px is not None:
            fig = px.scatter(
                depth_rows,
                x="linked_signals",
                y="narrative_chars",
                color="generation_method",
                hover_data=["title"],
            )
            fig.update_layout(margin=dict(t=10, b=10))
            st.plotly_chart(fig, width="stretch")
        else:
            st.scatter_chart(
                depth_rows,
                x="linked_signals",
                y="narrative_chars",
                color="generation_method",
            )
    else:
        st.info("No scenario depth data.")


def render(ctx: ServiceContext) -> None:
    """Render the Streamlit Scenarios page."""
    import streamlit as st

    st.header("Scenarios")
    render_page_guide("scenarios")

    experiments = ctx.experiments.get_all()
    exp_options = ["all"] + [str(e["id"]) for e in experiments]

    c1, c2, c3, c4 = st.columns(4)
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
            ["all", "validated", "rejected", "draft", "archived"],
            key="sc_status_filter",
        )
    with c4:
        multi_asi_filter = st.selectbox(
            "Multi-ASI Scope",
            ["all", "multi_asi_only", "single_asi_only"],
            key="sc_multi_asi_filter",
        )

    with st.expander("More Search Parameters", expanded=False):
        f1, f2, f3 = st.columns(3)
        with f1:
            search_text = st.text_input(
                "Keyword / Title / ID", value="", key="sc_search_text"
            )
            takeoff_filter = st.selectbox(
                "Takeoff speed",
                [
                    "all",
                    "acute_days",
                    "hard_months",
                    "moderate_years",
                    "soft_multi_decade",
                    "unknown",
                ],
                key="sc_takeoff_filter",
            )
        with f2:
            min_horizon = int(
                st.number_input(
                    "Min horizon (years)",
                    min_value=0,
                    max_value=50,
                    value=0,
                    step=1,
                    key="sc_min_h",
                )
            )
            max_horizon = int(
                st.number_input(
                    "Max horizon (years)",
                    min_value=1,
                    max_value=50,
                    value=50,
                    step=1,
                    key="sc_max_h",
                )
            )
        with f3:
            min_signals = int(
                st.number_input(
                    "Min linked signals",
                    min_value=0,
                    max_value=50,
                    value=0,
                    step=1,
                    key="sc_min_sig",
                )
            )
            seed_raw = st.text_input(
                "Random seed (optional)", value="", key="sc_seed_filter"
            )
            seed_filter = int(seed_raw.strip()) if seed_raw.strip().isdigit() else None

    rows = load_scenarios_list(
        ctx,
        experiment_id=exp_filter,
        method_filter=method_filter,
        status_filter=status_filter,
        search_text=search_text,
        takeoff_filter=takeoff_filter,
        min_horizon=min_horizon if min_horizon > 0 else None,
        max_horizon=max_horizon if max_horizon < 50 else None,
        min_signals=min_signals,
        seed_filter=seed_filter,
        multi_asi_filter=multi_asi_filter,
    )

    if not rows:
        st.info("No scenarios match the selected filters.")
        return

    viz = build_scenario_visualizations(rows)
    _render_scenario_charts(st, viz)

    st.subheader("Scenarios Table")
    st.dataframe(rows, width="stretch")

    selected_id = st.selectbox(
        "Inspect scenario",
        [r["id"] for r in rows],
        format_func=lambda sid: next(
            (
                f"{r['title']} ({r['validation_status']})"
                for r in rows
                if r["id"] == sid
            ),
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
            st.dataframe(detail["signals"], width="stretch")

    if detail["validation_results"]:
        with st.expander(f"Validation History ({len(detail['validation_results'])})"):
            st.dataframe(detail["validation_results"], width="stretch")
