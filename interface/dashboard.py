"""Main Streamlit dashboard and multi-view entry point for OASIOS."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if "interface" in sys.modules:
    _mod_file = getattr(sys.modules["interface"], "__file__", "") or ""
    if _mod_file and str(PROJECT_ROOT) not in str(Path(_mod_file).resolve()):
        del sys.modules["interface"]

from analysis.chart_builders import build_collection_coverage_heatmap
from core.resource_manager import ResourceManager
from core.version import APP_VERSION
from interface import (
    ServiceContext,
    analysis_view,
    backtesting_view,
    claims_view,
    consistency_view,
    elicitation_view,
    evolution_view,
    experiment_view,
    governance_view,
    help_view,
    hypotheses_view,
    indicators_view,
    knowledge_graph_view,
    multi_asi_view,
    open_services,
    scenario_view,
    setup_view,
    signal_view,
    signposts_view,
    simulation_view,
    trends_view,
    triggers_view,
    wildcards_view,
    workbench_view,
)
from interface.chart_renderer import render_chart_result
from interface.docs_helper import render_term_help
from interface.safeguards import LOCAL_ONLY_NOTICE, render_security_banner
from interface.ui_guides import render_page_guide


def _canonical_dashboard_counts(ctx: ServiceContext) -> dict[str, int]:
    from analysis.canonical_counts import (
        get_canonical_scenario_counts,
        get_canonical_signal_counts,
    )

    sc = get_canonical_scenario_counts(ctx)
    sig = get_canonical_signal_counts(ctx, reviewed_only=True)
    return {
        "experiments": ctx.experiments.count(),
        "parameter_sets": ctx.parameters.count(),
        "scenarios_total": sc["total"],
        "scenarios_validated": sc["well_formed"],
        "scenarios_rejected": sc["rejected"],
        "signals": sig["total"],
        "signals_all_corpus": sig["all_corpus_total"],
        "corroborated_groups": sig["corroborated_groups"],
        "evolution_generations": ctx.evolution.count_generations(),
        "evolution_individuals": ctx.evolution.count_individuals(),
    }


def load_dashboard_overview(ctx: ServiceContext) -> dict[str, Any]:
    """Collect high-level system counts and recent experiments."""
    experiments = ctx.experiments.get_all()
    recent = sorted(
        experiments,
        key=lambda e: str(e.get("created_at") or ""),
        reverse=True,
    )[:10]

    snap = ResourceManager().snapshot("dashboard")
    return {
        "db_path": str(ctx.db_path),
        "model": ctx.config.get("ollama.model", "Gemma3:4b"),
        "resource_telemetry": {
            "process_rss_mb": snap.process_rss_mb,
            "system_available_mb": snap.system_available_mb,
            "load_avg_1m": snap.load_avg_1m,
        },
        "counts": _canonical_dashboard_counts(ctx),
        "recent_experiments": [
            {
                "id": str(e["id"]),
                "name": e.get("name"),
                "generation_method": e.get("generation_method"),
                "status": e.get("status"),
                "random_seed": e.get("random_seed"),
                "created_at": e.get("created_at"),
            }
            for e in recent
        ],
        "tool_health": {
            "recent_runs": (
                ctx.collection.get_collection_runs(limit=10)
                if hasattr(ctx, "collection") and ctx.collection is not None
                else []
            ),
            "weekly_coverage": (
                ctx.collection.get_weekly_coverage(weeks=8)
                if hasattr(ctx, "collection") and ctx.collection is not None
                else []
            ),
            "open_alerts": (
                ctx.collection.get_alerts(status="open")
                if hasattr(ctx, "collection") and ctx.collection is not None
                else []
            ),
        },
    }


def render_overview(ctx: ServiceContext) -> None:
    """Render the system overview section."""
    import streamlit as st

    st.header("OASIOS Observatory Overview")
    render_security_banner(ctx)
    render_page_guide("overview")
    render_term_help("Well-formed")
    st.markdown(
        "The **Open Artificial Superintelligence Ontologies and Scenarios Observatory (OASIOS)** "
        "is a modular, experiment-driven research platform for exploring alternative trajectories of "
        "Artificial Superintelligence (ASI). Rather than acting as a predictive forecasting engine, "
        "OASIOS systematically maps the possibility space across technological, economic, geopolitical, "
        "governance, and alignment dimensions using local LLM inference (`Gemma3:4b` via Ollama) "
        "under reproducible CPU-only execution.\n\n"
        "Scenarios are generated from well-formed structured parameter configurations produced through "
        "three complementary pathways—**Speculative** (randomized sampling), **Evidence-Based** "
        "(shaped by collected weak signals with end-to-end provenance), and **Genetic** "
        "(multi-generation evolutionary search)—and must pass structural, semantic, and consistency "
        "validation before entering the well-formed collection."
    )
    overview = load_dashboard_overview(ctx)
    counts = overview["counts"]

    st.caption(
        f"Database: `{overview['db_path']}` | Default Model: `{overview['model']}`"
    )
    b1, b2 = st.columns(2)
    with b1:
        if st.button("Refresh Overview", key="dash_refresh_btn"):
            st.rerun()
    with b2:
        if st.button("Check Health", key="dash_health_btn"):
            from core.health import check_system_health

            st.json(check_system_health(str(ctx.db_path), check_ollama=True))

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Experiments", counts["experiments"])
    c2.metric("Well-Formed Scenarios", counts["scenarios_validated"])
    c3.metric("Signals", counts["signals"])
    c4.metric("Evolution Generations", counts["evolution_generations"])

    telem = overview.get("resource_telemetry") or {}
    r1, r2, r3 = st.columns(3)
    r1.metric("Process RSS (MB)", f"{telem.get('process_rss_mb', 0.0):.1f}")
    avail_mb = telem.get("system_available_mb")
    r2.metric(
        "System Available RAM (MB)",
        f"{avail_mb:.1f}" if avail_mb is not None else "n/a",
    )
    load_1m = telem.get("load_avg_1m")
    r3.metric("CPU Load (1m)", f"{load_1m:.2f}" if load_1m is not None else "n/a")

    st.subheader("Recent Experiments")
    if overview["recent_experiments"]:
        st.dataframe(overview["recent_experiments"], width="stretch")
    else:
        st.info("No experiments recorded yet.")

    st.subheader("Tool Health: Collection Coverage & Open Alerts")
    st.caption(
        "Operational collection diagnostics (kept separate from world signal indicators): "
        "weekly items by source and open collection alerts."
    )
    tool_health = overview.get("tool_health") or {}
    cov_chart = build_collection_coverage_heatmap(
        tool_health, {"scope": "reviewed-only"}
    )
    render_chart_result(st, cov_chart, key="dash_cov_heatmap")

    scenario_view.render_phase_space_explorer(
        st,
        ctx,
        key_prefix="ov_ps",
        show_report_checkbox=False,
    )
    recent_runs = tool_health.get("recent_runs") or []
    if recent_runs:
        st.caption("Recent scheduled collection runs (tool diagnostic)")
        st.dataframe(
            [
                {
                    "source_id": r.get("source_id"),
                    "started_at": r.get("started_at"),
                    "items_fetched": r.get("items_fetched"),
                    "items_kept": r.get("items_kept"),
                    "duplicates": r.get("duplicates_count"),
                    "error": r.get("error_text") or "",
                }
                for r in recent_runs
            ],
            width="stretch",
        )
    weekly_cov = tool_health.get("weekly_coverage") or []
    if weekly_cov:
        st.dataframe(weekly_cov, width="stretch")
    else:
        st.info("No scheduled collection runs recorded yet.")
    open_alerts = tool_health.get("open_alerts") or []
    if open_alerts:
        st.warning(f"{len(open_alerts)} open collection alert(s)")
        st.dataframe(open_alerts, width="stretch")
    else:
        st.success("No open collection alerts.")

    with st.expander("Scheduled Collection (OS cron / systemd)", expanded=False):
        from interface.safeguards import require_acting_person, require_confirmation
        from interface.scheduler_helper import (
            build_cron_line,
            build_systemd_units,
            get_scheduler_status,
            install_cron,
            install_systemd_timer,
            remove_cron,
            remove_systemd_timer,
        )

        repo_root = Path(__file__).resolve().parent.parent
        sched_status = get_scheduler_status()
        s_c1, s_c2 = st.columns(2)
        s_c1.metric(
            "cron entry",
            "Installed" if sched_status["cron_installed"] else "Not installed",
        )
        s_c2.metric(
            "systemd --user timer",
            (
                "Enabled"
                if sched_status["systemd_enabled"]
                else (
                    "Files present"
                    if sched_status["systemd_files_present"]
                    else "Not installed"
                )
            ),
        )

        sched_backend = st.selectbox(
            "Scheduler backend",
            ["cron", "systemd --user"],
            index=0,
            key="sched_backend",
        )
        sched_cadence = st.selectbox(
            "Cadence", ["weekly", "daily"], index=0, key="sched_cadence"
        )
        col_w, col_h, col_m = st.columns(3)
        sched_weekday = col_w.selectbox(
            "Weekday (weekly)",
            [
                "Sunday",
                "Monday",
                "Tuesday",
                "Wednesday",
                "Thursday",
                "Friday",
                "Saturday",
            ],
            index=0,
            disabled=(sched_cadence == "daily"),
            key="sched_weekday",
        )
        sched_hour = int(
            col_h.number_input(
                "Hour (0-23)", min_value=0, max_value=23, value=3, key="sched_hour"
            )
        )
        sched_minute = int(
            col_m.number_input(
                "Minute (0-59)", min_value=0, max_value=59, value=0, key="sched_minute"
            )
        )

        if sched_backend == "cron":
            st.code(
                build_cron_line(
                    repo_root=repo_root,
                    cadence=sched_cadence,
                    weekday=sched_weekday,
                    hour=sched_hour,
                    minute=sched_minute,
                ),
                language="bash",
            )
        else:
            svc_txt, tmr_txt = build_systemd_units(
                repo_root=repo_root,
                cadence=sched_cadence,
                weekday=sched_weekday,
                hour=sched_hour,
                minute=sched_minute,
            )
            st.code(
                f"# oasios-collect.service\n{svc_txt}\n# oasios-collect.timer\n{tmr_txt}",
                language="ini",
            )

        sched_actor = st.text_input(
            "Acting person's name (required to apply)",
            value="",
            key="sched_actor",
        )
        sched_apply = st.checkbox(
            "Apply changes to OS scheduler (unchecked = dry-run preview)",
            value=False,
            key="sched_apply",
        )
        sched_confirm = st.checkbox(
            "Confirm: install or remove scheduled collection job",
            value=False,
            key="sched_confirm",
        )
        b_col1, b_col2 = st.columns(2)
        if b_col1.button("Install / Update Schedule", key="sched_install_btn"):
            try:
                if sched_apply:
                    require_acting_person(
                        sched_actor, "installing scheduled collection"
                    )
                    require_confirmation(
                        sched_confirm, "installing scheduled collection"
                    )
                if sched_backend == "cron":
                    res = install_cron(
                        repo_root=repo_root,
                        cadence=sched_cadence,
                        weekday=sched_weekday,
                        hour=sched_hour,
                        minute=sched_minute,
                        dry_run=not sched_apply,
                    )
                else:
                    res = install_systemd_timer(
                        repo_root=repo_root,
                        cadence=sched_cadence,
                        weekday=sched_weekday,
                        hour=sched_hour,
                        minute=sched_minute,
                        dry_run=not sched_apply,
                    )
                if res.get("status") == "error":
                    st.error(res.get("error") or "Scheduler update failed.")
                else:
                    st.json(res)
            except Exception as exc:
                st.error(str(exc))

        if b_col2.button("Remove Schedule", key="sched_remove_btn"):
            try:
                if sched_apply:
                    require_acting_person(sched_actor, "removing scheduled collection")
                    require_confirmation(sched_confirm, "removing scheduled collection")
                if sched_backend == "cron":
                    res = remove_cron(dry_run=not sched_apply)
                else:
                    res = remove_systemd_timer(dry_run=not sched_apply)
                if res.get("status") == "error":
                    st.error(res.get("error") or "Scheduler removal failed.")
                else:
                    st.json(res)
            except Exception as exc:
                st.error(str(exc))

    st.subheader("Next Actions")
    st.caption(
        "Rule-based actions derived from current observatory diagnostics (no language-model text)."
    )
    try:
        from analysis.report_findings import evaluate_report_findings

        report_res = evaluate_report_findings(ctx, reviewed_only=True)
        next_actions = report_res.get("next_actions") or []
        if next_actions:
            for act in next_actions:
                prio = str(act.get("priority") or "info").upper()
                fid = str(act.get("finding_id") or "")
                act_txt = str(act.get("action") or "")
                st.markdown(f"- **[{prio}]** {act_txt} (`{fid}`)")
        else:
            st.success("No pending rule-based actions.")
    except Exception as exc:
        st.warning(f"Could not compute rule-based next actions: {exc}")

    with st.expander("Database Integrity Report & Cleanup", expanded=False):
        from interface.safeguards import (
            assert_writable_db,
            is_demo_db,
            require_acting_person,
            require_confirmation,
        )
        from tools.integrity_report import (
            collect_integrity_summary,
            run_integrity_cleanup,
        )

        if st.button("Inspect Database Integrity", key="dash_int_btn"):
            st.json(collect_integrity_summary(ctx.database))

        int_actor = st.text_input(
            "Acting person's name (required for cleanup)",
            value="",
            key="dash_int_actor",
        )
        int_cancel = st.checkbox(
            "Cancel stale pending runs", value=False, key="dash_int_cancel"
        )
        int_apply = st.checkbox(
            "Apply changes (unchecked = dry-run; creates .bak backup when applied)",
            value=False,
            key="dash_int_apply",
        )
        int_confirm = st.checkbox(
            "Confirm: run integrity cleanup", key="dash_int_confirm"
        )
        if st.button(
            "Run Integrity Cleanup",
            key="dash_int_clean_btn",
            disabled=(int_apply and is_demo_db(ctx.db_path)),
        ):
            try:
                if int_apply:
                    assert_writable_db(ctx.db_path)
                    require_acting_person(int_actor, "running integrity cleanup")
                    require_confirmation(int_confirm, "running integrity cleanup")
                st.json(
                    run_integrity_cleanup(
                        ctx.db_path,
                        cancel_pending=bool(int_cancel),
                        apply=bool(int_apply),
                    )
                )
            except Exception as exc:
                st.error(str(exc))


def run_app(db_path: Optional[str] = None) -> None:
    """Run the multi-view Streamlit application."""
    import streamlit as st

    st.set_page_config(page_title="OASIOS Observatory", layout="wide")
    st.sidebar.caption(f"OASIOS v{APP_VERSION}")

    _NAV_GROUPS: dict[str, list[str]] = {
        "Overview & Setup": ["Dashboard", "Setup Checklist"],
        "Core Pipeline": ["Experiments", "Scenarios", "Evolution", "Multi-ASI"],
        "Signals & World Data": [
            "Signals",
            "World Indicators",
            "Trends",
            "Time-Series Workbench",
            "Knowledge Graph",
        ],
        "Evaluation & Modeling": [
            "Analysis",
            "Claims",
            "Hypotheses",
            "Consistency Matrix",
            "Signposts",
            "Stress Test",
            "Backtesting",
            "Simulation",
            "Elicitation",
        ],
        "Governance & Help": ["Review & Releases", "Source Governance", "Help & Docs"],
    }
    section = st.sidebar.selectbox(
        "Section",
        list(_NAV_GROUPS.keys()),
        key="oasios_nav_section",
    )
    page = st.sidebar.radio(
        "Navigation",
        _NAV_GROUPS[section],
        key="oasios_nav",
    )
    st.sidebar.info(LOCAL_ONLY_NOTICE)

    ctx = open_services(
        db_path=db_path,
        with_ollama=(page in ("Experiments", "Evolution")),
    )
    try:
        if page not in ("Dashboard", "Claims"):
            render_security_banner(ctx)
        if page == "Dashboard":
            render_overview(ctx)
        elif page == "Setup Checklist":
            setup_view.render(ctx)
        elif page == "Experiments":
            experiment_view.render(ctx)
        elif page == "Scenarios":
            scenario_view.render(ctx)
        elif page == "Signals":
            signal_view.render(ctx)
        elif page == "Evolution":
            evolution_view.render(ctx)
        elif page == "Analysis":
            analysis_view.render(ctx)
        elif page == "Claims":
            claims_view.render(ctx)
        elif page == "World Indicators":
            indicators_view.render(ctx)
        elif page == "Hypotheses":
            hypotheses_view.render(ctx)
        elif page == "Consistency Matrix":
            consistency_view.render(ctx)
        elif page == "Trends":
            trends_view.render(ctx)
        elif page == "Time-Series Workbench":
            workbench_view.render(ctx)
        elif page == "Signposts":
            signposts_view.render(ctx)
        elif page == "Review & Releases":
            triggers_view.render(ctx)
        elif page == "Stress Test":
            wildcards_view.render(ctx)
        elif page == "Source Governance":
            governance_view.render(ctx)
        elif page == "Elicitation":
            elicitation_view.render(ctx)
        elif page == "Knowledge Graph":
            knowledge_graph_view.render(ctx)
        elif page == "Backtesting":
            backtesting_view.render(ctx)
        elif page == "Simulation":
            simulation_view.render(ctx)
        elif page == "Multi-ASI":
            multi_asi_view.render(ctx)
        elif page == "Help & Docs":
            help_view.render(ctx)
        with st.sidebar.expander("PDF Report Export", expanded=False):
            import tempfile

            from analysis.pdf_report import (
                REPORT_SECTIONS,
                generate_pdf_report,
                generate_scenarios_report,
                generate_signals_report,
            )
            from signal_intelligence.connectors.credibility import (
                ASI_TAXONOMY_CATEGORIES,
            )

            _PAGE_TO_SECTION = {
                "world indicators": "indicators",
                "review & releases": "releases",
                "stress test": "stress_test",
                "multi-asi": "multi_asi_exploration",
            }
            page_key = _PAGE_TO_SECTION.get(page.lower(), page.lower())
            export_scope = st.radio(
                "Report scope",
                [
                    "Current page only",
                    "Full Observatory report",
                    "Selected Scenarios (10)",
                    "Filtered Signals (100)",
                ],
                key="pdf_export_scope",
            )

            sc_limit = 10
            sc_method = "all"
            sc_status = "all"
            sc_min_h = 0
            sc_max_h = 100
            sc_param_filter = ""

            sig_limit = 100
            sig_cls = "all"
            sig_src = ""
            sig_min_rel = 0.0
            sig_min_conf = 0.0
            sig_query = ""

            if export_scope == "Selected Scenarios (10)":
                sc_limit = int(
                    st.number_input(
                        "Max scenarios",
                        min_value=1,
                        max_value=100,
                        value=10,
                        key="pdf_sc_limit",
                    )
                )
                sc_method = st.selectbox(
                    "Method",
                    ["all", "speculative", "evidence_based", "genetic"],
                    key="pdf_sc_method",
                )
                sc_status = st.selectbox(
                    "Status",
                    ["all", "well-formed", "rejected", "draft"],
                    key="pdf_sc_status",
                )
                sc_min_h = int(
                    st.number_input(
                        "Min horizon (y)",
                        min_value=0,
                        max_value=100,
                        value=0,
                        key="pdf_sc_min_h",
                    )
                )
                sc_max_h = int(
                    st.number_input(
                        "Max horizon (y)",
                        min_value=0,
                        max_value=100,
                        value=100,
                        key="pdf_sc_max_h",
                    )
                )
                sc_param_filter = st.text_input(
                    "Param filter (section.field=value)", value="", key="pdf_sc_pf"
                )
            elif export_scope == "Filtered Signals (100)":
                sig_limit = int(
                    st.number_input(
                        "Max signals",
                        min_value=1,
                        max_value=500,
                        value=100,
                        key="pdf_sig_limit",
                    )
                )
                sig_cls = st.selectbox(
                    "Classification",
                    ["all", *ASI_TAXONOMY_CATEGORIES, "unclassified"],
                    key="pdf_sig_cls",
                )
                sig_src = st.text_input(
                    "Source filter (optional)", value="", key="pdf_sig_src"
                )
                sig_min_rel = float(
                    st.slider("Min relevance", 0.0, 1.0, 0.0, 0.05, key="pdf_sig_rel")
                )
                sig_min_conf = float(
                    st.slider("Min confidence", 0.0, 1.0, 0.0, 0.05, key="pdf_sig_conf")
                )
                sig_query = st.text_input(
                    "Keyword filter (optional)", value="", key="pdf_sig_query"
                )

            allow_unreviewed_ui = st.checkbox(
                "Include unreviewed signals",
                value=False,
                key="pdf_allow_unreviewed",
            )
            allow_dirty_ui = st.checkbox(
                "Allow dirty git tree",
                value=False,
                key="pdf_allow_dirty",
            )
            allow_pending_ui = st.checkbox(
                "Allow pending metric definitions ('Definition pending')",
                value=False,
                key="pdf_allow_pending_defs",
            )
            def _on_sidebar_ps_toggle() -> None:
                val = bool(st.session_state.get("pdf_include_phase_space", False))
                st.session_state["phase_space_report_enabled"] = val
                st.session_state["sc_ps_include_in_report"] = val

            include_phase_space_ui = st.checkbox(
                "Include Phase Space chart in report",
                value=bool(st.session_state.get("phase_space_report_enabled", False)),
                key="pdf_include_phase_space",
                on_change=_on_sidebar_ps_toggle,
            )
            active_phase_space_spec = (
                (
                    st.session_state.get("phase_space_report_spec")
                    or {
                        "x_param": "asi_emergence.emergence_mode",
                        "y_param": "geopolitical_competition.polarity",
                        "size_param": "asi_emergence.strategic_decisiveness",
                        "color_param": "__weak_signal__",
                    }
                )
                if include_phase_space_ui
                else None
            )
            if st.button("Generate PDF Report", key="gen_pdf_btn"):
                try:
                    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
                        tmp_pdf = Path(tf.name)
                    if export_scope == "Selected Scenarios (10)":
                        pf_list = (
                            [sc_param_filter.strip()]
                            if sc_param_filter.strip()
                            else None
                        )
                        pdf_path = generate_scenarios_report(
                            tmp_pdf,
                            ctx=ctx,
                            limit=sc_limit,
                            method=None if sc_method == "all" else sc_method,
                            status=(
                                None
                                if sc_status == "all"
                                else (
                                    "validated"
                                    if sc_status == "well-formed"
                                    else sc_status
                                )
                            ),
                            min_horizon=sc_min_h if sc_min_h > 0 else None,
                            max_horizon=sc_max_h if sc_max_h < 100 else None,
                            param_filters=pf_list,
                            allow_dirty=allow_dirty_ui,
                            phase_space_spec=active_phase_space_spec,
                        )
                        dl_name = f"oasios_scenarios_{sc_limit}_report.pdf"
                    elif export_scope == "Filtered Signals (100)":
                        pdf_path = generate_signals_report(
                            tmp_pdf,
                            ctx=ctx,
                            limit=sig_limit,
                            classification=None if sig_cls == "all" else sig_cls,
                            source_name=sig_src.strip() or None,
                            min_relevance=sig_min_rel,
                            min_confidence=sig_min_conf,
                            reviewed_only=not allow_unreviewed_ui,
                            query=sig_query.strip() or None,
                            allow_dirty=allow_dirty_ui,
                        )
                        dl_name = f"oasios_signals_{sig_limit}_report.pdf"
                    else:
                        chosen_sections = (
                            [page_key]
                            if export_scope == "Current page only"
                            and page_key in REPORT_SECTIONS
                            else list(REPORT_SECTIONS)
                        )
                        pdf_path = generate_pdf_report(
                            tmp_pdf,
                            ctx=ctx,
                            sections=chosen_sections,
                            reviewed_only=not allow_unreviewed_ui,
                            allow_dirty=allow_dirty_ui,
                            allow_pending_definitions=allow_pending_ui,
                            phase_space_spec=active_phase_space_spec,
                        )
                        dl_name = f"oasios_{'_'.join(chosen_sections) if len(chosen_sections) == 1 else 'full'}_report.pdf"
                    st.session_state["pdf_export_result"] = {
                        "bytes": pdf_path.read_bytes(),
                        "name": dl_name,
                    }
                    st.success(f"Generated {dl_name}")
                except Exception as exc:
                    st.error(f"PDF generation failed: {exc}")

            saved_pdf = st.session_state.get("pdf_export_result")
            if isinstance(saved_pdf, dict) and saved_pdf.get("bytes"):
                st.download_button(
                    "Download PDF",
                    data=saved_pdf["bytes"],
                    file_name=saved_pdf["name"],
                    mime="application/pdf",
                    key="dl_pdf_btn",
                )
    finally:
        ctx.close()


if __name__ == "__main__":
    run_app()
