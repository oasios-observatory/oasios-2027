"""Signal exploration and trend visualization view."""

from __future__ import annotations

from collections import Counter
from typing import Any, Optional

from interface import ServiceContext


def load_signals_overview(
    ctx: ServiceContext,
    *,
    classification_filter: Optional[str] = None,
    source_filter: Optional[str] = None,
    min_relevance: float = 0.0,
) -> dict[str, Any]:
    """Load filtered signals and summary distributions."""
    all_signals = ctx.signals.get_all()

    classifications = sorted(
        {str(s.get("classification")) for s in all_signals if s.get("classification")}
    )
    sources = sorted(
        {str(s.get("source_name")) for s in all_signals if s.get("source_name")}
    )

    filtered: list[dict[str, Any]] = []
    class_counts: Counter[str] = Counter()
    source_counts: Counter[str] = Counter()

    for sig in all_signals:
        rel = float(sig.get("relevance_score") or 0.0)
        if rel < min_relevance:
            continue
        if (
            classification_filter
            and classification_filter != "all"
            and sig.get("classification") != classification_filter
        ):
            continue
        if (
            source_filter
            and source_filter != "all"
            and sig.get("source_name") != source_filter
        ):
            continue

        cls_name = str(sig.get("classification") or "unclassified")
        src_name = str(sig.get("source_name") or "unknown")
        class_counts[cls_name] += 1
        source_counts[src_name] += 1

        filtered.append(
            {
                "id": str(sig["id"]),
                "title": sig.get("title"),
                "classification": cls_name,
                "source_name": src_name,
                "signal_type": sig.get("signal_type"),
                "relevance_score": rel,
                "confidence_score": float(sig.get("confidence_score") or 0.0),
                "source_url": sig.get("source_url"),
                "collected_at": sig.get("collected_at"),
            }
        )

    return {
        "total_count": len(all_signals),
        "filtered_count": len(filtered),
        "available_classifications": classifications,
        "available_sources": sources,
        "classification_counts": dict(class_counts),
        "source_counts": dict(source_counts),
        "signals": filtered,
    }


def render(ctx: ServiceContext) -> None:
    """Render the Streamlit Signal Intelligence page."""
    import streamlit as st

    st.header("Signal Intelligence")

    baseline = load_signals_overview(ctx)

    c1, c2, c3 = st.columns(3)
    with c1:
        cls_filter = st.selectbox(
            "Classification",
            ["all"] + baseline["available_classifications"],
            key="sig_cls_filter",
        )
    with c2:
        src_filter = st.selectbox(
            "Source",
            ["all"] + baseline["available_sources"],
            key="sig_src_filter",
        )
    with c3:
        min_rel = float(
            st.slider("Minimum relevance", 0.0, 1.0, 0.0, 0.05, key="sig_min_rel")
        )

    data = load_signals_overview(
        ctx,
        classification_filter=cls_filter,
        source_filter=src_filter,
        min_relevance=min_rel,
    )

    m1, m2, m3 = st.columns(3)
    m1.metric("Total Signals", data["total_count"])
    m2.metric("Filtered Signals", data["filtered_count"])
    m3.metric("Distinct Sources", len(data["source_counts"]))

    if data["classification_counts"]:
        st.subheader("Classification Distribution")
        st.bar_chart(data["classification_counts"])

    st.subheader("Signals")
    st.dataframe(data["signals"], use_container_width=True)
