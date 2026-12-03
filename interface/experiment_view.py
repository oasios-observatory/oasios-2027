"""Experiment configuration and monitoring view."""

from __future__ import annotations

from typing import Any, Optional

from core.execution_manager import ExecutionManager
from interface import ServiceContext


def load_experiments_overview(
    ctx: ServiceContext,
    *,
    method_filter: Optional[str] = None,
    status_filter: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Return experiment rows enriched with parameter-set and scenario counts."""
    experiments = ctx.experiments.get_all()
    rows: list[dict[str, Any]] = []
    for exp in experiments:
        if method_filter and method_filter != "all" and exp.get("generation_method") != method_filter:
            continue
        if status_filter and status_filter != "all" and exp.get("status") != status_filter:
            continue

        exp_id = str(exp["id"])
        ps_count = ctx.parameters.count(experiment_id=exp_id)
        sc_total = ctx.scenarios.count(experiment_id=exp_id)
        sc_val = ctx.scenarios.count(experiment_id=exp_id, status="validated")
        sc_rej = ctx.scenarios.count(experiment_id=exp_id, status="rejected")
        rows.append(
            {
                "id": exp_id,
                "name": exp.get("name"),
                "generation_method": exp.get("generation_method"),
                "status": exp.get("status"),
                "random_seed": exp.get("random_seed"),
                "parameter_sets": ps_count,
                "scenarios_total": sc_total,
                "scenarios_validated": sc_val,
                "scenarios_rejected": sc_rej,
                "created_at": exp.get("created_at"),
            }
        )
    return rows


def create_and_run_experiment(
    ctx: ServiceContext,
    *,
    name: str,
    generation_method: str,
    scenario_count: int = 1,
    random_seed: Optional[int] = 200,
    description: Optional[str] = None,
    population_size: Optional[int] = None,
    generations: Optional[int] = None,
    min_relevance: Optional[float] = None,
    max_signals: Optional[int] = None,
    classification: Optional[str] = None,
    require_ollama: bool = True,
) -> dict[str, Any]:
    """Create an experiment and execute it through ExecutionManager."""
    exp = ctx.experiment_manager.create_experiment(
        name=name,
        generation_method=generation_method,
        description=description,
        random_seed=random_seed,
    )
    executor = ExecutionManager(ctx.experiment_manager)
    result = executor.run_experiment(
        str(exp["id"]),
        scenario_count=scenario_count,
        require_ollama=require_ollama,
        population_size=population_size,
        generations=generations,
        min_relevance=min_relevance,
        max_signals=max_signals,
        classification=classification,
    )
    return {
        "experiment_id": str(exp["id"]),
        "validated": result.validated,
        "rejected": result.rejected,
        "errors": result.errors,
        "duration_seconds": result.total_duration_seconds,
    }


def render(ctx: ServiceContext) -> None:
    """Render the Streamlit Experiments page."""
    import streamlit as st

    st.header("Experiments")

    col1, col2 = st.columns(2)
    with col1:
        method_filter = st.selectbox(
            "Filter by method",
            ["all", "speculative", "evidence_based", "genetic"],
            key="exp_method_filter",
        )
    with col2:
        status_filter = st.selectbox(
            "Filter by status",
            ["all", "pending", "running", "completed", "failed", "cancelled"],
            key="exp_status_filter",
        )

    rows = load_experiments_overview(
        ctx,
        method_filter=method_filter,
        status_filter=status_filter,
    )
    st.dataframe(rows, use_container_width=True)

    with st.expander("Create & Run Experiment"):
        name = st.text_input("Experiment name", value="UI Experiment")
        method = st.selectbox(
            "Generation method",
            ["speculative", "evidence_based", "genetic"],
            key="new_exp_method",
        )
        seed = st.number_input("Base random seed", min_value=0, value=200, step=1)
        count = st.number_input("Scenario count", min_value=1, max_value=20, value=1, step=1)
        description = st.text_area("Description (optional)", value="")

        pop_size = None
        gens = None
        min_rel = None
        max_sig = None
        sig_class = None

        if method == "genetic":
            pop_size = int(st.number_input("Population size", min_value=2, max_value=50, value=6))
            gens = int(st.number_input("Generations", min_value=1, max_value=20, value=2))
        elif method == "evidence_based":
            min_rel = float(st.slider("Min signal relevance", 0.0, 1.0, 0.0, 0.05))
            max_sig = int(st.number_input("Max signals", min_value=1, max_value=50, value=5))
            sig_class_raw = st.text_input("Signal classification filter (optional)", value="")
            sig_class = sig_class_raw.strip() or None

        if st.button("Run Experiment"):
            if ctx.ollama_client is None:
                st.warning("Ollama client is not initialized; running with require_ollama=False.")
            try:
                outcome = create_and_run_experiment(
                    ctx,
                    name=name,
                    generation_method=method,
                    scenario_count=int(count),
                    random_seed=int(seed),
                    description=description or None,
                    population_size=pop_size,
                    generations=gens,
                    min_relevance=min_rel,
                    max_signals=max_sig,
                    classification=sig_class,
                    require_ollama=ctx.ollama_client is not None,
                )
                st.success(
                    f"Completed {outcome['experiment_id']}: "
                    f"validated={outcome['validated']}, rejected={outcome['rejected']}, errors={outcome['errors']}"
                )
            except Exception as exc:
                st.error(f"Execution failed: {exc}")
