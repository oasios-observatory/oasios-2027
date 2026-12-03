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

    return {
        "db_path": str(ctx.db_path),
        "model": ctx.config.get("ollama.model", "Gemma3:4b"),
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
    overview = load_dashboard_overview(ctx)
    counts = overview["counts"]

    st.caption(f"Database: `{overview['db_path']}` | Default Model: `{overview['model']}`")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Experiments", counts["experiments"])
    c2.metric("Validated Scenarios", counts["scenarios_validated"])
    c3.metric("Signals", counts["signals"])
    c4.metric("Evolution Generations", counts["evolution_generations"])

    st.subheader("Recent Experiments")
    if overview["recent_experiments"]:
        st.dataframe(overview["recent_experiments"], use_container_width=True)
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
    finally:
        ctx.close()


if __name__ == "__main__":
    run_app()
