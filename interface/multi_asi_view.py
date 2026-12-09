"""Streamlit view for OASIOS Multi-ASI Exploration, Quota Coverage, Matrix Audit & Composition."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from analysis.multi_asi_exploration import (
    EXPLORATION_LABEL,
    SAMPLING_QUOTA_LINE,
    MultiAsiComparisonError,
    build_multi_asi_exploration_data,
    compare_three_way_methods,
)
from analysis.multi_asi_helpers import (
    MULTI_ASI_FIELDS,
    compute_multi_asi_field_distributions,
    compute_strata_table,
    export_unrated_multi_asi_pairs_csv,
    update_strata_min_counts,
)
from analysis.narrative_qualitative_audit import (
    DEFAULT_AUDIT_WORDS_PATH,
    audit_narrative_against_parameters,
)
from composition.composer import plan_composition_dry_run
from interface import ServiceContext
from interface.banners import render_active_banners
from interface.safeguards import (
    assert_writable_db,
    render_security_banner,
    require_acting_person,
    require_confirmation,
)
from analysis.chart_builders import (
    build_multi_asi_audit_chart,
    build_multi_asi_rejection_chart,
)
from interface.chart_renderer import render_chart_result
from interface.ui_guides import render_page_guide
from parameter_engine.multi_asi import plan_multi_asi_run


def load_multi_asi_overview(
    ctx: ServiceContext,
    *,
    min_per_cell: int = 30,
    seed: int = 42,
    strata_path: Optional[Path | str] = None,
    matrix_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Load Multi-ASI strata coverage, matrix v2 counts, distributions, comparisons, and audits."""
    exploration = build_multi_asi_exploration_data(
        ctx, min_per_cell=min_per_cell, seed=seed
    )

    scenarios = ctx.scenarios.get_all()
    psets = ctx.parameters.get_all()
    pset_by_id = {str(p["id"]): p for p in psets if isinstance(p, dict) and p.get("id")}

    from analysis.canonical_counts import (
        get_canonical_matrix_summary,
        get_canonical_strata_counts,
    )

    strata_summary = (
        get_canonical_strata_counts(ctx)
        if strata_path is None
        else compute_strata_table(scenarios, pset_by_id, strata_path=strata_path)
    )
    matrix_summary = get_canonical_matrix_summary(matrix_path=matrix_path)
    distributions = compute_multi_asi_field_distributions(scenarios, pset_by_id)

    try:
        three_way = {
            "status": "ready",
            "report": compare_three_way_methods(
                scenarios, psets, min_per_cell=min_per_cell, seed=seed
            ),
        }
    except (MultiAsiComparisonError, ValueError) as exc:
        three_way = {
            "status": "blocked",
            "reason": str(exc),
            "counts": {
                m: sum(
                    1
                    for sc in scenarios
                    if str(sc.get("generation_method") or "").strip().lower() == m
                )
                for m in ("direct", "perturbed", "composed")
            },
        }

    by_method: dict[str, dict[str, int]] = {}
    by_cell: dict[str, dict[str, int]] = {}
    for sc in scenarios:
        if sc.get("excluded"):
            continue
        meth = str(sc.get("generation_method") or "unknown").strip().lower()
        st_val = str(sc.get("validation_status") or "").strip().lower()
        is_rej = st_val == "rejected"
        m_bucket = by_method.setdefault(meth, {"total": 0, "rejected": 0})
        m_bucket["total"] += 1
        if is_rej:
            m_bucket["rejected"] += 1
        pid = sc.get("parameter_set_id")
        pset = pset_by_id.get(str(pid), {}) if pid else {}
        params = (
            pset.get("parameters") if isinstance(pset.get("parameters"), dict) else pset
        )
        masi = params.get("multi_asi") if isinstance(params, dict) else None
        if isinstance(masi, dict) and (
            masi.get("number_of_asis") or masi.get("asi_count_regime")
        ):
            cell = str(masi.get("number_of_asis") or masi.get("asi_count_regime"))
            c_bucket = by_cell.setdefault(cell, {"total": 0, "rejected": 0})
            c_bucket["total"] += 1
            if is_rej:
                c_bucket["rejected"] += 1
    rejection_summary = {
        "by_method": [
            {
                "generation_method": k,
                "total_count": v["total"],
                "rejected_count": v["rejected"],
                "rejection_rate": (v["rejected"] / v["total"]) if v["total"] else 0.0,
            }
            for k, v in sorted(by_method.items())
        ],
        "by_cell": [
            {
                "cell": k,
                "total_count": v["total"],
                "rejected_count": v["rejected"],
                "rejection_rate": (v["rejected"] / v["total"]) if v["total"] else 0.0,
            }
            for k, v in sorted(by_cell.items())
        ],
    }

    return {
        "exploration": exploration,
        "rejection_summary": rejection_summary,
        "strata_summary": strata_summary,
        "matrix_summary": matrix_summary,
        "distributions": distributions,
        "three_way": three_way,
    }


def render(ctx: ServiceContext) -> None:
    """Render the Multi-ASI Exploration & Composition page."""
    import streamlit as st

    st.header("Multi-ASI Exploration & Parent Composition")
    is_demo = render_security_banner(ctx)
    render_page_guide("multi_asi")

    ov = load_multi_asi_overview(ctx)
    exp = ov["exploration"]
    strata_sum = ov["strata_summary"]
    mat_sum = ov["matrix_summary"]
    dists = ov["distributions"]
    three_way = ov["three_way"]

    non_example_obs = [
        int(r["observed_count"]) for r in strata_sum["rows"] if r["example"] == "no"
    ]
    render_active_banners(
        per_condition_counts=non_example_obs or [0],
        has_intervals=True,
        is_signpost_view=True,
    )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Multi-ASI Scenarios", strata_sum["total_multi_asi_scenarios"])
    c2.metric("Strata Defined", strata_sum["defined_count"])
    c3.metric("Example Strata", strata_sum["example_count"])
    c4.metric("Consistency Matrix", mat_sum["status_label"])

    t_exp, t_dist, t_quota, t_comp, t_three, t_sim, t_aud = st.tabs(
        [
            "Exploration & Matrix",
            "Distributions & Coverage",
            "Quota Editor",
            "Parent Composition (Dry-Run)",
            "Three-Way Comparison",
            "Actor Sensitivity & Alignment",
            "Narrative Audit",
        ]
    )

    with t_exp:
        st.subheader("Strata Quota Coverage")
        if strata_sum["rows"]:
            st.dataframe(strata_sum["rows"], width="stretch")
        else:
            st.info("No Multi-ASI strata configured.")

        st.subheader("Consistency Matrix v2 Status")
        mc = mat_sum["counts"]
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Consistent Pairs", mc["consistent"])
        m2.metric("Conditional Pairs", mc["conditional"])
        m3.metric("Inconsistent Pairs", mc["inconsistent"])
        m4.metric("Unrated Pairs", mc["unrated"])

        unrated_n = len(mat_sum["unrated_multi_asi_pairs"])
        if unrated_n > 0:
            st.warning(
                f"{unrated_n} unrated pair(s) involving multi_asi fields remain in "
                "config/consistency_matrix_v2.yaml. Download the CSV below for human rating."
            )
            st.download_button(
                "Download Unrated Multi-ASI Pairs (CSV)",
                data=export_unrated_multi_asi_pairs_csv(),
                file_name="unrated_multi_asi_pairs.csv",
                mime="text/csv",
                key="masi_unrated_csv_btn",
            )
        else:
            st.success("All multi_asi pairs in consistency_matrix_v2.yaml are rated.")

        st.subheader("Cell Comparison (`one` vs `two_to_three` vs `many`)")
        cell_comp = exp.get("comparison") or {}
        comp_status = str(cell_comp.get("status") or "blocked")
        comp_reason = str(
            cell_comp.get("reason")
            or exp.get("comparison_error")
            or ("Ready" if comp_status == "ready" else "Cell comparison blocked.")
        )
        comp_table = [
            {
                "status": comp_status,
                "reason": comp_reason,
                "epistemic_label": str(exp.get("epistemic_label") or EXPLORATION_LABEL),
                "sampling_note": str(exp.get("sampling_note") or SAMPLING_QUOTA_LINE),
            }
        ]
        st.dataframe(comp_table, width="stretch")
        if comp_status == "ready" and cell_comp.get("cells"):
            st.dataframe(cell_comp["cells"], width="stretch")

        st.subheader("Stratified Run Planner (Dry-Run)")
        p_c1, p_c2 = st.columns(2)
        with p_c1:
            plan_count = int(
                st.number_input(
                    "Planned scenario count",
                    min_value=1,
                    max_value=200,
                    value=12,
                    key="masi_plan_count",
                )
            )
        with p_c2:
            plan_seed = int(
                st.number_input(
                    "Base random seed",
                    min_value=0,
                    max_value=100000,
                    value=42,
                    key="masi_plan_seed",
                )
            )
        if st.button("Preview Stratified Plan (Dry-Run)", key="masi_plan_btn"):
            plan = plan_multi_asi_run(count=plan_count, seed=plan_seed)
            st.json(plan)

    with t_dist:
        st.subheader(f"Multi-ASI Field Distributions (n={dists['n']})")
        st.caption(
            "Counts include only scenarios that carry an explicit multi_asi block; "
            "legacy scenarios without the block are not counted."
        )
        if dists["n"] == 0:
            st.info("No scenarios with a multi_asi block recorded yet.")
        else:
            for field in MULTI_ASI_FIELDS:
                f_rows = dists["fields"].get(field) or []
                st.markdown(f"**{field}** (n={dists['n']})")
                if f_rows:
                    st.bar_chart({r["value"]: r["count"] for r in f_rows})

        st.subheader("Strata Cell Coverage vs. Minimum Count")
        if strata_sum["rows"]:
            cov_chart = {
                r["stratum_id"]: {
                    "observed_count": r["observed_count"],
                    "min_count": r["min_count"],
                }
                for r in strata_sum["rows"]
            }
            st.bar_chart(cov_chart)
        else:
            st.info("No strata defined.")

    with t_quota:
        st.subheader("Strata Quota Editor (`config/multi_asi_strata.yaml`)")
        st.caption(
            "Adjust min_count per stratum without adding emphasis weights. "
            "Confirmatory comparisons require min_count >= 30."
        )
        new_quotas: dict[str, int] = {}
        for r in strata_sum["rows"]:
            sid = str(r["stratum_id"])
            val = int(
                st.number_input(
                    f"{sid} (example={r['example']})",
                    min_value=0,
                    max_value=500,
                    value=int(r["min_count"]),
                    step=1,
                    key=f"masi_quota_{sid}",
                )
            )
            new_quotas[sid] = val
            if r["example"] == "no" and val < 30:
                st.warning(
                    f"'{sid}' has min_count={val} (< 30): not enough for a comparison."
                )

        q_editor = st.text_input(
            "Editor's name (required)", value="", key="masi_quota_editor"
        )
        q_confirm = st.checkbox(
            "Confirm: write updated min_count values to config/multi_asi_strata.yaml",
            key="masi_quota_confirm",
        )
        if st.button("Save Strata Quotas", key="masi_quota_save_btn", disabled=is_demo):
            try:
                assert_writable_db(ctx.db_path)
                require_acting_person(q_editor, "saving strata quotas")
                require_confirmation(q_confirm, "saving strata quotas")
                res = update_strata_min_counts(
                    new_quotas, editor_name=q_editor, confirmed=q_confirm
                )
                for w in res["warnings"]:
                    st.warning(w)
                st.success(f"Saved strata quotas (edited by {res['editor']}).")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    with t_comp:
        st.subheader("Parent Composition Planner (Read-Only Dry-Run)")
        st.caption(
            "Selects compatible single-ASI parent scenarios and previews composed Multi-ASI "
            "parameter profiles without writing to the database."
        )
        cc1, cc2, cc3 = st.columns(3)
        with cc1:
            arity = int(
                st.selectbox("Parent arity", [2, 3], index=0, key="masi_comp_arity")
            )
        with cc2:
            limit = int(
                st.number_input(
                    "Max parent groups",
                    min_value=1,
                    max_value=50,
                    value=5,
                    key="masi_comp_limit",
                )
            )
        with cc3:
            comp_seed = int(
                st.number_input(
                    "Composition seed",
                    min_value=0,
                    max_value=100000,
                    value=42,
                    key="masi_comp_seed",
                )
            )
        comp_digest = st.text_input(
            "Pinned model digest (required)",
            value="",
            placeholder="e.g., sha256:...",
            help="Pinned Ollama model digest (cannot be empty or 'latest').",
            key="masi_comp_digest",
        )
        if st.button("Preview Composition Plan (Dry-Run)", key="masi_comp_btn"):
            try:
                plan = plan_composition_dry_run(
                    ctx.db_path,
                    model_digest=comp_digest.strip() or None,
                    arity=arity,
                    limit=limit,
                    seed=comp_seed,
                )
                st.json(plan)
            except Exception as exc:
                st.error(str(exc))

    with t_three:
        st.subheader(
            "Three-Way Method Comparison (`direct` vs `perturbed` vs `composed`)"
        )
        if three_way["status"] == "blocked":
            st.warning(three_way["reason"])
            st.dataframe(
                [
                    {"method": k, "scenario_count": v}
                    for k, v in (three_way.get("counts") or {}).items()
                ],
                width="stretch",
            )
        else:
            st.json(three_way["report"])

    with t_sim:
        st.subheader("Actor-Count Sensitivity & Archetype Alignment")
        actor_sens = exp.get("simulation_actor_sensitivity") or []
        if actor_sens:
            st.dataframe(actor_sens, width="stretch")
        else:
            st.info("No actor-count sensitivity rows available.")

        alignment = exp.get("signpost_alignment") or {}
        if alignment.get("archetypes"):
            st.dataframe(alignment["archetypes"], width="stretch")
        else:
            st.info("No active discriminating signpost alignment data.")

    with t_aud:
        rej_chart = build_multi_asi_rejection_chart(
            ov.get("rejection_summary") or {},
            {"scope": "all scenarios"},
        )
        render_chart_result(st, rej_chart, key="masi_rejection_chart")
        st.subheader("Narrative Diagnostic Audit (Read-Only Tool Diagnostics)")
        st.caption(
            f"Checks snake_case leaks, raw quoted parameter numbers, checklist paragraphs, "
            f"numeric-vs-qualitative band mismatches, ungrounded real countries/orgs, "
            f"reused invented system names, and entity-count mismatches using "
            f"`{DEFAULT_AUDIT_WORDS_PATH.relative_to(DEFAULT_AUDIT_WORDS_PATH.parents[1])}`."
        )
        if st.button("Run Qualitative Narrative Audit", key="masi_qual_audit_btn"):
            scenarios = ctx.scenarios.get_all()
            psets = ctx.parameters.get_all()
            pset_by_id = {
                str(p["id"]): p for p in psets if isinstance(p, dict) and p.get("id")
            }
            qual = audit_narrative_against_parameters(scenarios, pset_by_id)
            st.caption(qual["tool_diagnostic_label"])
            q1, q2, q3 = st.columns(3)
            q1.metric("Scenarios Checked", qual["total_scenarios_checked"])
            q2.metric("Findings", qual["findings_count"])
            q3.metric("Consistent Scenarios", qual["consistent_scenario_count"])
            aud_chart = build_multi_asi_audit_chart(qual, {"scope": "all scenarios"})
            render_chart_result(st, aud_chart, key="masi_audit_chart")
            if qual.get("counts_by_detector"):
                st.markdown("**Counts by Detector**")
                st.dataframe(
                    [
                        {"detector": k, "count": v}
                        for k, v in sorted(qual["counts_by_detector"].items())
                    ],
                    width="stretch",
                )
            d1, d2 = st.columns(2)
            with d1:
                st.markdown("**Counts by Method**")
                st.json(qual.get("counts_by_method") or {})
            with d2:
                st.markdown("**Counts by Multi-ASI Cell**")
                st.json(qual.get("counts_by_cell") or {})
            if qual.get("reused_system_names"):
                st.markdown("**Reused Invented System Names**")
                st.dataframe(qual["reused_system_names"], width="stretch")
            if qual["findings"]:
                st.markdown("**Detailed Findings**")
                st.dataframe(qual["findings"], width="stretch")
            else:
                st.success("No narrative diagnostic findings detected.")

        st.subheader("Multi-ASI Cardinality Audit")
        from tools.audit_multi_asi import run_multi_asi_audit
        from tools.evaluate_multi_asi_audit import evaluate_multi_asi_labels

        if st.button("Run Multi-ASI Narrative Audit", key="masi_audit_btn"):
            try:
                aud_res = run_multi_asi_audit(db_path=ctx.db_path)
                st.json(aud_res)
            except Exception as exc:
                st.error(str(exc))

        sample_csv = Path("data/multi_asi_label_sample.csv")
        if sample_csv.exists() and st.button(
            "Evaluate Human Label Sample", key="masi_eval_lbl_btn"
        ):
            try:
                st.json(evaluate_multi_asi_labels(sample_csv))
            except Exception as exc:
                st.error(str(exc))
