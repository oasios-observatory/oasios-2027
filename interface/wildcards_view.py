"""Streamlit view for OASIOS Wild-Card Stress Testing & Archetype Robustness."""

from __future__ import annotations

from typing import Any

from analysis.chart_builders import build_stress_test_coherence_shell
from analysis.wildcard_stress import compute_robustness_profile
from interface import ServiceContext
from interface.chart_renderer import render_chart_result
from interface.ui_guides import render_page_guide
from parameter_engine.consistency_matrix import (
    EXAMPLE_MATRIX_LABEL,
    is_example_matrix_version,
)


def load_wildcards_overview(ctx: ServiceContext) -> dict[str, Any]:
    """Load latest wild-card stress-test runs and per-archetype robustness profile."""
    if not hasattr(ctx, "wildcards") or ctx.wildcards is None:
        return {
            "runs": [],
            "robustness_profile": [],
            "matrix_versions": [],
            "uses_example_matrix": False,
        }
    runs = ctx.wildcards.list_wildcard_runs(limit=500)
    if not runs:
        return {
            "runs": [],
            "robustness_profile": [],
            "matrix_versions": [],
            "uses_example_matrix": False,
        }
    latest_run_id = runs[0]["run_id"]
    latest_runs = [r for r in runs if r["run_id"] == latest_run_id]
    profile = compute_robustness_profile(latest_runs)
    matrix_versions = sorted(
        {
            str(r.get("matrix_version") or "").strip()
            for r in latest_runs
            if str(r.get("matrix_version") or "").strip()
        }
    )
    uses_example_matrix = any(is_example_matrix_version(v) for v in matrix_versions)
    created_at = str(latest_runs[0].get("created_at") or "")
    return {
        "run_id": latest_run_id,
        "created_at": created_at,
        "archetype_count": len(profile),
        "runs": latest_runs,
        "robustness_profile": profile,
        "matrix_versions": matrix_versions,
        "uses_example_matrix": uses_example_matrix,
    }


def render(ctx: ServiceContext) -> None:
    """Render the Stress Test of Assumptions page."""
    import streamlit as st

    st.header("Stress Test of Assumptions (Wild-Card Perturbations)")
    render_page_guide("wildcards")
    st.caption(
        "Applies documented perturbations to existing scenarios and checks coherence under the consistency matrix "
        "and parameter validator. No narratives are generated and no perturbations are invented automatically."
    )

    from interface.safeguards import (
        assert_writable_db,
        is_demo_db,
        require_acting_person,
        require_confirmation,
    )

    wc_actor = st.text_input(
        "Acting person's name (required)", value="", key="wc_actor"
    )
    wc_confirm = st.checkbox(
        "Confirm: run and persist wild-card stress test", key="wc_confirm"
    )
    if st.button(
        "Run Wild-Card Stress Test", key="wc_run_btn", disabled=is_demo_db(ctx.db_path)
    ):
        try:
            assert_writable_db(ctx.db_path)
            require_acting_person(wc_actor, "running wild-card stress test")
            require_confirmation(wc_confirm, "running wild-card stress test")
        except Exception as exc:
            st.error(str(exc))
            return
        from analysis.wildcard_stress import run_wildcard_stress_test

        res = run_wildcard_stress_test(ctx, persist=True)
        st.success(
            f"Completed stress test run {res['run_id'][:8]} ({res.get('n_runs', len(res.get('runs') or []))} evaluations)."
        )
        st.rerun()

    ov = load_wildcards_overview(ctx)
    if ov.get("uses_example_matrix"):
        st.warning(
            f"Matrix version {', '.join(ov.get('matrix_versions') or [])}: {EXAMPLE_MATRIX_LABEL}."
        )
    wc_chart = build_stress_test_coherence_shell(
        {"runs": ov["runs"]},
        {"scope": "stress test perturbations"},
    )
    render_chart_result(st, wc_chart, key="wc_coherence_shell")
    if not ov["runs"]:
        st.info(
            "No wild-card stress tests recorded yet. Run `python main.py wildcards run`."
        )
        return

    st.subheader("Archetype Robustness Profile")
    st.dataframe(ov["robustness_profile"], width="stretch")

    st.subheader("Perturbation Run Outcomes")
    rows = [
        {
            "wildcard_id": r["wildcard_id"],
            "archetype_id": r["archetype_id"],
            "scenario_id": str(r.get("scenario_id") or "")[:8],
            "coherence_status": r["coherence_status"],
            "broken_pairs": "; ".join(
                f"{b['pair']}: {b['reason']}" for b in (r.get("broken_pairs") or [])
            ),
        }
        for r in ov["runs"]
    ]
    st.dataframe(rows, width="stretch")
