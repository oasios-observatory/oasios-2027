"""Comparative and statistical analysis interface view."""

from __future__ import annotations

from typing import Any, Optional

from interface import ServiceContext


def load_analysis_overview(
    ctx: ServiceContext,
    *,
    baseline_method: str = "speculative",
    seeds: Optional[list[int]] = None,
    cold_only: Optional[bool] = None,
) -> dict[str, Any]:
    """Run read-only comparative, diversity, novelty, and ablation analyses."""
    report = ctx.analysis_manager.run_full_report(
        seeds=seeds,
        cold_only=cold_only,
        baseline_method=baseline_method,
    )
    cohorts = ctx.analysis_manager.compare_cohorts(
        cohort_fields=["generation_method"],
        baseline_cohort=baseline_method,
        seeds=seeds,
        cold_only=cold_only,
    )
    return {
        "full_report": report,
        "cohorts": cohorts,
    }


def render(ctx: ServiceContext) -> None:
    """Render the Streamlit Comparative Analysis page."""
    import streamlit as st

    st.header("Comparative & Statistical Analysis")

    baseline_method = st.selectbox(
        "Baseline cohort",
        ["speculative", "evidence_based", "genetic"],
        key="analysis_baseline",
    )

    data = load_analysis_overview(ctx, baseline_method=baseline_method)
    report = data["full_report"]
    cohorts = data["cohorts"]

    diversity = report.get("diversity") or {}
    novelty = report.get("novelty") or {}
    evolution = report.get("evolution") or {}

    m1, m2, m3 = st.columns(3)
    m1.metric("Analyzed Parameter Sets", diversity.get("total_record_count") or 0)
    m2.metric("Novelty Scored", novelty.get("total_scored_records") or 0)
    m3.metric("Evolution Runs", (evolution.get("aggregate") or {}).get("run_count") or 0)

    cohort_map = cohorts.get("cohorts") or {}
    if cohort_map:
        st.subheader("Cohort Summary")
        summary_rows = [
            {
                "cohort": cname,
                "parameter_sets": cinfo.get("record_count", 0),
                "experiments": cinfo.get("experiment_count", 0),
                "scenarios": (cinfo.get("scenarios") or {}).get("scenario_count", 0),
            }
            for cname, cinfo in sorted(cohort_map.items())
        ]
        st.dataframe(summary_rows, use_container_width=True)

    comparisons = cohorts.get("comparisons_vs_baseline") or {}
    if comparisons:
        st.subheader(f"Numeric Parameter Deltas vs. {baseline_method}")
        for comp_name, comp_data in comparisons.items():
            num_deltas = ((comp_data.get("parameter_deltas") or {}).get("numeric_deltas") or {})
            if not num_deltas:
                continue
            with st.expander(comp_name, expanded=True):
                delta_rows = [
                    {
                        "parameter": param_name,
                        "baseline": vals.get("baseline"),
                        "target": vals.get("target"),
                        "delta": vals.get("delta"),
                        "rel_change": vals.get("rel_change"),
                    }
                    for param_name, vals in sorted(num_deltas.items())
                ]
                st.dataframe(delta_rows, use_container_width=True)

    top_novelty = novelty.get("top_novel") or []
    if top_novelty:
        st.subheader("Top Novel Parameter Configurations")
        st.dataframe(top_novelty[:10], use_container_width=True)
