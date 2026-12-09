"""Shared Streamlit renderer for OASIOS Session 26 pure chart builders."""

from __future__ import annotations

from typing import Any


def render_chart_result(
    st: Any,
    result: dict[str, Any],
    *,
    key: str,
) -> None:
    """Render a chart builder result dict with metadata badges, thin-data handling, and CSV download."""
    meta = result.get("metadata") or {}
    title = str(result.get("title") or "Chart")
    badge = str(meta.get("badge") or "tool diagnostics")
    n_val = meta.get("n", 0)
    scope = str(meta.get("scope") or "all")
    cond = meta.get("conditional_note")

    st.subheader(title)
    cap_parts = [f"Badge: **{badge}**", f"n = {n_val}", f"scope: {scope}"]
    if cond:
        cap_parts.append(str(cond))
    st.caption(" | ".join(cap_parts))

    if result.get("status") == "insufficient_data":
        reason = str(result.get("reason") or "Below minimum data threshold.")
        st.info(f"Insufficient data: {reason}")
    else:
        fig = result.get("figure")
        if fig is not None:
            st.plotly_chart(fig, width="stretch")
        elif result.get("data_rows"):
            st.dataframe(result["data_rows"], width="stretch")

    csv_text = result.get("csv") or ""
    if csv_text:
        st.download_button(
            "Download chart data (CSV)",
            data=csv_text,
            file_name=f"{key}.csv",
            mime="text/csv",
            key=f"dl_{key}",
        )
