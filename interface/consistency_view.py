"""Streamlit view for OASIOS Morphological Consistency Matrix."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from interface import ServiceContext
from parameter_engine.consistency_matrix import (
    ConsistencyMatrixError,
    load_consistency_matrix,
)


def load_consistency_overview(
    ctx: ServiceContext,
    *,
    matrix_path: str | Path = Path("config/consistency_matrix.yaml"),
) -> dict[str, Any]:
    """Load consistency matrix, coverage metrics, and rated pairs."""
    try:
        matrix = load_consistency_matrix(matrix_path)
    except ConsistencyMatrixError as exc:
        return {"error": str(exc), "coverage": None, "pairs": []}

    scenarios = ctx.scenarios.get_all() if hasattr(ctx, "scenarios") else []
    coverage = matrix.compute_coverage(existing_scenarios=scenarios)
    pairs = [
        {
            "param_a": p.param_a,
            "value_a": p.value_a,
            "param_b": p.param_b,
            "value_b": p.value_b,
            "rating": p.rating,
            "reason": p.reason,
        }
        for p in matrix.pairs
    ]
    return {"error": None, "coverage": coverage, "pairs": pairs}


def render(ctx: ServiceContext) -> None:
    """Render the Consistency Matrix page."""
    import streamlit as st

    st.header("Morphological Consistency Matrix")
    st.caption(
        "Inspectable, versioned pairwise parameter ratings (consistent, conditional, inconsistent) "
        "and their share of excluded parameter space."
    )

    ov = load_consistency_overview(ctx)
    if ov.get("error"):
        st.error(ov["error"])
        return

    cov = ov["coverage"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Matrix Version", cov["version"])
    c2.metric("Total Pairs", cov["total_pairs"])
    c3.metric("Excluded Share", f"{cov['excluded_share']:.1%}")
    c4.metric("Existing Inconsistent Scenarios", cov["existing_scenarios_inconsistent"])

    rating_filter = st.selectbox(
        "Filter by rating",
        ["inconsistent", "conditional", "consistent", "all"],
        index=0,
        key="cm_rating_filter",
    )
    reason_query = (
        st.text_input("Filter by reason text", value="", key="cm_reason_query")
        .strip()
        .lower()
    )

    rows = ov["pairs"]
    if rating_filter != "all":
        rows = [r for r in rows if r["rating"] == rating_filter]
    if reason_query:
        rows = [r for r in rows if reason_query in str(r.get("reason") or "").lower()]

    st.dataframe(rows, width="stretch")
