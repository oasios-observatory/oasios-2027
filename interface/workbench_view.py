"""Guided Streamlit view for OASIOS Time-Series Workbench & Practice Mode."""

from __future__ import annotations

import csv
import io
import tempfile
from typing import Any

from analysis.timeseries_workbench import (
    audit_series,
    generate_practice_series,
    load_recipes_config,
    recipe_change_points,
    recipe_decomposition,
    recipe_forecast_baselines,
    recipe_growth_curve_comparison,
    recipe_growth_doubling,
    recipe_lagged_association,
)
from interface import ServiceContext
from interface.safeguards import (
    assert_writable_db,
    render_security_banner,
    require_acting_person,
    require_confirmation,
)
from interface.ui_guides import render_page_guide
from signal_intelligence.timeseries_backfill import (
    BACKFILL_SOURCE_FETCHERS,
    backfill_historical_series,
)


def load_workbench_overview(ctx: ServiceContext) -> dict[str, Any]:
    """Load series definitions, plans, runs, and forecast baselines from WorkbenchRepository."""
    if not hasattr(ctx, "workbench") or ctx.workbench is None:
        return {"series": [], "plans": [], "runs": [], "baselines": []}
    return {
        "series": ctx.workbench.list_series_definitions(),
        "plans": ctx.workbench.list_plans(),
        "runs": ctx.workbench.list_runs(),
        "baselines": ctx.workbench.list_forecast_baselines(),
    }


def _runs_to_csv(runs: list[dict[str, Any]]) -> str:
    if not runs:
        return ""
    buf = io.StringIO()
    fields = [
        "id",
        "series_id",
        "recipe",
        "planned_status",
        "plan_hash",
        "mode",
        "adequacy_status",
        "n",
        "created_by",
        "created_at",
    ]
    writer = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for r in runs:
        writer.writerow(r)
    return buf.getvalue()


def render(ctx: ServiceContext) -> None:
    """Render the Time-Series Workbench page."""
    import streamlit as st

    st.header("Time-Series Workbench")
    is_demo = render_security_banner(ctx)
    render_page_guide("workbench")
    st.caption(
        "Guided workflow: define/version a series, audit data quality, pre-register an analysis plan, "
        "run a recipe with null comparison, and inspect caveats. "
        "All outputs carry retrospective/real-time mode, adequacy, n, 'conditional on the model structure', and 'association, not causation'."
    )

    if not hasattr(ctx, "workbench") or ctx.workbench is None:
        st.error("WorkbenchRepository is not initialized.")
        return

    ov = load_workbench_overview(ctx)
    recipes_cfg = load_recipes_config()

    t_wb, t_prac = st.tabs(["Guided Workbench", "Practice Mode (Synthetic)"])

    with t_wb:
        with st.expander(
            "1. Define New Series or Version (Immutable)",
            expanded=not bool(ov["series"]),
        ):
            s_name = st.text_input("Series name", key="wb_s_name")
            c1, c2, c3 = st.columns(3)
            with c1:
                s_type = st.selectbox(
                    "Source type",
                    ["signal_query", "indicator", "derived"],
                    key="wb_s_type",
                )
                s_freq = st.selectbox(
                    "Frequency",
                    ["monthly", "weekly", "daily", "quarterly", "annual"],
                    key="wb_s_freq",
                )
            with c2:
                s_ref = st.text_input(
                    "Source reference (e.g., arxiv, openalex, indicator_id)",
                    value="arxiv",
                    key="wb_s_ref",
                )
                s_basis = st.selectbox(
                    "Time basis",
                    ["publication_date", "event_date", "collected_at"],
                    key="wb_s_basis",
                )
            with c3:
                s_mode = st.selectbox(
                    "Mode", ["retrospective", "real_time"], key="wb_s_mode"
                )
                s_trans = st.selectbox(
                    "Transformation",
                    ["none", "log", "share_of_source"],
                    key="wb_s_trans",
                )
            s_query = st.text_input(
                "Query text (for signal_query)", value="", key="wb_s_query"
            )
            s_actor = st.text_input(
                "Created by (human author)", value="", key="wb_s_actor"
            )
            s_confirm = st.checkbox(
                "Confirm: create immutable series_definition", key="wb_s_confirm"
            )
            if st.button(
                "Create Series Definition", key="wb_s_create_btn", disabled=is_demo
            ):
                try:
                    assert_writable_db(ctx.db_path)
                    actor = require_acting_person(
                        s_actor, "creating a series definition"
                    )
                    require_confirmation(s_confirm, "creating a series definition")
                    created = ctx.workbench.create_series_definition(
                        name=s_name,
                        source_type=s_type,
                        source_reference=s_ref,
                        query_text=s_query or None,
                        frequency=s_freq,
                        transformation=s_trans,
                        time_basis=s_basis,
                        mode=s_mode,
                        created_by=actor,
                    )
                    st.success(
                        f"Created {created['name']} v{created['version']} (hash={created['definition_hash']})."
                    )
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

        series_list = ov["series"]
        if not series_list:
            st.info("No series definitions yet. Create one above or try Practice Mode.")
        else:
            s_map = {
                f"{s['name']} v{s['version']} ({s['mode']}, {s['frequency']})": s
                for s in series_list
            }
            sel_label = st.selectbox(
                "Select Series", list(s_map.keys()), key="wb_sel_series"
            )
            sel_series = s_map[sel_label]
            sid = str(sel_series["id"])

            with st.expander(
                "Historical Aggregate Backfill (Reviewed Sources Only)", expanded=False
            ):
                b_src = st.selectbox(
                    "Backfill source", sorted(BACKFILL_SOURCE_FETCHERS), key="wb_bf_src"
                )
                b_q = st.text_input(
                    "Query",
                    value=str(sel_series.get("query_text") or ""),
                    key="wb_bf_q",
                )
                bc1, bc2 = st.columns(2)
                with bc1:
                    b_start = st.text_input(
                        "Start month (YYYY-MM)", value="2025-01", key="wb_bf_start"
                    )
                with bc2:
                    b_end = st.text_input(
                        "End month (YYYY-MM)", value="2025-12", key="wb_bf_end"
                    )
                b_confirm = st.checkbox(
                    "Confirm: fetch & store retrospective backfill observations",
                    key="wb_bf_confirm",
                )
                if st.button(
                    "Run Historical Backfill", key="wb_bf_btn", disabled=is_demo
                ):
                    try:
                        assert_writable_db(ctx.db_path)
                        require_confirmation(b_confirm, "running historical backfill")
                        obs = backfill_historical_series(
                            source_id=b_src,
                            query=b_q,
                            start_month=b_start,
                            end_month=b_end,
                        )
                        res = ctx.workbench.append_observations(sid, obs)
                        st.success(
                            f"Backfilled {res['inserted']} observations ({res['skipped']} duplicates skipped)."
                        )
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

            obs = ctx.workbench.get_observations(sid)
            audit = audit_series(obs, frequency=str(sel_series["frequency"]))
            st.subheader("2. Data Audit Panel")
            st.info(audit["summary"])
            a1, a2, a3, a4 = st.columns(4)
            a1.metric("Length (n)", audit["n"])
            a2.metric("Adequacy", audit["adequacy_status"])
            a3.metric(
                "MDC", audit["mdc_value"] if audit["mdc_value"] is not None else "n/a"
            )
            a4.metric("Retrospective Share", f"{audit['retrospective_share']:.0%}")
            if audit["caution_flags"]:
                st.warning(
                    f"Structural caution flags: {', '.join(audit['caution_flags'])}"
                )

            st.subheader("3. Analysis Plan & 4. Recipe Execution")
            rec_names = list(recipes_cfg.keys())
            sel_rec = st.selectbox("Choose Recipe", rec_names, key="wb_sel_rec")
            rec_meta = recipes_cfg.get(sel_rec) or {}
            if rec_meta.get("assumptions"):
                st.caption(
                    "Assumptions: "
                    + " | ".join(str(x) for x in rec_meta["assumptions"])
                )

            with st.expander(
                "Save Pre-Registered Analysis Plan (Optional)", expanded=False
            ):
                p_q = st.text_input("Research question", key="wb_p_q")
                p_cut = st.text_input(
                    "Cut-off date (YYYY-MM-DD, optional)", value="", key="wb_p_cut"
                )
                p_null = st.text_input(
                    "No-effect criterion",
                    value="p_adjusted > 0.05 or effect within null",
                    key="wb_p_null",
                )
                p_actor = st.text_input("Plan author", value="", key="wb_p_actor")
                if st.button("Save Plan", key="wb_p_save_btn", disabled=is_demo):
                    try:
                        assert_writable_db(ctx.db_path)
                        plan = ctx.workbench.create_plan(
                            question=p_q,
                            series_id=sid,
                            recipe=sel_rec,
                            cutoff_date=p_cut.strip() or None,
                            no_effect_criterion=p_null,
                            created_by=p_actor or "human",
                        )
                        st.success(f"Saved plan (plan_hash={plan['plan_hash']}).")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

            plans = [
                p
                for p in ov["plans"]
                if p["series_id"] == sid and p["recipe"] == sel_rec
            ]
            plan_opts = {"(None — exploratory, unplanned)": None}
            for p in plans:
                plan_opts[f"{p['question'][:50]} [hash={p['plan_hash']}]"] = p
            sel_plan_lbl = st.selectbox(
                "Attach Analysis Plan", list(plan_opts.keys()), key="wb_sel_plan"
            )
            sel_plan = plan_opts[sel_plan_lbl]

            cutoff_in = st.text_input(
                "Cut-off date (for growth_curve_comparison, YYYY-MM-DD)",
                value=(sel_plan.get("cutoff_date") or "") if sel_plan else "",
                key="wb_run_cut",
            )
            run_actor = st.text_input("Run author", value="", key="wb_run_actor")
            if st.button("Run & Save Recipe", key="wb_run_btn", disabled=is_demo):
                try:
                    p_status = "planned" if sel_plan else "exploratory, unplanned"
                    p_hash = sel_plan["plan_hash"] if sel_plan else None
                    if sel_rec == "growth_doubling":
                        res = recipe_growth_doubling(
                            obs,
                            frequency=sel_series["frequency"],
                            planned_status=p_status,
                            plan_hash=p_hash,
                        )
                    elif sel_rec == "change_points":
                        res = recipe_change_points(
                            obs,
                            frequency=sel_series["frequency"],
                            planned_status=p_status,
                            plan_hash=p_hash,
                        )
                    elif sel_rec == "growth_curve_comparison":
                        res = recipe_growth_curve_comparison(
                            obs,
                            frequency=sel_series["frequency"],
                            cutoff_date=cutoff_in.strip() or None,
                            planned_status=p_status,
                            plan_hash=p_hash,
                        )
                    elif sel_rec == "forecast_baselines":
                        res = recipe_forecast_baselines(
                            obs,
                            frequency=sel_series["frequency"],
                            planned_status=p_status,
                            plan_hash=p_hash,
                        )
                    elif sel_rec == "decomposition":
                        res = recipe_decomposition(
                            obs,
                            frequency=sel_series["frequency"],
                            planned_status=p_status,
                            plan_hash=p_hash,
                        )
                    else:
                        res = recipe_lagged_association(
                            obs, obs, planned_status=p_status, plan_hash=p_hash
                        )

                    assert_writable_db(ctx.db_path)
                    saved = ctx.workbench.record_run(
                        series_id=sid,
                        recipe=sel_rec,
                        result=res,
                        created_by=run_actor.strip() or "human",
                        plan_id=sel_plan["id"] if sel_plan else None,
                        plan_hash=p_hash,
                    )
                    if sel_rec == "forecast_baselines" and res.get("status") == "ok":
                        ctx.workbench.record_forecast_baselines(
                            series_id=sid,
                            baselines=res.get("baselines") or [],
                            workbench_run_id=saved["id"],
                        )
                    st.json(res)
                except Exception as exc:
                    st.error(str(exc))

            series_runs = [r for r in ov["runs"] if r["series_id"] == sid]
            if series_runs:
                st.subheader("Saved Analysis Runs")
                st.dataframe(series_runs, width="stretch")
                st.download_button(
                    "Export Runs CSV",
                    data=_runs_to_csv(series_runs),
                    file_name=f"workbench_{sid[:8]}.csv",
                    mime="text/csv",
                    key="wb_dl_csv",
                )
                if st.button("Export Workbench PDF Section", key="wb_pdf_btn"):
                    from analysis.pdf_report import generate_pdf_report

                    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
                        pdf_p = generate_pdf_report(
                            tf.name, ctx=ctx, sections=["workbench"], allow_dirty=True
                        )
                        st.download_button(
                            "Download Workbench PDF",
                            data=open(pdf_p, "rb").read(),
                            file_name="oasios_workbench_section.pdf",
                            mime="application/pdf",
                            key="wb_dl_pdf",
                        )

    with t_prac:
        st.subheader("Practice Mode (SYNTHETIC DATA — NEVER STORED WITH REAL RESULTS)")
        p_kind = st.selectbox(
            "Synthetic pattern",
            ["exponential", "change_point", "saturation", "lag", "pure_noise"],
            key="wb_prac_kind",
        )
        p_seed = int(st.number_input("Seed", min_value=0, value=42, key="wb_prac_seed"))
        p_rec = st.selectbox(
            "Recipe to test", list(recipes_cfg.keys()), key="wb_prac_rec"
        )
        if st.button("Run Practice Recipe", key="wb_prac_btn"):
            syn = generate_practice_series(p_kind, n=36, seed=p_seed)
            s_obs = syn["observations"]
            if p_rec == "growth_doubling":
                out = recipe_growth_doubling(s_obs)
            elif p_rec == "change_points":
                out = recipe_change_points(s_obs)
            elif p_rec == "growth_curve_comparison":
                out = recipe_growth_curve_comparison(s_obs)
            elif p_rec == "lagged_association":
                eff = syn.get("effect_observations") or s_obs
                out = recipe_lagged_association(s_obs, eff)
            elif p_rec == "forecast_baselines":
                out = recipe_forecast_baselines(s_obs)
            else:
                out = recipe_decomposition(s_obs)
            st.json(
                {
                    "SYNTHETIC_PRACTICE_ONLY": True,
                    "planted_truth": syn["planted"],
                    "output": out,
                }
            )
