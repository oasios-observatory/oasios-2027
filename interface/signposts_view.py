"""Streamlit view for OASIOS Signposts and Indicator Alignment."""

from __future__ import annotations

from typing import Any

from analysis.chart_builders import (
    build_signpost_alignment_chart,
    build_signpost_bullet_chart,
)
from analysis.signpost_evaluator import ALIGNMENT_DISCLAIMER, compute_alignment_summary
from interface import ServiceContext
from interface.banners import render_active_banners
from interface.chart_renderer import render_chart_result
from interface.docs_helper import render_term_help
from interface.ui_guides import render_page_guide


def load_signposts_overview(ctx: ServiceContext) -> dict[str, Any]:
    """Load signposts, non-discriminating signposts, and per-archetype indicator alignment."""
    if not hasattr(ctx, "signposts") or ctx.signposts is None:
        return {
            "disclaimer": ALIGNMENT_DISCLAIMER,
            "archetypes": [],
            "non_discriminating_signposts": [],
            "signposts": [],
        }
    alignment = compute_alignment_summary(signpost_repository=ctx.signposts)
    all_sps = ctx.signposts.list_signposts(status="all")
    enriched = [
        {**sp, "latest_status": ctx.signposts.get_latest_status(str(sp["id"]))}
        for sp in all_sps
    ]
    return {
        "disclaimer": alignment["disclaimer"],
        "archetypes": alignment["archetypes"],
        "non_discriminating_signposts": alignment["non_discriminating_signposts"],
        "signposts": enriched,
    }


def render(ctx: ServiceContext) -> None:
    """Render the Signposts & Indicator Alignment page."""
    import streamlit as st

    st.header("Signposts & Indicator Alignment")
    render_page_guide("signposts")
    render_term_help("Indicator alignment")
    ov = load_signposts_overview(ctx)
    has_iv = any(
        (s.get("latest_status") or {}).get("interval_low") is not None
        for s in ov["signposts"]
    )
    render_active_banners(is_signpost_view=True, has_intervals=has_iv)
    st.info(ov["disclaimer"])
    from interface.safeguards import (
        assert_writable_db,
        is_demo_db,
        require_acting_person,
        require_confirmation,
    )

    sp_actor = st.text_input(
        "Acting person's name (required)", value="", key="sp_actor"
    )
    sp_confirm = st.checkbox(
        "Confirm: evaluate and persist signpost statuses", key="sp_confirm"
    )
    if st.button(
        "Evaluate Active Signposts", key="sp_eval_btn", disabled=is_demo_db(ctx.db_path)
    ):
        try:
            assert_writable_db(ctx.db_path)
            require_acting_person(sp_actor, "evaluating active signposts")
            require_confirmation(sp_confirm, "evaluating active signposts")
        except Exception as exc:
            st.error(str(exc))
            return
        from analysis.signpost_evaluator import evaluate_all_signposts

        res = evaluate_all_signposts(
            signpost_repository=ctx.signposts,
            indicator_repository=ctx.indicators,
            trend_repository=ctx.trends,
            signal_repository=ctx.signals,
        )
        st.success(f"Evaluated {len(res)} active signpost(s).")
        st.rerun()

    st.subheader("Indicator Alignment by Archetype")
    st.caption(
        "Independent evidence-alignment counts per archetype; values are not normalized across archetypes."
    )
    align_chart = build_signpost_alignment_chart(
        {"archetypes": ov["archetypes"]},
        {"scope": "active discriminating signposts"},
    )
    render_chart_result(st, align_chart, key="sp_alignment_chart")
    if ov["archetypes"]:
        st.dataframe(ov["archetypes"], width="stretch")
    else:
        st.info("No active discriminating signposts evaluated yet.")

    st.subheader("Signpost Statuses")
    st.caption(
        "Latest deterministic evaluation (`triggered`, `not_triggered`, `uncertain`, or `insufficient_data`) for each registered signpost."
    )
    bullet_chart = build_signpost_bullet_chart(
        {"signposts": ov["signposts"]},
        {"scope": "evaluated signposts"},
    )
    render_chart_result(st, bullet_chart, key="sp_bullet_chart")
    if ov["signposts"]:
        rows = [
            {
                "key": s["signpost_key"],
                "archetype_id": s["archetype_id"],
                "indicator_id": s["indicator_id"],
                "direction": s["direction"],
                "condition": f"{s['condition_type']} {s['threshold_operator']} {s['threshold_value']}",
                "status": s["status"],
                "eval_status": (s.get("latest_status") or {}).get("status")
                or "not_evaluated",
                "evidence_value": (s.get("latest_status") or {}).get("evidence_value"),
                "interval": (
                    f"[{(s.get('latest_status') or {}).get('interval_low')}, {(s.get('latest_status') or {}).get('interval_high')}]"
                    if (s.get("latest_status") or {}).get("interval_low") is not None
                    else "n/a"
                ),
                "adequacy": (s.get("latest_status") or {}).get("adequacy_label")
                or (s.get("latest_status") or {}).get("adequacy_status")
                or "n/a",
                "non_discriminating": s.get("is_non_discriminating"),
            }
            for s in ov["signposts"]
        ]
        st.dataframe(rows, width="stretch")
    else:
        st.info("No signposts registered yet.")

    if ov["non_discriminating_signposts"]:
        st.subheader("Non-Discriminating Signposts (Excluded from Alignment Summary)")
        st.caption(
            "Signposts that point identically to multiple archetypes and therefore cannot distinguish between them."
        )
        st.dataframe(ov["non_discriminating_signposts"], width="stretch")
