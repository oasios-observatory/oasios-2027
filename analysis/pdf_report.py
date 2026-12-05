"""OASIOS — Modular PDF Report Generator (Individual Pages or Full Observatory Report)."""

from __future__ import annotations

import io
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from interface import (
    ServiceContext,
    analysis_view,
    dashboard as dashboard_view,
    evolution_view,
    experiment_view,
    open_services,
    scenario_view,
    signal_view,
)

REPORT_SECTIONS: tuple[str, ...] = (
    "dashboard",
    "experiments",
    "scenarios",
    "signals",
    "evolution",
    "analysis",
)


def _fig_to_image(fig: Any, width_in: float = 6.3, height_in: float = 2.9) -> Image:
    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return Image(buf, width=width_in * inch, height=height_in * inch)


def _styled_table(rows: list[list[Any]], col_widths: Optional[list[float]] = None) -> Table:
    tbl = Table(rows, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3a5f")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f6f9")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return tbl


def _add_chart_block(
    story: list[Any],
    styles: dict[str, Any],
    *,
    title: str,
    description: str,
    fig: Any,
) -> None:
    story.append(Paragraph(title, styles["SubHeading"]))
    story.append(Paragraph(description, styles["Caption"]))
    story.append(_fig_to_image(fig))
    story.append(Spacer(1, 0.14 * inch))


def _build_dashboard_section(ctx: ServiceContext, story: list[Any], styles: dict[str, Any]) -> None:
    ov = dashboard_view.load_dashboard_overview(ctx)
    counts = ov["counts"]
    telem = ov.get("resource_telemetry") or {}

    story.append(Paragraph("1. OASIOS Observatory Overview", styles["SectionHeading"]))
    story.append(
        Paragraph(
            "The Open Artificial Superintelligence Ontologies and Scenarios Observatory (OASIOS) "
            "maps alternative ASI trajectories across Speculative, Evidence-Based, and Genetic "
            "parameter pathways under reproducible local inference and SQLite provenance.",
            styles["Body"],
        )
    )
    kpi_rows = [
        ["Metric", "Value", "Metric", "Value"],
        ["Experiments", counts["experiments"], "Validated Scenarios", counts["scenarios_validated"]],
        ["Parameter Sets", counts["parameter_sets"], "Rejected Scenarios", counts["scenarios_rejected"]],
        ["Signals", counts["signals"], "Evolution Generations", counts["evolution_generations"]],
        ["Default Model", ov["model"], "Process RSS (MB)", f"{telem.get('process_rss_mb', 0.0):.1f}"],
    ]
    story.append(_styled_table(kpi_rows, col_widths=[1.6 * inch, 1.5 * inch, 1.7 * inch, 1.5 * inch]))
    story.append(Spacer(1, 0.15 * inch))

    recent = ov.get("recent_experiments") or []
    if recent:
        story.append(Paragraph("Recent Experiments", styles["SubHeading"]))
        t_rows = [["Name", "Method", "Status", "Seed", "Created"]]
        for r in recent[:8]:
            t_rows.append([
                str(r.get("name") or "")[:34],
                str(r.get("generation_method") or ""),
                str(r.get("status") or ""),
                str(r.get("random_seed") or ""),
                str(r.get("created_at") or "")[:19],
            ])
        story.append(_styled_table(t_rows, col_widths=[2.1 * inch, 1.1 * inch, 0.9 * inch, 0.6 * inch, 1.6 * inch]))


def _build_experiments_section(ctx: ServiceContext, story: list[Any], styles: dict[str, Any]) -> None:
    rows = experiment_view.load_experiments_overview(ctx)
    story.append(Paragraph("2. Experiments Summary", styles["SectionHeading"]))
    story.append(
        Paragraph(
            "Tracks all configured OASIOS experiments, generation methods, random seeds, "
            "and scenario validation yields.",
            styles["Body"],
        )
    )
    if rows:
        from collections import Counter

        by_method = Counter(str(r.get("generation_method") or "unknown") for r in rows)
        fig, ax = plt.subplots(figsize=(6.4, 2.7))
        labels = list(by_method.keys())
        vals = [by_method[k] for k in labels]
        ax.bar(labels, vals, color=["#2563eb", "#059669", "#d97706"][: len(labels)])
        ax.set_ylabel("Experiments")
        ax.set_title("Experiments by Generation Method")
        _add_chart_block(
            story,
            styles,
            title="Visualization: Experiments by Generation Method",
            description="Compares the number of speculative, evidence-based, and genetic experiments executed in this database.",
            fig=fig,
        )

        t_rows = [["Name", "Method", "Status", "Seed", "Validated", "Rejected"]]
        for r in rows[:12]:
            t_rows.append([
                str(r.get("name") or "")[:32],
                str(r.get("generation_method") or ""),
                str(r.get("status") or ""),
                str(r.get("random_seed") or ""),
                str(r.get("scenarios_validated") or 0),
                str(r.get("scenarios_rejected") or 0),
            ])
        story.append(_styled_table(t_rows, col_widths=[2.2 * inch, 1.1 * inch, 0.9 * inch, 0.6 * inch, 0.75 * inch, 0.75 * inch]))
    else:
        story.append(Paragraph("No experiments recorded yet.", styles["Body"]))


def _build_scenarios_section(ctx: ServiceContext, story: list[Any], styles: dict[str, Any]) -> None:
    rows = scenario_view.load_scenarios_list(ctx)
    viz = scenario_view.build_scenario_visualizations(rows)
    story.append(Paragraph("3. Scenarios & Trajectory Distributions", styles["SectionHeading"]))
    story.append(
        Paragraph(
            f"Summarizes {len(rows)} persisted scenarios, their generation pathways, "
            "capability horizon distributions, and economic productivity trade-offs.",
            styles["Body"],
        )
    )

    m_counts = viz.get("method_counts") or []
    if m_counts:
        fig, ax = plt.subplots(figsize=(6.4, 2.7))
        ax.bar([r["generation_method"] for r in m_counts], [r["count"] for r in m_counts], color="#1d4ed8")
        ax.set_ylabel("Scenarios")
        ax.set_title("Scenarios by Generation Method")
        _add_chart_block(
            story,
            styles,
            title="Visualization 1: Scenarios by Generation Method",
            description="Compares scenario counts produced by speculative, evidence-based, and genetic pathways.",
            fig=fig,
        )

    h_vals = viz.get("horizon_values") or []
    if h_vals:
        fig, ax = plt.subplots(figsize=(6.4, 2.7))
        ax.hist(h_vals, bins=min(10, max(3, len(set(h_vals)))), color="#0284c7", edgecolor="white")
        ax.set_xlabel("Horizon Years")
        ax.set_ylabel("Count")
        ax.set_title("AI Capability Horizon Distribution")
        _add_chart_block(
            story,
            styles,
            title="Visualization 2: Horizon Years Distribution",
            description="Shows how tightly or broadly scenarios cluster around estimated years to ASI emergence.",
            fig=fig,
        )

    scatter = viz.get("horizon_productivity_scatter") or []
    if scatter:
        fig, ax = plt.subplots(figsize=(6.4, 2.7))
        ax.scatter(
            [r["horizon_years"] for r in scatter],
            [r["productivity_multiplier"] for r in scatter],
            c="#7c3aed",
            alpha=0.8,
        )
        ax.set_xlabel("Horizon Years")
        ax.set_ylabel("Productivity Multiplier")
        ax.set_title("Horizon vs. Productivity Multiplier")
        _add_chart_block(
            story,
            styles,
            title="Visualization 3: Horizon vs. Productivity Multiplier",
            description="Maps capability timeline against economic productivity multiplier to reveal high-impact regimes.",
            fig=fig,
        )

    if rows:
        t_rows = [["Title", "Method", "Status", "Horizon (y)", "Takeoff", "Seed"]]
        for r in rows[:12]:
            t_rows.append([
                str(r.get("title") or "")[:30],
                str(r.get("generation_method") or ""),
                str(r.get("status") or ""),
                str(r.get("horizon_years") or ""),
                str(r.get("takeoff_speed") or ""),
                str(r.get("random_seed") or ""),
            ])
        story.append(_styled_table(t_rows, col_widths=[2.0 * inch, 1.0 * inch, 0.8 * inch, 0.7 * inch, 1.2 * inch, 0.6 * inch]))


def _build_signals_section(ctx: ServiceContext, story: list[Any], styles: dict[str, Any]) -> None:
    data = signal_view.load_signals_overview(ctx)
    viz = signal_view.build_signal_visualizations(data)
    wsa = data.get("weak_signal_analytics") or {}
    scurve = wsa.get("scurve") or {}

    story.append(Paragraph("4. Weak Signal Intelligence & Analytics", styles["SectionHeading"]))
    story.append(
        Paragraph(
            f"Covers {data['total_count']} ingested signals ({wsa.get('unique_stories', 0)} unique stories after repost dedup). "
            f"Logistic S-curve stage: {scurve.get('stage', 'embryonic')} (R2={scurve.get('r2', 0.0)}).",
            styles["Body"],
        )
    )

    cls_dist = viz.get("classification_distribution") or []
    if cls_dist:
        fig, ax = plt.subplots(figsize=(6.4, 2.8))
        labels = [r["classification"][:20] for r in cls_dist[:10]]
        ax.barh(labels, [r["count"] for r in cls_dist[:10]], color="#0f766e")
        ax.set_xlabel("Signals")
        ax.set_title("Signal Classification Distribution")
        _add_chart_block(
            story,
            styles,
            title="Visualization 1: Classification Distribution",
            description="Counts collected weak signals by ASI taxonomy category to show which themes dominate the corpus.",
            fig=fig,
        )

    src_dist = viz.get("source_breakdown") or []
    if src_dist:
        fig, ax = plt.subplots(figsize=(6.4, 2.7))
        ax.bar([r["source_name"][:14] for r in src_dist[:10]], [r["count"] for r in src_dist[:10]], color="#0369a1")
        ax.set_ylabel("Signals")
        ax.set_title("Signal Source Breakdown")
        plt.setp(ax.get_xticklabels(), rotation=25, ha="right", fontsize=7)
        _add_chart_block(
            story,
            styles,
            title="Visualization 2: Source Breakdown",
            description="Shows signal volume across external connectors and feeds to highlight source diversity or single-source bias.",
            fig=fig,
        )

    scatter = viz.get("relevance_confidence_scatter") or []
    if scatter:
        fig, ax = plt.subplots(figsize=(6.4, 2.7))
        ax.scatter(
            [r["relevance_score"] for r in scatter],
            [r["confidence_score"] for r in scatter],
            c="#b45309",
            alpha=0.8,
        )
        ax.set_xlabel("Relevance Score")
        ax.set_ylabel("Confidence Score")
        ax.set_title("Signal Relevance vs. Confidence")
        _add_chart_block(
            story,
            styles,
            title="Visualization 3: Relevance vs. Confidence",
            description="Plots signal relevance against confidence; upper-right signals carry the highest influence weight in evidence-based runs.",
            fig=fig,
        )

    if data.get("source_coverage"):
        story.append(Paragraph("Source Coverage & Corroboration Report", styles["SubHeading"]))
        c_rows = [["Source", "Access", "Total", "Unique Groups", "Corroborated"]]
        for r in data["source_coverage"][:12]:
            c_rows.append([
                str(r.get("source") or ""),
                str(r.get("access_class") or ""),
                str(r.get("total_signals") or 0),
                str(r.get("unique_groups") or 0),
                str(r.get("corroborated_groups") or 0),
            ])
        story.append(_styled_table(c_rows, col_widths=[1.8 * inch, 1.0 * inch, 1.0 * inch, 1.2 * inch, 1.3 * inch]))


def _build_evolution_section(ctx: ServiceContext, story: list[Any], styles: dict[str, Any]) -> None:
    ov = evolution_view.load_evolution_overview(ctx)
    exps = ov.get("genetic_experiments") or []
    story.append(Paragraph("5. Genetic Algorithm Evolution", styles["SectionHeading"]))
    story.append(
        Paragraph(
            f"Summarizes {len(exps)} genetic evolution experiments, tracking normalized multi-criteria fitness "
            "and parent-child lineage across generations.",
            styles["Body"],
        )
    )
    if exps:
        detail = evolution_view.load_evolution_overview(ctx, experiment_id=str(exps[0]["id"]))
        gens = detail.get("generations") or []
        if gens:
            fig, ax = plt.subplots(figsize=(6.4, 2.7))
            xs = [g.get("generation_number", i) for i, g in enumerate(gens)]
            ax.plot(xs, [g.get("best_fitness", 0.0) for g in gens], marker="o", label="Best Fitness", color="#16a34a")
            ax.plot(xs, [g.get("mean_fitness", 0.0) for g in gens], marker="s", label="Mean Fitness", color="#2563eb")
            ax.set_xlabel("Generation")
            ax.set_ylabel("Fitness")
            ax.set_title(f"Fitness Trajectory ({exps[0].get('name')})")
            ax.legend(fontsize=8)
            _add_chart_block(
                story,
                styles,
                title="Visualization: Evolutionary Fitness Trajectory",
                description="Tracks best and mean population fitness across generations to show evolutionary convergence.",
                fig=fig,
            )
        else:
            story.append(Paragraph("No persisted generation trajectories available yet.", styles["Body"]))
    else:
        story.append(Paragraph("No genetic experiments recorded yet.", styles["Body"]))


def _build_analysis_section(ctx: ServiceContext, story: list[Any], styles: dict[str, Any]) -> None:
    data = analysis_view.load_analysis_overview(ctx)
    sens = data.get("evidence_sensitivity") or {}
    arch = data.get("archetypes") or {}
    cov = arch.get("coverage") or {}

    story.append(Paragraph("6. Comparative, Archetype & Sensitivity Analysis", styles["SectionHeading"]))
    story.append(
        Paragraph(
            f"Evaluates cross-cohort parameter regimes, scenario archetypes (space coverage: "
            f"{cov.get('covered_cells', 0)}/{cov.get('total_cells', 0)} cells), and switchable evidence-model sensitivity.",
            styles["Body"],
        )
    )

    tornado = sens.get("tornado_rows") or []
    if tornado:
        top_t = tornado[:10]
        fig, ax = plt.subplots(figsize=(6.4, 3.0))
        labels = [f"{r['classification'][:12]}: {r['parameter'].split('.')[-1]}" for r in top_t]
        deltas = [r["mean_delta"] for r in top_t]
        ax.barh(labels, deltas, color=["#dc2626" if d < 0 else "#059669" for d in deltas])
        ax.axvline(0.0, color="#334155", linewidth=0.8)
        ax.set_xlabel("Mean Parameter Delta vs. Baseline")
        ax.set_title("Evidence Sensitivity Tornado Chart")
        _add_chart_block(
            story,
            styles,
            title="Visualization 1: Evidence Sensitivity Tornado Chart",
            description="Shows statistically supported parameter shifts produced by each signal category against an overrides-off baseline.",
            fig=fig,
        )

    pts = arch.get("points") or []
    if pts:
        fig, ax = plt.subplots(figsize=(6.4, 2.8))
        ax.scatter(
            [p["horizon_years"] for p in pts],
            [p["productivity_multiplier"] for p in pts],
            c="#4f46e5",
            alpha=0.85,
        )
        ax.set_xlabel("Horizon Years")
        ax.set_ylabel("Productivity Multiplier")
        ax.set_title("Scenario Archetypes Map")
        _add_chart_block(
            story,
            styles,
            title="Visualization 2: Scenario Archetypes Map",
            description="Maps clustered scenario archetypes across horizon years and productivity multiplier to reveal empty regions of possibility space.",
            fig=fig,
        )

    if arch.get("archetypes"):
        t_rows = [["Cluster", "Archetype Label", "Scenarios"]]
        for a in arch["archetypes"][:8]:
            t_rows.append([str(a.get("cluster_id")), str(a.get("label") or ""), str(a.get("count") or 0)])
        story.append(_styled_table(t_rows, col_widths=[0.8 * inch, 4.5 * inch, 1.0 * inch]))


_SECTION_BUILDERS = {
    "dashboard": _build_dashboard_section,
    "experiments": _build_experiments_section,
    "scenarios": _build_scenarios_section,
    "signals": _build_signals_section,
    "evolution": _build_evolution_section,
    "analysis": _build_analysis_section,
}


def generate_pdf_report(
    output_path: str | Path,
    *,
    ctx: Optional[ServiceContext] = None,
    db_path: Optional[str | Path] = None,
    sections: Optional[Sequence[str]] = None,
    title: str = "OASIOS Observatory Research Report",
) -> Path:
    """Generate a PDF report containing either selected individual sections or the full report."""
    chosen = [s.strip().lower() for s in (sections or REPORT_SECTIONS) if s.strip()]
    for sec in chosen:
        if sec not in _SECTION_BUILDERS:
            raise ValueError(f"Unsupported report section: {sec!r}. Valid: {REPORT_SECTIONS}")

    owns_ctx = ctx is None
    active_ctx = ctx if ctx is not None else open_services(db_path=db_path, with_ollama=False)

    try:
        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)

        base_styles = getSampleStyleSheet()
        styles = {
            "Title": ParagraphStyle("ReportTitle", parent=base_styles["Title"], fontSize=18, textColor=colors.HexColor("#0f172a"), spaceAfter=6),
            "SectionHeading": ParagraphStyle("SecHead", parent=base_styles["Heading2"], fontSize=13, textColor=colors.HexColor("#1e3a8a"), spaceBefore=10, spaceAfter=6),
            "SubHeading": ParagraphStyle("SubHead", parent=base_styles["Heading3"], fontSize=10.5, textColor=colors.HexColor("#1f2937"), spaceBefore=6, spaceAfter=3),
            "Body": ParagraphStyle("BodyText", parent=base_styles["BodyText"], fontSize=9.5, leading=13, spaceAfter=6),
            "Caption": ParagraphStyle("VizCaption", parent=base_styles["BodyText"], fontSize=8.5, leading=11.5, textColor=colors.HexColor("#475569"), spaceAfter=4),
        }

        story: list[Any] = [
            Paragraph(title, styles["Title"]),
            Paragraph(
                f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} | "
                f"Database: {active_ctx.db_path.name} | Sections: {', '.join(chosen)}",
                styles["Caption"],
            ),
            Spacer(1, 0.15 * inch),
        ]

        for idx, sec_name in enumerate(chosen):
            if idx > 0:
                story.append(PageBreak())
            _SECTION_BUILDERS[sec_name](active_ctx, story, styles)

        doc = SimpleDocTemplate(
            str(out_file),
            pagesize=letter,
            leftMargin=0.75 * inch,
            rightMargin=0.75 * inch,
            topMargin=0.7 * inch,
            bottomMargin=0.7 * inch,
        )
        doc.build(story)
        return out_file
    finally:
        if owns_ctx:
            active_ctx.close()
