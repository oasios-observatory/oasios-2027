"""Experiment configuration and monitoring view."""

from __future__ import annotations

from typing import Any, Optional

from core.execution_manager import ExecutionManager
from core.ollama_client import OllamaClient
from interface import ServiceContext
from interface.ui_guides import render_page_guide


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
        if (
            method_filter
            and method_filter != "all"
            and exp.get("generation_method") != method_filter
        ):
            continue
        if (
            status_filter
            and status_filter != "all"
            and exp.get("status") != status_filter
        ):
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


def list_installed_ollama_models(ctx: ServiceContext) -> list[str]:
    """Return installed Ollama model names, falling back to the configured default."""
    default_model = str(ctx.config.get("ollama.model", "Gemma3:4b"))
    names: list[str] = []
    client = ctx.ollama_client
    created_temp = False
    try:
        if client is None:
            client = OllamaClient(config=ctx.config, logger_manager=ctx.logger_manager)
            created_temp = True
        fetched = client.get_model_names()
        if isinstance(fetched, list):
            names = [str(n).strip() for n in fetched if str(n).strip()]
    except Exception:
        names = []
    finally:
        if created_temp and client is not None and hasattr(client, "close"):
            try:
                client.close()
            except Exception:
                pass

    ordered: list[str] = []
    seen: set[str] = set()
    for candidate in [default_model, *names]:
        if candidate and candidate not in seen:
            seen.add(candidate)
            ordered.append(candidate)
    return ordered or ["Gemma3:4b"]


def _ensure_ollama_client(
    ctx: ServiceContext,
    *,
    model: Optional[str] = None,
    cold: bool = False,
) -> OllamaClient:
    """Ensure an OllamaClient is attached to ctx and experiment_manager."""
    desired_keep_alive = 0 if cold else None
    client = ctx.ollama_client
    if client is None or (model and getattr(client, "model", None) != model):
        client = OllamaClient(
            config=ctx.config,
            logger_manager=ctx.logger_manager,
            model=model,
            keep_alive=desired_keep_alive,
        )
        ctx.ollama_client = client
    elif cold:
        client.keep_alive = 0

    ctx.experiment_manager.ollama_client = client
    return client


def create_and_run_experiment(
    ctx: ServiceContext,
    *,
    name: str,
    generation_method: str,
    scenario_count: int = 1,
    random_seed: Optional[int] = 200,
    description: Optional[str] = None,
    model: Optional[str] = None,
    cold: bool = False,
    population_size: Optional[int] = None,
    generations: Optional[int] = None,
    min_relevance: Optional[float] = None,
    max_signals: Optional[int] = None,
    classification: Optional[str] = None,
    require_ollama: bool = True,
) -> dict[str, Any]:
    """Create an experiment and execute it through ExecutionManager."""
    if require_ollama:
        _ensure_ollama_client(ctx, model=model, cold=cold)

    exp = ctx.experiment_manager.create_experiment(
        name=name,
        generation_method=generation_method,
        description=description,
        random_seed=random_seed,
        configuration={"cold": cold, "ui": True},
    )
    executor = ExecutionManager(ctx.experiment_manager)
    result = executor.run_experiment(
        str(exp["id"]),
        scenario_count=scenario_count,
        require_ollama=require_ollama,
        model=model,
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
    render_page_guide("experiments")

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
    st.dataframe(rows, width="stretch")

    with st.expander("Create & Run Experiment"):
        st.caption(
            "Guideline: Requires local Ollama running. Keep Cold start checked for reproducible CPU memory cleanup and fix the random seed when comparing methods."
        )
        name = st.text_input("Experiment name", value="UI Experiment")
        c1, c2, c3 = st.columns(3)
        with c1:
            method = st.selectbox(
                "Generation method",
                ["speculative", "evidence_based", "genetic"],
                key="new_exp_method",
            )
        with c2:
            seed = st.number_input("Base random seed", min_value=0, value=200, step=1)
        with c3:
            count = st.number_input(
                "Scenario count", min_value=1, max_value=20, value=1, step=1
            )

        installed_models = list_installed_ollama_models(ctx)
        m1, m2 = st.columns(2)
        with m1:
            model_name = st.selectbox(
                "Ollama model",
                options=installed_models,
                index=0,
                key="new_exp_model",
            )
        with m2:
            cold = st.checkbox("Cold start (keep_alive=0)", value=True)

        description = st.text_area("Description (optional)", value="")

        pop_size = None
        gens = None
        min_rel = None
        max_sig = None
        sig_class = None

        if method == "genetic":
            pop_size = int(
                st.number_input("Population size", min_value=2, max_value=50, value=6)
            )
            gens = int(
                st.number_input("Generations", min_value=1, max_value=20, value=2)
            )
        elif method == "evidence_based":
            min_rel = float(st.slider("Min signal relevance", 0.0, 1.0, 0.0, 0.05))
            max_sig = int(
                st.number_input("Max signals", min_value=1, max_value=50, value=5)
            )
            sig_class_raw = st.text_input(
                "Signal classification filter (optional)", value=""
            )
            sig_class = sig_class_raw.strip() or None

        if st.button("Run Experiment"):
            with st.spinner("Running experiment via Ollama..."):
                try:
                    outcome = create_and_run_experiment(
                        ctx,
                        name=name,
                        generation_method=method,
                        scenario_count=int(count),
                        random_seed=int(seed),
                        description=description or None,
                        model=model_name.strip() or None,
                        cold=bool(cold),
                        population_size=pop_size,
                        generations=gens,
                        min_relevance=min_rel,
                        max_signals=max_sig,
                        classification=sig_class,
                        require_ollama=True,
                    )
                    st.success(
                        f"Completed {outcome['experiment_id']}: "
                        f"well-formed={outcome['validated']}, rejected={outcome['rejected']}, "
                        f"errors={outcome['errors']} ({outcome['duration_seconds']:.1f}s)"
                    )
                except Exception as exc:
                    st.error(f"Execution failed: {exc}")
