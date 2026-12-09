"""Evolutionary progress visualization and genetic experiment runner view."""

from __future__ import annotations

from typing import Any, Optional

from interface import ServiceContext, experiment_view
from analysis.chart_builders import (
    build_evolution_fitness_chart,
    build_evolution_novelty_fitness_scatter,
)
from interface.chart_renderer import render_chart_result
from interface.ui_guides import render_page_guide


def load_evolution_overview(
    ctx: ServiceContext,
    *,
    experiment_id: Optional[str] = None,
) -> dict[str, Any]:
    """Load evolutionary generation trajectories and ranked individuals."""
    genetic_experiments = [
        exp
        for exp in ctx.experiments.get_all()
        if exp.get("generation_method") == "genetic"
    ]

    selected_id = experiment_id
    if not selected_id and genetic_experiments:
        selected_id = str(genetic_experiments[0]["id"])

    generations: list[dict[str, Any]] = []
    individuals: list[dict[str, Any]] = []

    if selected_id:
        gen_rows = ctx.evolution.get_generations_by_experiment(selected_id)
        for gen in gen_rows:
            stats = gen.get("statistics") or {}
            generations.append(
                {
                    "id": str(gen["id"]),
                    "generation_number": gen.get("generation_number"),
                    "population_size": gen.get("population_size"),
                    "best_fitness": stats.get("best_fitness"),
                    "mean_fitness": stats.get("mean_fitness"),
                    "fixed_objective": (
                        stats.get("fixed_objective")
                        if stats.get("fixed_objective") is not None
                        else stats.get("fixed_fitness")
                    ),
                    "created_at": gen.get("created_at"),
                }
            )
            for ind in ctx.evolution.get_individuals_by_generation(str(gen["id"])):
                fit = ind.get("fitness") or {}
                individuals.append(
                    {
                        "id": str(ind["id"]),
                        "generation_id": str(gen["id"]),
                        "generation_number": gen.get("generation_number"),
                        "parameter_set_id": ind.get("parameter_set_id"),
                        "rank": ind.get("rank"),
                        "fitness": fit.get("fitness") if isinstance(fit, dict) else fit,
                        "novelty": (
                            fit.get("novelty") if isinstance(fit, dict) else None
                        ),
                        "parent_1_id": ind.get("parent_1_id"),
                        "parent_2_id": ind.get("parent_2_id"),
                    }
                )

    analysis_summary = ctx.analysis_manager.analyze_evolution(
        experiment_ids=[selected_id] if selected_id else None
    )

    return {
        "genetic_experiments": [
            {
                "id": str(e["id"]),
                "name": e.get("name"),
                "random_seed": e.get("random_seed"),
                "status": e.get("status"),
            }
            for e in genetic_experiments
        ],
        "selected_experiment_id": selected_id,
        "generations": generations,
        "individuals": individuals,
        "analysis": analysis_summary,
    }


def render(ctx: ServiceContext) -> None:
    """Render the Streamlit Evolution page."""
    import streamlit as st

    st.header("Evolutionary Populations")
    render_page_guide("evolution")
    st.caption(
        "Explore how genetic parameter populations evolve across generations—tracking "
        "best/mean fitness, individual rankings, and parent-child lineage—or launch a new genetic run."
    )

    with st.expander("Run Genetic Evolution Experiment", expanded=False):
        st.caption(
            "Evolves structured parameter configurations over multiple generations using "
            "tournament selection, crossover, and mutation, then generates well-formed scenarios from the top candidates."
        )
        g_name = st.text_input(
            "Experiment name", value="UI Genetic Evolution", key="evo_run_name"
        )
        c1, c2, c3 = st.columns(3)
        with c1:
            g_seed = int(
                st.number_input(
                    "Base random seed",
                    min_value=0,
                    value=200,
                    step=1,
                    key="evo_run_seed",
                )
            )
        with c2:
            g_count = int(
                st.number_input(
                    "Scenarios to generate",
                    min_value=1,
                    max_value=20,
                    value=1,
                    step=1,
                    key="evo_run_count",
                )
            )
        with c3:
            g_pop = int(
                st.number_input(
                    "Population size",
                    min_value=2,
                    max_value=50,
                    value=6,
                    step=1,
                    key="evo_run_pop",
                )
            )

        c4, c5, c6 = st.columns(3)
        with c4:
            g_gens = int(
                st.number_input(
                    "Generations",
                    min_value=1,
                    max_value=20,
                    value=2,
                    step=1,
                    key="evo_run_gens",
                )
            )
        with c5:
            installed_models = experiment_view.list_installed_ollama_models(ctx)
            g_model = st.selectbox(
                "Ollama model",
                options=installed_models,
                index=0,
                key="evo_run_model",
            )
        with c6:
            g_cold = st.checkbox(
                "Cold start (keep_alive=0)", value=True, key="evo_run_cold"
            )

        from interface.safeguards import (
            assert_writable_db,
            is_demo_db,
            require_acting_person,
            require_confirmation,
        )

        evo_actor = st.text_input(
            "Acting person's name (required)", value="", key="evo_actor"
        )
        evo_confirm = st.checkbox(
            "Confirm: run and persist genetic experiment", key="evo_confirm"
        )
        if st.button(
            "Run Genetic Experiment",
            key="evo_run_btn",
            disabled=is_demo_db(ctx.db_path),
        ):
            try:
                assert_writable_db(ctx.db_path)
                require_acting_person(evo_actor, "running a genetic experiment")
                require_confirmation(evo_confirm, "running a genetic experiment")
            except Exception as exc:
                st.error(str(exc))
                return
            with st.spinner("Running genetic evolution and scenario generation..."):
                try:
                    outcome = experiment_view.create_and_run_experiment(
                        ctx,
                        name=g_name,
                        generation_method="genetic",
                        scenario_count=g_count,
                        random_seed=g_seed,
                        model=g_model.strip() or None,
                        cold=bool(g_cold),
                        population_size=g_pop,
                        generations=g_gens,
                        require_ollama=True,
                    )
                    st.success(
                        f"Completed {outcome['experiment_id']}: "
                        f"well-formed={outcome['validated']}, rejected={outcome['rejected']}, "
                        f"errors={outcome['errors']} ({outcome['duration_seconds']:.1f}s)"
                    )
                except Exception as exc:
                    st.error(f"Genetic execution failed: {exc}")

    initial = load_evolution_overview(ctx)
    exps = initial["genetic_experiments"]
    if not exps:
        st.info(
            "No genetic experiments recorded yet. Use 'Run Genetic Evolution Experiment' above to start one."
        )
        return

    selected_id = st.selectbox(
        "Inspect Genetic Experiment",
        [e["id"] for e in exps],
        format_func=lambda eid: next(
            (
                f"{e['name']} (seed={e['random_seed']}, status={e.get('status')})"
                for e in exps
                if e["id"] == eid
            ),
            eid,
        ),
        key="evo_exp_select",
    )

    data = load_evolution_overview(ctx, experiment_id=selected_id)

    agg = data["analysis"].get("aggregate") or {}
    c1, c2, c3 = st.columns(3)
    c1.metric("Generations", len(data["generations"]))
    c2.metric("Individuals", len(data["individuals"]))
    c3.metric("Best Fitness", agg.get("best_fitness_max") or 0.0)

    if not data["generations"]:
        st.info(
            "This genetic experiment has no persisted evolutionary generation rows "
            "(for example, it was created before EvolutionRepository lineage persistence was enabled or did not finish evolving). "
            "Run a new genetic experiment above to inspect generation trajectories and parent-child lineage."
        )
        return

    st.subheader("Generation Trajectory")
    st.caption(
        "Summarizes population size, best fitness, and mean fitness at each evolutionary generation."
    )
    fit_chart = build_evolution_fitness_chart(
        {"generations": data["generations"]},
        {"scope": f"experiment {str(selected_id)[:8]}"},
    )
    render_chart_result(st, fit_chart, key="evo_fitness_chart")
    st.dataframe(data["generations"], width="stretch")

    nov_chart = build_evolution_novelty_fitness_scatter(
        {"individuals": data["individuals"]},
        {"scope": f"experiment {str(selected_id)[:8]}"},
    )
    render_chart_result(st, nov_chart, key="evo_novelty_scatter")
    if data["individuals"]:
        st.subheader("Ranked Individuals")
        st.caption(
            "Lists each individual's parameter set, fitness score, rank within its generation, and parent IDs."
        )
        st.dataframe(data["individuals"], width="stretch")
