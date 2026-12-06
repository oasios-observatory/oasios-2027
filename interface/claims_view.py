"""Streamlit view for OASIOS short-horizon forecast claims (open, due, resolved)."""

from __future__ import annotations

from typing import Any

from interface import ServiceContext


def load_claims_overview(ctx: ServiceContext) -> dict[str, Any]:
    """Load open, due, and resolved claim counts and records (no scoring yet)."""
    if not hasattr(ctx, "claims") or ctx.claims is None:
        return {
            "counts": {"total": 0, "open": 0, "due": 0, "resolved": 0},
            "open_claims": [],
            "due_claims": [],
            "resolved_claims": [],
        }
    return {
        "counts": ctx.claims.get_claim_counts(),
        "open_claims": ctx.claims.list_claims(status="open"),
        "due_claims": ctx.claims.list_claims(status="due"),
        "resolved_claims": ctx.claims.list_claims(status="resolved"),
    }


def _summarize_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for c in rows:
        latest = c.get("latest_resolution") or {}
        out.append(
            {
                "id": str(c.get("id") or "")[:8],
                "title": c.get("title"),
                "indicator": c.get("indicator"),
                "threshold": f"{c.get('threshold_direction')} {c.get('threshold_value')} {c.get('threshold_unit')}",
                "resolution_date": c.get("resolution_date"),
                "baseline_method": c.get("baseline_method"),
                "assessed_by": c.get("assessed_by"),
                "content_hash": str(c.get("content_hash") or "")[:12],
                "integrity_ok": c.get("integrity_ok"),
                "outcome": latest.get("outcome") if latest else None,
            }
        )
    return out


def render(ctx: ServiceContext) -> None:
    """Render the Claims page in the OASIOS dashboard."""
    import streamlit as st

    st.header("Short-Horizon Claim Registry")
    st.caption(
        "Immutable short-horizon claims registered before outcomes are known. "
        "Scoring is deferred until sufficient resolutions accumulate."
    )

    overview = load_claims_overview(ctx)
    counts = overview["counts"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Claims", counts["total"])
    c2.metric("Open Claims", counts["open"])
    c3.metric("Due Claims", counts["due"])
    c4.metric("Resolved Claims", counts["resolved"])

    st.subheader("Due Claims (Awaiting Resolution)")
    if overview["due_claims"]:
        st.dataframe(_summarize_rows(overview["due_claims"]), width="stretch")
    else:
        st.info("No claims are currently due for resolution.")

    st.subheader("Open Claims")
    if overview["open_claims"]:
        st.dataframe(_summarize_rows(overview["open_claims"]), width="stretch")
    else:
        st.info("No open claims registered.")

    st.subheader("Resolved Claims")
    if overview["resolved_claims"]:
        st.dataframe(_summarize_rows(overview["resolved_claims"]), width="stretch")
    else:
        st.info("No resolved claims yet.")
