"""Step 3 builder: AnalysisPopulation and Dashboard KPIs."""

from __future__ import annotations

from typing import Any

from analysis.canonical_counts import (
    get_analysis_population,
    get_canonical_registry_counts,
    get_canonical_scenario_counts,
)
from analysis.report_model.models import AnalysisPopulation, Column, Kpi, Section, Table
from interface import dashboard as dashboard_view
from tools.integrity_report import collect_integrity_summary


def build_dashboard_bundle(
    ctx: Any,
    *,
    reviewed_only: bool = True,
) -> dict[str, Any]:
    """Compute AnalysisPopulation, Dashboard KPIs, and typed tables."""
    ov = dashboard_view.load_dashboard_overview(ctx)
    counts = dict(ov["counts"])
    canon_scen = get_canonical_scenario_counts(ctx)
    canon_reg = get_canonical_registry_counts(ctx)
    pop_dict = get_analysis_population(ctx)
    counts["scenarios_total"] = canon_scen["total"]
    counts["scenarios_validated"] = canon_scen["well_formed"]
    counts["scenarios_rejected"] = canon_scen["rejected"]
    counts["registry_total"] = canon_reg["total"]
    telem = ov.get("resource_telemetry") or {}
    integrity = collect_integrity_summary(ctx.database)
    sig_count = ctx.signals.count(reviewed_only=reviewed_only)
    pinned = bool(getattr(ctx, "_pinned_to_snapshot", False))
    rss_display = (
        "n/a (snapshot)" if pinned else f"{telem.get('process_rss_mb', 0.0):.1f}"
    )

    population = AnalysisPopulation(
        total=int(pop_dict["total"]),
        well_formed=int(pop_dict["well_formed"]),
        complete_parameters=int(pop_dict["complete_parameters"]),
        unique_parameters=int(pop_dict["unique_parameters"]),
        replicate_count=int(pop_dict["replicate_count"]),
    )

    kpis = [
        Kpi(
            id="experiments",
            label="Experiments (n)",
            value=int(counts["experiments"]),
            display=str(counts["experiments"]),
            n=int(counts["experiments"]),
            population_stage="total",
        ),
        Kpi(
            id="scenarios_well_formed",
            label="Well-formed Scenarios (n)",
            value=int(counts["scenarios_validated"]),
            denominator=int(counts["scenarios_total"]),
            display=str(counts["scenarios_validated"]),
            n=int(counts["scenarios_total"]),
            population_stage="well_formed",
        ),
        Kpi(
            id="parameter_sets",
            label="Active Parameter Sets (n)",
            value=int(counts["parameter_sets"]),
            display=str(counts["parameter_sets"]),
            n=int(counts["parameter_sets"]),
            population_stage="total",
        ),
        Kpi(
            id="scenarios_rejected",
            label="Rejected Scenarios (n)",
            value=int(counts["scenarios_rejected"]),
            denominator=int(counts["scenarios_total"]),
            display=str(counts["scenarios_rejected"]),
            n=int(counts["scenarios_total"]),
            population_stage="total",
        ),
        Kpi(
            id="signals_in_scope",
            label="Signals in Scope (n)",
            value=int(sig_count),
            display=str(sig_count),
            n=int(sig_count),
            population_stage="total",
        ),
        Kpi(
            id="evolution_generations",
            label="Evolution Generations (n)",
            value=int(counts["evolution_generations"]),
            display=str(counts["evolution_generations"]),
            n=int(counts["evolution_generations"]),
            population_stage="total",
        ),
        Kpi(
            id="default_model",
            label="Default Model",
            display=str(ov["model"]),
            n=int(counts["experiments"]),
            population_stage="total",
        ),
        Kpi(
            id="process_rss_mb",
            label="Process RSS (MB)",
            value=None if pinned else round(float(telem.get("process_rss_mb", 0.0)), 1),
            display=rss_display,
            n=1,
            population_stage="total",
        ),
    ]

    kpi_table = Table(
        title="Dashboard Overview KPIs",
        n=int(counts["scenarios_total"]),
        population_stage="total",
        columns=[
            Column(key="metric_a", label="Metric", align="left"),
            Column(key="value_a", label="Value", align="right"),
            Column(key="metric_b", label="Metric", align="left"),
            Column(key="value_b", label="Value", align="right"),
        ],
        rows=[
            [
                "Experiments (n)",
                counts["experiments"],
                "Well-formed Scenarios (n)",
                counts["scenarios_validated"],
            ],
            [
                "Active Parameter Sets (n)",
                counts["parameter_sets"],
                "Rejected Scenarios (n)",
                counts["scenarios_rejected"],
            ],
            [
                "Signals in Scope (n)",
                sig_count,
                "Evolution Generations (n)",
                counts["evolution_generations"],
            ],
            ["Default Model", ov["model"], "Process RSS (MB)", rss_display],
        ],
        display_rows=[
            [
                "Experiments (n)",
                str(counts["experiments"]),
                "Well-formed Scenarios (n)",
                str(counts["scenarios_validated"]),
            ],
            [
                "Active Parameter Sets (n)",
                str(counts["parameter_sets"]),
                "Rejected Scenarios (n)",
                str(counts["scenarios_rejected"]),
            ],
            [
                "Signals in Scope (n)",
                str(sig_count),
                "Evolution Generations (n)",
                str(counts["evolution_generations"]),
            ],
            ["Default Model", str(ov["model"]), "Process RSS (MB)", rss_display],
        ],
    )

    section = Section(
        id="dashboard",
        title="Dashboard",
        kpis=kpis,
        tables=[kpi_table],
    )

    return {
        "population": population,
        "kpis": kpis,
        "section": section,
        "ov": ov,
        "counts": counts,
        "telem": telem,
        "integrity": integrity,
        "sig_count": sig_count,
        "rss_display": rss_display,
    }
