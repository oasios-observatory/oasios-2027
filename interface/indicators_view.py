"""Streamlit view for OASIOS World Indicators (separate from Tool Health)."""

from __future__ import annotations

from typing import Any

from interface import ServiceContext
from interface.ui_guides import render_page_guide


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
    render_page_guide("indicators")
    st.caption(
        "Structured, time-stamped empirical indicators of the world (kept separate from Tool Health). "
        "Indicators from unreviewed sources remain blocked until human review."
    )

    c_act1, c_act2 = st.columns(2)
    with c_act1:
        if st.button("Collect Active Indicators", key="ind_collect_btn"):
            from signal_intelligence.indicator_collector import collect_indicators

            res = collect_indicators(indicator_repository=ctx.indicators)
            st.success(
                f"Collected: {res.get('collected', 0)}, skipped: {res.get('skipped', 0)}"
            )
            st.rerun()
    with c_act2:
        if st.button("Evaluate Adequacy & MDC", key="ind_adeq_btn"):
            from analysis.adequacy import evaluate_indicator_adequacy

            inds = ctx.indicators.list_indicators()
            for ind in inds:
                evaluate_indicator_adequacy(
                    ctx.indicators, str(ind["id"]), persist=True
                )
            st.success(f"Evaluated adequacy for {len(inds)} indicator(s).")
            st.rerun()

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
            "adequacy": (r.get("adequacy") or {}).get("adequacy_status")
            or "not_evaluated",
            "blocked_reason": r.get("blocked_reason"),
        }
        for r in rows
    ]
    st.dataframe(table_rows, width="stretch")

    st.subheader("Indicator Adequacy & Minimum Detectable Change (MDC)")
    st.caption(
        "Status guide: **adequate** = meets all sample, history, missingness, revision, and MDC power thresholds; "
        "**marginal** = near a threshold or MDC is large relative to observed range; "
        "**insufficient** = too few observations, too short a history, excessive missing/revision rate, or no MDC found."
    )
    adeq_rows = []
    for r in rows:
        ad = r.get("adequacy")
        if ad:
            adeq_rows.append(
                {
                    "indicator": r["id"],
                    "n (rt/bf)": f"{ad.get('n_observations', 0)} ({ad.get('n_realtime', 0)}/{ad.get('n_backfilled', 0)})",
                    "history_days": ad.get("history_days"),
                    "missing_rate": ad.get("missing_rate"),
                    "revision_rate": ad.get("revision_rate"),
                    "noise": ad.get("noise_level"),
                    "mdc": (
                        f"{ad.get('mdc_value')} {ad.get('mdc_unit') or ''} {ad.get('mdc_per') or ''}".strip()
                        if ad.get("mdc_value") is not None
                        else "none"
                    ),
                    "status": ad.get("adequacy_status"),
                    "reasons": "; ".join(ad.get("reasons") or []),
                    "evaluated_at": str(ad.get("evaluated_at") or "")[:19],
                }
            )
    if adeq_rows:
        st.dataframe(adeq_rows, width="stretch")
    else:
        st.info(
            "No adequacy evaluations recorded yet. Run `python main.py indicators adequacy --all`."
        )

    for r in rows:
        series = r.get("series") or []
        if series:
            st.subheader(f"{r['name']} (n={len(series)})")
            chart_data = {s["observed_at"]: s["value"] for s in series}
            st.line_chart(chart_data)
