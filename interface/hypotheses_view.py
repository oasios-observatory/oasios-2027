"""Streamlit view for OASIOS Causal Hypothesis Registry."""

from __future__ import annotations

from typing import Any

from interface import ServiceContext
from tools.import_influence_hypotheses import extract_influence_model_assumptions


def load_hypotheses_overview(ctx: ServiceContext) -> dict[str, Any]:
    """Load hypotheses, unreviewed influence deltas, and unlinked claims."""
    if not hasattr(ctx, "hypotheses") or ctx.hypotheses is None:
        return {"hypotheses": [], "unreviewed_deltas": [], "unlinked_claims": []}
    hyps = ctx.hypotheses.list_hypotheses(latest_only=True)
    active_delta_refs = ctx.hypotheses.get_active_linked_refs("influence_delta")
    all_deltas = extract_influence_model_assumptions()
    unreviewed_deltas = [
        d for d in all_deltas if d["linked_ref"] not in active_delta_refs
    ]
    unlinked_claims = ctx.hypotheses.get_unlinked_claims()
    return {
        "hypotheses": hyps,
        "unreviewed_deltas": unreviewed_deltas,
        "unlinked_claims": unlinked_claims,
    }


def render(ctx: ServiceContext) -> None:
    """Render the Causal Hypotheses page."""
    import streamlit as st

    st.header("Causal Hypothesis Registry")
    st.caption(
        "Every assumed relationship (influence deltas, signposts, claims, simulation parameters) is a named, "
        "versioned hypothesis. Association tests are labeled 'association, not causation'."
    )

    ov = load_hypotheses_overview(ctx)
    hyps = ov["hypotheses"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Hypotheses", len(hyps))
    c2.metric("Active", sum(1 for h in hyps if h["status"] == "active"))
    c3.metric("Unreviewed Influence Deltas", len(ov["unreviewed_deltas"]))
    c4.metric("Unlinked Claims", len(ov["unlinked_claims"]))

    st.subheader("Registered Hypotheses")
    if hyps:
        rows = [
            {
                "key": h["hypothesis_key"],
                "version": h["version"],
                "title": h["title"],
                "status": h["status"],
                "author": h["author"],
                "evidence_basis": h["evidence_basis"],
                "links": ", ".join(
                    f"{lnk['linked_type']}:{lnk['linked_ref']}"
                    for lnk in (h.get("links") or [])
                ),
                "latest_test": (
                    f"{h['latest_test']['result_label']} (lag={h['latest_test']['lag']}, association, not causation)"
                    if h.get("latest_test")
                    else "not tested"
                ),
            }
            for h in hyps
        ]
        st.dataframe(rows, width="stretch")
    else:
        st.info("No hypotheses registered yet.")

    st.subheader(
        "Influence Deltas Without an Active Hypothesis (Assumption Not Yet Reviewed)"
    )
    if ov["unreviewed_deltas"]:
        st.dataframe(ov["unreviewed_deltas"], width="stretch")
    else:
        st.success("All influence deltas are covered by active hypotheses.")

    st.subheader("Claims Without a Hypothesis Link")
    if ov["unlinked_claims"]:
        st.dataframe(ov["unlinked_claims"], width="stretch")
    else:
        st.success("All registered claims are linked to a hypothesis.")
