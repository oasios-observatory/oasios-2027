"""Evolutionary progress visualization view."""

from __future__ import annotations

from typing import Any, Optional

from interface import ServiceContext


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
                        "parent_1_id": ind.get("parent_1_id"),
                        "parent_2_id": ind.get("parent_2_id"),
                    }
                )

    analysis_summary = ctx.analysis_manager.analyze_evolution(
        experiment_ids=[selected_id] if selected_id else None
    )

    return {
        "genetic_experiments": [
            {"id": str(e["id"]), "name": e.get("name"), "random_seed": e.get("random_seed")}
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

    initial = load_evolution_overview(ctx)
    exps = initial["genetic_experiments"]
    if not exps:
        st.info("No genetic experiments recorded yet.")
        return

    selected_id = st.selectbox(
        "Genetic Experiment",
        [e["id"] for e in exps],
        format_func=lambda eid: next(
            (f"{e['name']} (seed={e['random_seed']})" for e in exps if e["id"] == eid),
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

    if data["generations"]:
        st.subheader("Generation Trajectory")
        st.dataframe(data["generations"], use_container_width=True)

    if data["individuals"]:
        st.subheader("Ranked Individuals")
        st.dataframe(data["individuals"], use_container_width=True)
