"""Streamlit view for OASIOS World Indicators (separate from Tool Health)."""

from __future__ import annotations

from typing import Any

from interface import ServiceContext


def load_indicators_overview(ctx: ServiceContext) -> dict[str, Any]:
    """Load world indicator summaries and series."""
    if not hasattr(ctx, "indicators") or ctx.indicators is None:
        return {"total": 0, "active": 0, "blocked": 0, "indicators": []}
    summary = ctx.indicators.get_indicator_summary()
    return {
        "total": len(summary),
        "active": sum(1 for i in summary if i.get("status") == "active"),
        "blocked": sum(
            1 for i in summary if i.get("status") == "blocked_until_reviewed"
        ),
        "indicators": summary,
    }


def render(ctx: ServiceContext) -> None:
    """Render the World Indicators page."""
    import streamlit as st

    st.header("World Indicators")
    st.caption(
        "Structured, time-stamped empirical indicators of the world (kept separate from Tool Health). "
        "Indicators from unreviewed sources remain blocked until human review."
    )

    overview = load_indicators_overview(ctx)
    c1, c2, c3 = st.columns(3)
    c1.metric("Total Indicators", overview["total"])
    c2.metric("Active (Reviewed)", overview["active"])
    c3.metric("Blocked Until Reviewed", overview["blocked"])

    rows = overview["indicators"]
    if not rows:
        st.info("No world indicators configured.")
        return

    table_rows = [
        {
            "id": r["id"],
            "name": r["name"],
            "source_id": r["source_id"],
            "unit": r["unit"],
            "latest_value": r["latest_value"],
            "latest_observed_at": r["latest_observed_at"],
            "observations_n": r["observation_count"],
            "freshness": r["freshness"],
            "status": r["status"],
            "blocked_reason": r.get("blocked_reason"),
        }
        for r in rows
    ]
    st.dataframe(table_rows, width="stretch")

    for r in rows:
        series = r.get("series") or []
        if series:
            st.subheader(f"{r['name']} (n={len(series)})")
            chart_data = {s["observed_at"]: s["value"] for s in series}
            st.line_chart(chart_data)
