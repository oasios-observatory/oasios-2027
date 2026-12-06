"""Streamlit view for OASIOS Signposts and Indicator Alignment."""

from __future__ import annotations

from typing import Any

from analysis.signpost_evaluator import ALIGNMENT_DISCLAIMER, compute_alignment_summary
from interface import ServiceContext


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
    ov = load_signposts_overview(ctx)
    st.info(ov["disclaimer"])

    st.subheader("Indicator Alignment by Archetype")
    if ov["archetypes"]:
        st.dataframe(ov["archetypes"], width="stretch")
    else:
        st.info("No active discriminating signposts evaluated yet.")

    st.subheader("Signpost Statuses")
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
        st.dataframe(ov["non_discriminating_signposts"], width="stretch")
