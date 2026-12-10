"""Streamlit view for OASIOS Trend Detection (World Signals separate from Tool Health)."""

from __future__ import annotations

from typing import Any

from analysis.chart_builders import build_signal_coverage_adjusted_chart
from interface import ServiceContext
from interface.chart_renderer import render_chart_result
from interface.ui_guides import render_page_guide


def load_trends_overview(ctx: ServiceContext) -> dict[str, Any]:
    """Load latest World Signals trends separately from Tool Health trends."""
    if not hasattr(ctx, "trends") or ctx.trends is None:
        return {"world_signals": [], "tool_health": []}
    all_rows = ctx.trends.list_trend_results(limit=200)
    world = [
        r
        for r in all_rows
        if r["scope"] in ("world_indicator", "world_coverage_signal")
    ]
    tool = [r for r in all_rows if r["scope"] == "tool_health"]
    return {"world_signals": world, "tool_health": tool}


def _format_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "series_id": r["series_id"],
            "scope": r["scope"],
            "n": r["n"],
            "method": r["method"],
            "slope": r.get("statistic"),
            "ci_95_conditional": (
                f"[{r['interval_low']}, {r['interval_high']}] ({r['interval_label']})"
                if r.get("interval_low") is not None
                else "n/a"
            ),
            "p_adj": r.get("p_value_adjusted"),
            "survives_correction": r.get("survives_correction"),
            "adequacy": r.get("adequacy_label") or r.get("adequacy_status") or "n/a",
            "mdc_value": r.get("mdc_value"),
            "status_label": r["status_label"],
            "source_events": len(r.get("source_events") or []),
        }
        for r in rows
    ]


def render(ctx: ServiceContext) -> None:
    """Render the Trends page with World Signals and Tool Health kept separate."""
    import streamlit as st

    st.header("Trend Detection & Safeguards")
    render_page_guide("trends")
    st.caption(
        "All uncertainty intervals are conditional on the model structure. "
        "Insufficient indicators return 'insufficient data'; changes below MDC are labeled 'below detectable change'."
    )

    with st.expander("Run Trend Detection", expanded=False):
        st.caption(
            "Guideline: Computes Mann-Kendall / Sen's slope and BH-FDR adjusted p-values across world indicators and tool health metrics."
        )
        t1, t2, t3 = st.columns(3)
        with t1:
            tr_min_len = int(
                st.number_input(
                    "Min series length",
                    min_value=3,
                    max_value=50,
                    value=5,
                    key="tr_min_len",
                )
            )
        with t2:
            tr_alpha = float(
                st.number_input(
                    "FDR alpha",
                    min_value=0.01,
                    max_value=0.25,
                    value=0.05,
                    step=0.01,
                    key="tr_alpha",
                )
            )
        with t3:
            tr_seed = int(
                st.number_input("Random seed", min_value=0, value=42, key="tr_seed")
            )
        from interface.safeguards import (
            assert_writable_db,
            is_demo_db,
            require_acting_person,
            require_confirmation,
        )

        tr_actor = st.text_input(
            "Acting person's name (required)", value="", key="tr_actor"
        )
        tr_confirm = st.checkbox(
            "Confirm: run and persist trend detection", key="tr_confirm"
        )
        if st.button(
            "Run Trend Detection", key="tr_run_btn", disabled=is_demo_db(ctx.db_path)
        ):
            try:
                assert_writable_db(ctx.db_path)
                require_acting_person(tr_actor, "running trend detection")
                require_confirmation(tr_confirm, "running trend detection")
            except Exception as exc:
                st.error(str(exc))
                return
            from analysis.trend_detection import run_trend_detection

            res = run_trend_detection(
                indicator_repository=ctx.indicators,
                collection_repository=ctx.collection,
                trend_repository=ctx.trends,
                min_length=tr_min_len,
                alpha=tr_alpha,
                seed=tr_seed,
            )
            st.success(f"Evaluated {res.get('evaluated', 0)} series.")
            st.rerun()

    ov = load_trends_overview(ctx)

    st.subheader("World Signals (Indicators & Coverage-Adjusted Signals)")
    cov_sig = [
        r for r in ov["world_signals"] if r.get("scope") == "world_coverage_signal"
    ]
    sig_chart = build_signal_coverage_adjusted_chart(
        {"series": cov_sig},
        {"scope": "world_coverage_signal"},
    )
    render_chart_result(st, sig_chart, key="trends_cov_sig_chart")
    if ov["world_signals"]:
        st.dataframe(_format_rows(ov["world_signals"]), width="stretch")
    else:
        st.info(
            "No world signal trend evaluations recorded yet. Run `python main.py trends run`."
        )

    st.subheader("Tool Health (Generator, Fitness & Narrative Theme Trends)")
    if ov["tool_health"]:
        st.dataframe(_format_rows(ov["tool_health"]), width="stretch")
    else:
        st.info("No tool health trend evaluations recorded yet.")
