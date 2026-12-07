"""Centralized epistemic and operational banners for OASIOS interface views."""

from __future__ import annotations

from typing import Any, Iterable, Optional

BANNER_EXPLORATORY = (
    "Exploratory results only: fewer than 30 scenarios per condition; "
    "do not treat differences as confirmatory."
)
BANNER_UNREVIEWED_SOURCES = (
    "Unreviewed sources included: some signals in this view come from "
    "unreviewed or conditional sources."
)
BANNER_INTERVAL_CONDITIONAL = (
    "Intervals shown are conditional on the model structure, which is assumed."
)
BANNER_ALIGNMENT_NOT_PROBABILITY = (
    "Indicator alignment is not probability or likelihood; "
    "counts are independent across archetypes and not normalized."
)


def evaluate_exploratory_banner(
    per_condition_counts: dict[str, int] | Iterable[int],
    *,
    min_per_condition: int = 30,
) -> Optional[str]:
    """Return exploratory banner when any condition has fewer than min_per_condition items."""
    counts = (
        list(per_condition_counts.values())
        if isinstance(per_condition_counts, dict)
        else list(per_condition_counts)
    )
    if not counts:
        return None
    if any(int(c) < min_per_condition for c in counts):
        return BANNER_EXPLORATORY
    return None


def evaluate_unreviewed_banner(
    signals_or_flag: Iterable[dict[str, Any]] | bool,
) -> Optional[str]:
    """Return unreviewed-sources banner if flag is True or any signal is not 'reviewed'."""
    if isinstance(signals_or_flag, bool):
        return BANNER_UNREVIEWED_SOURCES if signals_or_flag else None
    for sig in signals_or_flag:
        status = sig.get("review_status_at_collection")
        if status is not None and str(status).strip().lower() != "reviewed":
            return BANNER_UNREVIEWED_SOURCES
        if sig.get("reviewed") is False:
            return BANNER_UNREVIEWED_SOURCES
    return None


def evaluate_interval_banner(has_intervals: bool) -> Optional[str]:
    """Return conditional-interval banner when uncertainty intervals are displayed."""
    return BANNER_INTERVAL_CONDITIONAL if has_intervals else None


def evaluate_alignment_banner(is_signpost_view: bool = True) -> Optional[str]:
    """Return indicator-alignment disclaimer banner on signpost views."""
    return BANNER_ALIGNMENT_NOT_PROBABILITY if is_signpost_view else None


def render_active_banners(
    *,
    per_condition_counts: Optional[dict[str, int] | Iterable[int]] = None,
    unreviewed_signals: Optional[Iterable[dict[str, Any]] | bool] = None,
    has_intervals: bool = False,
    is_signpost_view: bool = False,
) -> list[str]:
    """Evaluate and render all applicable banners in Streamlit; return rendered texts."""
    import streamlit as st

    messages: list[str] = []
    if per_condition_counts is not None:
        msg = evaluate_exploratory_banner(per_condition_counts)
        if msg:
            st.warning(msg)
            messages.append(msg)
    if unreviewed_signals is not None:
        msg = evaluate_unreviewed_banner(unreviewed_signals)
        if msg:
            st.warning(msg)
            messages.append(msg)
    if has_intervals:
        msg = evaluate_interval_banner(True)
        if msg:
            st.info(msg)
            messages.append(msg)
    if is_signpost_view:
        msg = evaluate_alignment_banner(True)
        if msg:
            st.info(msg)
            messages.append(msg)
    return messages
