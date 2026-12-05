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

from core.resource_manager import ResourceManager
from interface import (
    ServiceContext,
    analysis_view,
    evolution_view,
    experiment_view,
    open_services,
    scenario_view,
    signal_view,
)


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
        "counts": {
            "experiments": ctx.experiments.count(),
            "parameter_sets": ctx.parameters.count(),
            "scenarios_total": ctx.scenarios.count(),
            "scenarios_validated": ctx.scenarios.count(status="validated"),
            "scenarios_rejected": ctx.scenarios.count(status="rejected"),
            "signals": ctx.signals.count(),
            "evolution_generations": ctx.evolution.count_generations(),
            "evolution_individuals": ctx.evolution.count_individuals(),
        },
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
    }


def render_overview(ctx: ServiceContext) -> None:
    """Render the system overview section."""
    import streamlit as st

    st.header("OASIOS Observatory Overview")
    st.markdown(
        "The **Open Artificial Superintelligence Ontologies and Scenarios Observatory (OASIOS)** "
        "is a modular, experiment-driven research platform for exploring alternative trajectories of "
        "Artificial Superintelligence (ASI). Rather than acting as a predictive forecasting engine, "
        "OASIOS systematically maps the possibility space across technological, economic, geopolitical, "
        "governance, and alignment dimensions using local LLM inference (`Gemma3:4b` via Ollama) "
        "under reproducible CPU-only execution.\n\n"
        "Scenarios are generated from validated structured parameter configurations produced through "
        "three complementary pathways—**Speculative** (randomized sampling), **Evidence-Based** "
        "(shaped by collected weak signals with end-to-end provenance), and **Genetic** "
        "(multi-generation evolutionary search)—and must pass structural, semantic, and consistency "
        "validation before entering the validated collection."
    )
    overview = load_dashboard_overview(ctx)
    counts = overview["counts"]

    st.caption(f"Database: `{overview['db_path']}` | Default Model: `{overview['model']}`")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Experiments", counts["experiments"])
    c2.metric("Validated Scenarios", counts["scenarios_validated"])
    c3.metric("Signals", counts["signals"])
    c4.metric("Evolution Generations", counts["evolution_generations"])

    telem = overview.get("resource_telemetry") or {}
    r1, r2, r3 = st.columns(3)
    r1.metric("Process RSS (MB)", f"{telem.get('process_rss_mb', 0.0):.1f}")
    avail_mb = telem.get("system_available_mb")
    r2.metric("System Available RAM (MB)", f"{avail_mb:.1f}" if avail_mb is not None else "n/a")
    load_1m = telem.get("load_avg_1m")
    r3.metric("CPU Load (1m)", f"{load_1m:.2f}" if load_1m is not None else "n/a")

    st.subheader("Recent Experiments")
    if overview["recent_experiments"]:
        st.dataframe(overview["recent_experiments"], width="stretch")
    else:
        st.info("No experiments recorded yet.")


def run_app(db_path: Optional[str] = None) -> None:
    """Run the multi-view Streamlit application."""
    import streamlit as st

    st.set_page_config(page_title="OASIOS Observatory", layout="wide")

    page = st.sidebar.radio(
        "Navigation",
        ["Dashboard", "Experiments", "Scenarios", "Signals", "Evolution", "Analysis"],
        key="oasios_nav",
    )

    ctx = open_services(db_path=db_path, with_ollama=(page == "Experiments"))
    try:
        if page == "Dashboard":
            render_overview(ctx)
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
        with st.sidebar.expander("PDF Report Export", expanded=False):
            from analysis.pdf_report import REPORT_SECTIONS, generate_pdf_report
            import tempfile

            page_key = page.lower()
            export_scope = st.radio(
                "Report scope",
                ["Current page only", "Full Observatory report"],
                key="pdf_export_scope",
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
            if st.button("Generate PDF Report", key="gen_pdf_btn"):
                chosen_sections = (
                    [page_key]
                    if export_scope == "Current page only" and page_key in REPORT_SECTIONS
                    else list(REPORT_SECTIONS)
                )
                try:
                    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
                        pdf_path = generate_pdf_report(
                            tf.name,
                            ctx=ctx,
                            sections=chosen_sections,
                            reviewed_only=not allow_unreviewed_ui,
                            allow_dirty=allow_dirty_ui,
                        )
                        pdf_bytes = pdf_path.read_bytes()
                    st.download_button(
                        "Download PDF",
                        data=pdf_bytes,
                        file_name=f"oasios_{'_'.join(chosen_sections) if len(chosen_sections) == 1 else 'full'}_report.pdf",
                        mime="application/pdf",
                        key="dl_pdf_btn",
                    )
                except RuntimeError as exc:
                    st.error(str(exc))
    finally:
        ctx.close()


if __name__ == "__main__":
    run_app()
