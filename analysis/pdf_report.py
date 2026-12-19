"""OASIOS — Modular PDF Report Generator (Individual Pages or Full Observatory Report)."""

from __future__ import annotations

import io
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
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

from analysis.evidence_sensitivity import compare_reviewed_vs_full_sensitivity
from analysis.model_filter import summarize_model_cohorts
from interface import (
    ServiceContext,
    analysis_view,
    evolution_view,
    experiment_view,
    open_services,
    scenario_view,
    signal_view,
)
from signal_intelligence.connectors.credibility import (
    ASI_TAXONOMY_CATEGORIES,
    count_corroboration_by_group,
)

REPORT_SECTIONS: tuple[str, ...] = (
    "dashboard",
    "experiments",
    "scenarios",
    "signals",
    "evolution",
    "analysis",
    "claims",
    "indicators",
    "hypotheses",
    "trends",
    "signposts",
    "releases",
    "stress_test",
    "multi_asi_exploration",
    "workbench",
)

REPORT_TYPES: dict[str, tuple[str, ...]] = {
    "monitoring": (
        "dashboard",
        "signals",
        "indicators",
        "trends",
        "claims",
        "signposts",
        "releases",
    ),
    "study": (
        "experiments",
        "scenarios",
        "evolution",
        "analysis",
        "hypotheses",
        "stress_test",
        "multi_asi_exploration",
    ),
    "full": REPORT_SECTIONS,
}


def _get_git_provenance(repo_root: Optional[Path] = None) -> dict[str, Any]:
    from analysis.report_model.builders.provenance import get_git_provenance

    return get_git_provenance(repo_root)


def _file_sha256_short(path: Path) -> str:
    from analysis.report_model.builders.provenance import file_sha256_short

    return file_sha256_short(path)


def _format_model_cohorts(cohorts: dict[str, dict[str, int]]) -> str:
    if not cohorts:
        return "none"
    parts = []
    for m_name, c in cohorts.items():
        parts.append(
            f"{m_name}: pinned={c['pinned']}, latest={c['unpinned_latest']}, unspec={c['unpinned_missing']}"
        )
    return "; ".join(parts)


def _fig_to_image(fig: Any, width_in: float = 6.3, height_in: float = 2.8) -> Image:
    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return Image(buf, width=width_in * inch, height=height_in * inch)


_CELL_STYLE = ParagraphStyle(
    "AutoTableCell",
    parent=getSampleStyleSheet()["BodyText"],
    fontSize=7.5,
    leading=9.5,
    spaceAfter=0,
)
_HDR_STYLE = ParagraphStyle(
    "AutoTableHdr",
    parent=getSampleStyleSheet()["BodyText"],
    fontName="Helvetica-Bold",
    fontSize=7.5,
    leading=9.5,
    textColor=colors.white,
    spaceAfter=0,
)


def _styled_table(
    rows: list[list[Any]], col_widths: Optional[list[float]] = None
) -> Table:
    wrapped_rows: list[list[Any]] = []
    for r_idx, row in enumerate(rows):
        wrow: list[Any] = []
        for cell in row:
            if isinstance(cell, str) and len(cell) > 10:
                st = _HDR_STYLE if r_idx == 0 else _CELL_STYLE
                safe = (
                    cell.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                )
                wrow.append(Paragraph(safe, st))
            else:
                wrow.append(cell)
        wrapped_rows.append(wrow)
    tbl = Table(wrapped_rows, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3a5f")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#f4f6f9")],
                ),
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


_CURRENT_TRACKER: Any = None


def _add_chart_block(
    story: list[Any],
    styles: dict[str, Any],
    *,
    title: str,
    description: str,
    fig: Any,
) -> None:
    import re as _re

    from analysis.pdf_report_sections import tag_toc_flowable

    clean_title = _re.sub(
        r"^(?:Visualization|Figure)\s*(?:\d+\s*)?:\s*", "", str(title)
    ).strip()
    if _CURRENT_TRACKER is not None:
        fnum = _CURRENT_TRACKER.next_figure()
        cap_text = f"Figure {fnum}: {clean_title}"
        head_p = tag_toc_flowable(
            Paragraph(cap_text, styles["SubHeading"]),
            "figure",
            f"{fnum}. {clean_title}",
        )
    else:
        head_p = Paragraph(title, styles["SubHeading"])
    img = _fig_to_image(fig)
    img._oasios_alt_text = f"{clean_title}: {description}"
    story.append(head_p)
    story.append(Paragraph(description, styles["Caption"]))
    story.append(img)
    story.append(Spacer(1, 0.14 * inch))


def _collect_report_versions(
    ctx: ServiceContext, all_scenarios: Optional[Sequence[dict[str, Any]]] = None
) -> dict[str, str]:
    from analysis.report_model.builders.provenance import collect_report_versions

    return collect_report_versions(ctx, all_scenarios)


def _build_provenance_header(
    ctx: ServiceContext,
    story: list[Any],
    styles: dict[str, Any],
    *,
    sections: Sequence[str],
    reviewed_only: bool,
    git_info: dict[str, Any],
) -> None:
    from analysis.pdf_report_sections import wrap_long_token
    from analysis.report_model.builders.provenance import build_provenance_bundle

    meta, extras = build_provenance_bundle(
        ctx,
        sections=sections,
        reviewed_only=reviewed_only,
        git_info=git_info,
    )
    cohorts = extras["cohorts"]
    integrity = extras["integrity"]
    snap_id_str = wrap_long_token(extras["snap_id_str"])

    prov_rows = [
        ["Provenance Field", "Value", "Provenance Field", "Value"],
        [
            "Git Commit",
            meta.git_commit,
            "Database SHA-256",
            extras["db_sha_display"],
        ],
        [
            "Application Version",
            f"v{meta.version}",
            "Schema / Migration",
            meta.schema_level,
        ],
        [
            "Report Scope",
            meta.scope,
            "Influence Model",
            meta.influence_model_version,
        ],
        [
            "Consistency Matrix",
            Paragraph(meta.consistency_matrix_version, styles["Cell"]),
            "Prompt Version(s)",
            Paragraph(meta.prompt_versions, styles["Cell"]),
        ],
        [
            "Model Cohorts (digest != latest)",
            Paragraph(_format_model_cohorts(cohorts), styles["Cell"]),
            "Integrity Audit",
            Paragraph(
                f"stale={integrity['stale_running_count']}, pending/canc={integrity['pending_or_cancelled_count']}, "
                f"orphan_psets={integrity['parameter_sets_without_scenarios_count']}",
                styles["Cell"],
            ),
        ],
        [
            "Sections",
            ", ".join(extras["sections"]),
            "Generated (UTC)",
            extras["gen_ts"],
        ],
        [
            "Snapshot ID",
            Paragraph(snap_id_str, styles["Cell"]),
            "Snapshot Hash",
            f"{extras['snap_hash_str']} (n={extras['snap_count_str']}, {extras['snap_created_str']})",
        ],
    ]
    story.append(
        _styled_table(
            prov_rows, col_widths=[1.25 * inch, 1.9 * inch, 1.25 * inch, 1.9 * inch]
        )
    )
    unique_sids = extras["reg_warning_sids"]
    if unique_sids:
        story.append(
            Paragraph(
                f"Registry Warning: {len(unique_sids)} reviewed source(s) have missing terms_url or conditional license mismatch ("
                + ", ".join(unique_sids[:10])
                + ").",
                styles["Caption"],
            )
        )
    story.append(Spacer(1, 0.15 * inch))


def _build_dashboard_section(
    ctx: ServiceContext,
    story: list[Any],
    styles: dict[str, Any],
    *,
    reviewed_only: bool = True,
) -> None:
    from analysis.report_model.builders.dashboard import build_dashboard_bundle

    dash_bundle = build_dashboard_bundle(ctx, reviewed_only=reviewed_only)
    ov = dash_bundle["ov"]
    counts = dash_bundle["counts"]
    telem = dash_bundle["telem"]
    integrity = dash_bundle["integrity"]
    sig_count = dash_bundle["sig_count"]

    story.append(Paragraph("1. OASIOS Observatory Overview", styles["SectionHeading"]))
    story.append(
        Paragraph(
            f"Summarizes n={counts['experiments']} experiments, n={counts['parameter_sets']} active parameter sets, "
            f"n={counts['scenarios_total']} active scenarios ({counts['scenarios_validated']} well-formed, "
            f"{counts['scenarios_rejected']} rejected), and n={sig_count} signals in active scope. "
            "Note: 'Well-formed' indicates schema, semantic, and parameter-contract consistency rather than empirical truth.",
            styles["Body"],
        )
    )
    kpi_rows = [
        ["Metric", "Value", "Metric", "Value"],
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
        [
            "Default Model",
            ov["model"],
            "Process RSS (MB)",
            (
                "n/a (snapshot)"
                if getattr(ctx, "_pinned_to_snapshot", False)
                else f"{telem.get('process_rss_mb', 0.0):.1f}"
            ),
        ],
    ]
    story.append(
        _styled_table(
            kpi_rows, col_widths=[1.6 * inch, 1.5 * inch, 1.7 * inch, 1.5 * inch]
        )
    )
    story.append(Spacer(1, 0.12 * inch))

    exp_status = integrity.get("experiments_by_status") or {}
    if exp_status:
        status_str = ", ".join(f"{k}={v}" for k, v in sorted(exp_status.items()))
        story.append(
            Paragraph(
                f"Experiment Integrity: {status_str} | Stale running: {integrity['stale_running_count']} | "
                f"Parameter sets without scenarios: {integrity['parameter_sets_without_scenarios_count']} | "
                f"Genetic experiments without generations: {integrity['genetic_without_generations_count']}.",
                styles["Caption"],
            )
        )

    recent = ov.get("recent_experiments") or []
    if recent:
        total_exps = counts["experiments"]
        shown = min(8, len(recent))
        story.append(
            Paragraph(
                f"Recent Experiments (showing {shown} of n={total_exps})",
                styles["SubHeading"],
            )
        )
        t_rows = [["Run ID", "Experiment", "Method", "Status", "Seed", "Created"]]
        for r in recent[:8]:
            lbl = f"{r.get('name') or 'Experiment'} [{r.get('generation_method') or ''}, seed={r.get('random_seed')}]"
            t_rows.append(
                [
                    str(r.get("id") or "")[:8],
                    Paragraph(lbl, styles["Cell"]),
                    str(r.get("generation_method") or ""),
                    str(r.get("status") or ""),
                    str(r.get("random_seed") or ""),
                    str(r.get("created_at") or "")[:19],
                ]
            )
        story.append(
            _styled_table(
                t_rows,
                col_widths=[
                    0.65 * inch,
                    2.0 * inch,
                    0.9 * inch,
                    0.75 * inch,
                    0.55 * inch,
                    1.45 * inch,
                ],
            )
        )

    # Tool Health subsection (kept separate from world signal indicators)
    weekly_cov = (
        ctx.collection.get_weekly_coverage(weeks=8)
        if hasattr(ctx, "collection") and ctx.collection is not None
        else []
    )
    open_alerts = (
        ctx.collection.get_alerts(status="open")
        if hasattr(ctx, "collection") and ctx.collection is not None
        else []
    )
    story.append(Spacer(1, 0.12 * inch))
    story.append(
        Paragraph(
            "Tool Health: Collection Coverage & Open Alerts", styles["SubHeading"]
        )
    )
    story.append(
        Paragraph(
            f"Operational scraper health (separate from world signal indicators): "
            f"{len(weekly_cov)} source-week coverage rows and {len(open_alerts)} open collection alert(s).",
            styles["Body"],
        )
    )
    if weekly_cov:
        cov_rows = [
            [
                "Source",
                "ISO Week",
                "Runs",
                "Fetched",
                "Kept",
                "Anomaly",
                "Source Events",
            ]
        ]
        for c in weekly_cov[:20]:
            ev_desc = (
                "; ".join(
                    f"{ev.get('event_type')}: {ev.get('description')}"
                    for ev in (c.get("events") or [])
                )
                or "none"
            )
            cov_rows.append(
                [
                    str(c.get("source_id") or ""),
                    str(c.get("iso_week") or ""),
                    str(c.get("run_count") or 0),
                    str(c.get("items_fetched") or 0),
                    str(c.get("items_kept") or 0),
                    "FLAG" if c.get("anomaly_flag") else "ok",
                    Paragraph(ev_desc, styles["Cell"]),
                ]
            )
        story.append(
            _styled_table(
                cov_rows,
                col_widths=[
                    1.0 * inch,
                    0.8 * inch,
                    0.5 * inch,
                    0.6 * inch,
                    0.55 * inch,
                    0.65 * inch,
                    2.2 * inch,
                ],
            )
        )
    if open_alerts:
        alert_rows = [["Source", "Type", "Severity", "Message", "Created"]]
        for a in open_alerts[:15]:
            alert_rows.append(
                [
                    str(a.get("source_id") or ""),
                    str(a.get("alert_type") or ""),
                    str(a.get("severity") or ""),
                    Paragraph(str(a.get("message") or ""), styles["Cell"]),
                    str(a.get("created_at") or "")[:19],
                ]
            )
        story.append(Spacer(1, 0.08 * inch))
        story.append(
            _styled_table(
                alert_rows,
                col_widths=[1.0 * inch, 1.0 * inch, 0.7 * inch, 2.4 * inch, 1.2 * inch],
            )
        )


def _build_experiments_section(
    ctx: ServiceContext,
    story: list[Any],
    styles: dict[str, Any],
    *,
    reviewed_only: bool = True,
) -> None:
    rows = sorted(
        experiment_view.load_experiments_overview(ctx),
        key=lambda r: (str(r.get("created_at") or ""), str(r.get("id") or "")),
        reverse=True,
    )
    story.append(Paragraph("2. Experiments Summary", styles["SectionHeading"]))
    story.append(
        Paragraph(
            f"Tracks all n={len(rows)} configured OASIOS experiments, generation methods, random seeds, "
            "and well-formed scenario yields.",
            styles["Body"],
        )
    )
    if rows:
        by_method = Counter(str(r.get("generation_method") or "unknown") for r in rows)
        fig, ax = plt.subplots(figsize=(6.4, 2.7))
        labels = sorted(by_method.keys())
        vals = [by_method[k] for k in labels]
        ax.bar(labels, vals, color=["#2563eb", "#059669", "#d97706"][: len(labels)])
        ax.set_ylabel("Experiments")
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        ax.set_title(f"Experiments by Generation Method (n={len(rows)})")
        _add_chart_block(
            story,
            styles,
            title=f"Visualization: Experiments by Generation Method (n={len(rows)})",
            description="Compares the number of speculative, evidence-based, and genetic experiments executed in this database.",
            fig=fig,
        )

        t_rows = [
            [
                "Run ID",
                "Experiment",
                "Method",
                "Status",
                "Seed",
                "Well-formed",
                "Rejected",
            ]
        ]
        display_rows = list(rows[:14])
        seen_ids = {r.get("id") for r in display_rows}
        for r in rows[14:]:
            if (
                int(r.get("scenarios_rejected") or 0) > 0
                and r.get("id") not in seen_ids
            ):
                display_rows.append(r)
                seen_ids.add(r.get("id"))
        for r in display_rows:
            lbl = f"{r.get('name') or 'Experiment'} [{r.get('generation_method') or ''}, seed={r.get('random_seed')}]"
            t_rows.append(
                [
                    str(r.get("id") or "")[:8],
                    Paragraph(lbl, styles["Cell"]),
                    str(r.get("generation_method") or ""),
                    str(r.get("status") or ""),
                    str(r.get("random_seed") or ""),
                    str(r.get("scenarios_validated") or 0),
                    str(r.get("scenarios_rejected") or 0),
                ]
            )
        story.append(
            _styled_table(
                t_rows,
                col_widths=[
                    0.65 * inch,
                    1.9 * inch,
                    0.95 * inch,
                    0.75 * inch,
                    0.55 * inch,
                    0.8 * inch,
                    0.7 * inch,
                ],
            )
        )
        if len(rows) > len(display_rows):
            story.append(
                Paragraph(
                    f"Showing {len(display_rows)} of {len(rows)} experiments (including any with rejected scenarios).",
                    styles["Caption"],
                )
            )
    else:
        story.append(Paragraph("No experiments recorded yet.", styles["Body"]))


def _build_scenarios_section(
    ctx: ServiceContext,
    story: list[Any],
    styles: dict[str, Any],
    *,
    reviewed_only: bool = True,
) -> None:
    rows = scenario_view.load_scenarios_list(ctx)
    rows.sort(
        key=lambda r: (str(r.get("created_at") or ""), str(r.get("id") or "")),
        reverse=True,
    )
    viz = scenario_view.build_scenario_visualizations(rows)
    cohorts = summarize_model_cohorts(rows)

    from analysis.canonical_counts import (
        deduplicate_replicate_scenarios,
        get_canonical_scenario_counts,
    )

    _sc_counts = get_canonical_scenario_counts(ctx)
    _rep = deduplicate_replicate_scenarios(
        ctx.scenarios.get_all(), ctx.parameters.get_all(), include_replicates=False
    )
    story.append(
        Paragraph("3. Scenarios & Trajectory Distributions", styles["SectionHeading"])
    )
    story.append(
        Paragraph(
            f"Canonical counts: total={_sc_counts['total']}, well-formed={_sc_counts['well_formed']}, "
            f"rejected={_sc_counts['rejected']} | Effective n (excluding {_rep['replicate_count']} replicate(s) "
            f"with identical parameter sets across repeated seeds): {_rep['effective_n']}.",
            styles["Caption"],
        )
    )
    story.append(
        Paragraph(
            f"Summarizes n={len(rows)} active scenarios (model cohorts with pinned = digest/tag != 'latest': "
            f"{_format_model_cohorts(cohorts)}). Horizon and takeoff values are loaded from persisted scenario and parameter records.",
            styles["Body"],
        )
    )

    # Chart 1: Validation status by method
    status_by_method = viz.get("status_by_method") or []
    if status_by_method:
        m_totals: Counter[str] = Counter()
        for r in status_by_method:
            m_totals[r["generation_method"]] += int(r["count"])
        fig, ax = plt.subplots(figsize=(6.4, 2.7))
        methods = sorted(m_totals.keys())
        ax.bar(methods, [m_totals[m] for m in methods], color="#1d4ed8")
        ax.set_ylabel("Scenarios")
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        ax.set_title(f"Scenarios by Generation Method (n={len(rows)})")
        _add_chart_block(
            story,
            styles,
            title=f"Visualization 1: Scenarios by Generation Method (n={len(rows)})",
            description="Compares active scenario counts produced by speculative, evidence-based, and genetic pathways.",
            fig=fig,
        )

    h_rows = viz.get("horizon_distribution") or []
    h_vals = [float(r["target_horizon_years"]) for r in h_rows]
    if h_vals:
        fig, ax = plt.subplots(figsize=(6.4, 2.7))
        ax.hist(
            h_vals,
            bins=min(10, max(3, len(set(h_vals)))),
            color="#0284c7",
            edgecolor="white",
        )
        ax.set_xlabel("Horizon Years")
        ax.set_ylabel("Count")
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        ax.set_title(f"AI Capability Horizon Distribution (n={len(h_vals)})")
        _add_chart_block(
            story,
            styles,
            title=f"Visualization 2: Horizon Years Distribution (n={len(h_vals)})",
            description="Shows how tightly or broadly scenarios cluster around estimated years to ASI emergence.",
            fig=fig,
        )

    if rows:
        t_rows = [["Title", "Method", "Status", "Horizon (y)", "Model", "Seed"]]
        scen_display = rows[:14]
        for r in scen_display:
            h_val = (
                r.get("target_horizon_years")
                if r.get("target_horizon_years") is not None
                else r.get("horizon_years")
            )
            horizon_str = (
                f"{int(h_val)}" if isinstance(h_val, (int, float)) else str(h_val)
            )
            raw_status = str(r.get("validation_status") or r.get("status") or "draft")
            status_str = "well-formed" if raw_status == "validated" else raw_status
            m_str = f"{r.get('model_name') or 'unspecified'} ({r.get('model_version') or 'unpinned'})"
            t_rows.append(
                [
                    Paragraph(str(r.get("title") or "Untitled"), styles["Cell"]),
                    str(r.get("generation_method") or ""),
                    status_str,
                    horizon_str,
                    Paragraph(m_str, styles["Cell"]),
                    str(r.get("random_seed") or ""),
                ]
            )
        story.append(
            _styled_table(
                t_rows,
                col_widths=[
                    2.05 * inch,
                    0.9 * inch,
                    0.8 * inch,
                    0.7 * inch,
                    1.3 * inch,
                    0.55 * inch,
                ],
            )
        )
        if len(rows) > len(scen_display):
            story.append(
                Paragraph(
                    f"Showing {len(scen_display)} of {len(rows)} active scenarios.",
                    styles["Caption"],
                )
            )


def _build_signals_section(
    ctx: ServiceContext,
    story: list[Any],
    styles: dict[str, Any],
    *,
    reviewed_only: bool = True,
) -> None:
    data = signal_view.load_signals_overview(ctx, reviewed_only=reviewed_only)
    viz = signal_view.build_signal_visualizations(data)
    wsa = data.get("weak_signal_analytics") or {}
    all_scoped_signals = ctx.signals.get_all(
        include_excluded=False, reviewed_only=reviewed_only
    )

    n_sigs = data["filtered_count"]
    class_counts = data.get("classification_counts") or {}
    unclass_n = int(class_counts.get("unclassified", 0))
    unclass_pct = round((100.0 * unclass_n / n_sigs), 1) if n_sigs else 0.0
    against_n = sum(
        1
        for s in all_scoped_signals
        if str(
            s.get("evidence_direction")
            or (s.get("metadata") or {}).get("evidence_direction")
            or ""
        )
        .strip()
        .lower()
        == "against"
    )
    against_pct = round((100.0 * against_n / n_sigs), 1) if n_sigs else 0.0
    against_text = (
        f"evidence_direction='against': n={against_n} ({against_pct}%)"
        if against_n > 0
        else "evidence_direction='against': n=0 (0.0%; none marked against by current rules)"
    )

    from analysis.canonical_counts import summarize_signals_without_effect

    no_eff = summarize_signals_without_effect(
        ctx.signals.get_all(reviewed_only=reviewed_only)
    )
    story.append(
        Paragraph("4. Weak Signal Intelligence & Analytics", styles["SectionHeading"])
    )
    story.append(
        Paragraph(
            f"Influence-Model Mapping: {no_eff['no_effect_count']}/{no_eff['total_signals']} signal(s) "
            f"have no parameter delta ({'; '.join(f'{k}: {v}' for k, v in no_eff['by_reason'].items()) or 'all mapped'}).",
            styles["Caption"],
        )
    )
    story.append(
        Paragraph(
            f"Covers n={n_sigs} signals (scope={'reviewed_only' if reviewed_only else 'full_corpus'}; "
            f"unclassified: n={unclass_n} ({unclass_pct}%); {against_text}; unique stories after repost dedup: {wsa.get('unique_stories', 0)}).",
            styles["Body"],
        )
    )

    # Show ALL 15 taxonomy categories (including zeros) + unclassified if > 0
    full_cats = list(ASI_TAXONOMY_CATEGORIES)
    if unclass_n > 0:
        full_cats.append("unclassified")
    cat_vals = [int(class_counts.get(cat, 0)) for cat in full_cats]

    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.barh(full_cats, cat_vals, color="#0f766e")
    ax.set_xlabel("Signals")
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.tick_params(axis="y", labelsize=7.5)
    ax.set_title(f"15-Category Taxonomy Distribution (incl. zeros, n={n_sigs})")
    _add_chart_block(
        story,
        styles,
        title=f"Visualization 1: 15-Category Taxonomy Distribution (n={n_sigs}, unclassified={unclass_n} [{unclass_pct}%])",
        description="Displays all 15 ASI taxonomy categories (including zero-count categories) plus unclassified fallback.",
        fig=fig,
    )

    src_dist = viz.get("source_breakdown") or []
    if src_dist:
        fig, ax = plt.subplots(figsize=(6.4, 2.7))
        ax.bar(
            [r["source_name"][:14] for r in src_dist[:10]],
            [r["count"] for r in src_dist[:10]],
            color="#0369a1",
        )
        ax.set_ylabel("Signals")
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        ax.set_title(f"Signal Source Breakdown (n={n_sigs})")
        plt.setp(ax.get_xticklabels(), rotation=25, ha="right", fontsize=7)
        _add_chart_block(
            story,
            styles,
            title=f"Visualization 2: Source Breakdown (n={n_sigs})",
            description="Shows signal volume across external connectors and feeds to highlight source diversity or single-source bias.",
            fig=fig,
        )

    scatter = viz.get("relevance_confidence_scatter") or []
    if scatter:
        fig, ax = plt.subplots(figsize=(6.4, 2.7))
        ax.scatter(
            [r["relevance_score"] for r in scatter],
            [r["classification_confidence"] for r in scatter],
            c="#b45309",
            alpha=0.8,
        )
        ax.set_xlabel("Relevance Score")
        ax.set_ylabel("Classification Confidence")
        ax.set_title(f"Relevance vs. Classification Confidence (n={len(scatter)})")
        _add_chart_block(
            story,
            styles,
            title=f"Visualization 3: Relevance vs. Classification Confidence (n={len(scatter)})",
            description="Plots signal relevance against rule-based classification confidence (distinct from empirical evidence confidence).",
            fig=fig,
        )

    # Corroboration details (symmetric matching partners & match reasons)
    corrob_groups = count_corroboration_by_group(all_scoped_signals)
    corroborated = [v for v in corrob_groups.values() if v.get("corroborated")]
    story.append(
        Paragraph(
            f"Corroborated Signal Groups (n={len(corroborated)})", styles["SubHeading"]
        )
    )
    if corroborated:
        p_rows = [["Signal (Source)", "Title", "Matching Partners & Match Reason"]]
        for grp in corroborated:
            for mem in grp.get("members") or []:
                partners_str = "; ".join(
                    f"[{p['source']}] {p['title'][:45]} ({p['match_reason']})"
                    for p in (mem.get("partners") or [])
                )
                p_rows.append(
                    [
                        mem["source"],
                        Paragraph(mem["title"], styles["Cell"]),
                        Paragraph(partners_str or "cluster member", styles["Cell"]),
                    ]
                )
        story.append(
            _styled_table(p_rows, col_widths=[1.0 * inch, 2.3 * inch, 3.0 * inch])
        )
        story.append(Spacer(1, 0.1 * inch))
    else:
        story.append(
            Paragraph(
                "No corroborated multi-group stories in the current scope.",
                styles["Caption"],
            )
        )

    if data.get("source_coverage"):
        story.append(
            Paragraph("Source Coverage & Corroboration Report", styles["SubHeading"])
        )
        c_rows = [["Source", "Access", "Total", "Unique Groups", "Corroborated"]]
        for r in data["source_coverage"][:14]:
            c_rows.append(
                [
                    str(r.get("source") or ""),
                    str(r.get("access_class") or ""),
                    str(r.get("total_signals") or 0),
                    str(r.get("unique_groups") or 0),
                    str(r.get("corroborated_groups") or 0),
                ]
            )
        story.append(
            _styled_table(
                c_rows,
                col_widths=[1.8 * inch, 1.0 * inch, 1.0 * inch, 1.2 * inch, 1.3 * inch],
            )
        )


def _build_evolution_section(
    ctx: ServiceContext,
    story: list[Any],
    styles: dict[str, Any],
    *,
    reviewed_only: bool = True,
) -> None:
    ov = evolution_view.load_evolution_overview(ctx)
    exps = sorted(
        ov.get("genetic_experiments") or [],
        key=lambda e: (str(e.get("created_at") or ""), str(e.get("id") or "")),
    )
    story.append(Paragraph("5. Genetic Algorithm Evolution", styles["SectionHeading"]))
    story.append(
        Paragraph(
            f"Summarizes n={len(exps)} genetic evolution experiments, tracking the fixed-objective multi-criteria "
            "fitness score (normalized Gower diversity, balance, and consistency) across integer generations.",
            styles["Body"],
        )
    )

    runs_with_gens: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    for exp in exps:
        detail = evolution_view.load_evolution_overview(
            ctx, experiment_id=str(exp["id"])
        )
        gens = sorted(
            detail.get("generations") or [],
            key=lambda g: int(g.get("generation_number", 0)),
        )
        if gens:
            runs_with_gens.append((exp, gens))

    if runs_with_gens:
        fig, ax = plt.subplots(figsize=(6.4, 2.8))
        palette = ["#16a34a", "#2563eb", "#d97706", "#7c3aed", "#dc2626"]
        for idx, (exp, gens) in enumerate(runs_with_gens[:6]):
            col = palette[idx % len(palette)]
            xs = [int(g.get("generation_number", i)) for i, g in enumerate(gens)]
            run_lbl = f"{str(exp.get('name') or 'run')[:18]} ({str(exp.get('id'))[:6]})"
            ax.plot(
                xs,
                [float(g.get("best_fitness", 0.0)) for g in gens],
                marker="o",
                label=f"{run_lbl} best",
                color=col,
            )
            ax.plot(
                xs,
                [float(g.get("mean_fitness", 0.0)) for g in gens],
                linestyle="--",
                alpha=0.7,
                color=col,
            )
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        ax.set_xlabel("Generation (integer)")
        ax.set_ylabel("Fixed-Objective Fitness Score")
        ax.set_title(
            f"Evolutionary Fitness Trajectories (n={len(runs_with_gens)} runs with generations)"
        )
        ax.legend(fontsize=7, loc="best")
        _add_chart_block(
            story,
            styles,
            title=f"Visualization: Evolutionary Fitness Trajectories (n={len(runs_with_gens)} runs)",
            description="Tracks best (solid) and mean (dashed) fixed-objective fitness scores across integer generations for all persisted genetic runs.",
            fig=fig,
        )
    else:
        story.append(
            Paragraph(
                f"No persisted generation trajectories available across n={len(exps)} genetic experiments.",
                styles["Body"],
            )
        )


def _build_analysis_section(
    ctx: ServiceContext,
    story: list[Any],
    styles: dict[str, Any],
    *,
    reviewed_only: bool = True,
) -> None:
    data = analysis_view.load_analysis_overview(ctx)
    arch = data.get("archetypes") or {}
    cov = arch.get("coverage") or {}
    all_signals = ctx.signals.get_all(include_excluded=False, reviewed_only=False)
    all_scenarios = ctx.scenarios.get_all(include_excluded=False)
    cohorts = summarize_model_cohorts(all_scenarios)
    comp_sens = compare_reviewed_vs_full_sensitivity(
        all_signals, all_scenarios, target_model="Gemma3:4b"
    )
    active_sens = (
        comp_sens["reviewed_only"] if reviewed_only else comp_sens["full_corpus"]
    )
    inf_ver = ctx.config.get("evidence_influence.version", "1.0.0")

    story.append(
        Paragraph(
            "6. Comparative, Archetype & Sensitivity Analysis", styles["SectionHeading"]
        )
    )
    expl_note = (
        f" {comp_sens['exploratory_reason']}" if comp_sens.get("exploratory") else ""
    )
    story.append(
        Paragraph(
            f"Evaluates Step 19 evidence sensitivity using persisted corpus signals (influence model v{inf_ver}, "
            f"n_seeds={active_sens.get('n_seeds', 5)}, scope={'reviewed_only' if reviewed_only else 'full_corpus'}, "
            f"dead_signals={active_sens.get('dead_signal_count', 0)}; model cohorts: {_format_model_cohorts(cohorts)}).{expl_note}",
            styles["Body"],
        )
    )

    tornado = active_sens.get("tornado_rows") or []
    if tornado:

        def _norm_d(r: dict[str, Any]) -> float:
            if r.get("normalized_delta") is not None:
                return float(r["normalized_delta"])
            span = float(r.get("parameter_range") or 1.0)
            return float(r.get("mean_delta") or 0.0) / (span if span > 0 else 1.0)

        top_t = sorted(tornado, key=lambda r: abs(_norm_d(r)), reverse=True)[:10]
        fig, ax = plt.subplots(figsize=(6.4, 3.0))
        labels = [
            f"{r['classification'][:16]}: {r['parameter'].split('.')[-1]}"
            for r in top_t
        ]
        deltas = [_norm_d(r) for r in top_t]
        ax.barh(
            labels, deltas, color=["#dc2626" if d < 0 else "#059669" for d in deltas]
        )
        ax.axvline(0.0, color="#334155", linewidth=0.8)
        ax.set_xlabel("Normalized Delta (Mean Delta / Parameter Range)")
        ax.set_title(
            f"Evidence Sensitivity Tornado (n_signals={active_sens.get('total_signals', 0)}, v{inf_ver})"
        )
        _add_chart_block(
            story,
            styles,
            title="Evidence Sensitivity Tornado Chart (Ranked by |Delta / Range|)",
            description="Ranks deterministic normalized influence-model deltas (|mean_delta / parameter_range|, not outcome-level sensitivity estimates) against an overrides-off baseline. "
            "Cohen's d and 95% CI are shown as n/a when variance across seeds is zero (deterministic effect) or n_seeds < 10.",
            fig=fig,
        )

        t_sens_rows = [
            [
                "Category",
                "Parameter",
                "Mean Delta",
                "95% CI",
                "Cohen's d",
                "Variance Note",
            ]
        ]
        for r in top_t:
            ci = r.get("ci_95")
            ci_str = f"[{ci[0]:+.4f}, {ci[1]:+.4f}]" if ci is not None else "n/a"
            d_val = r.get("cohens_d")
            d_str = f"{float(d_val):+.2f}" if d_val is not None else "n/a"
            t_sens_rows.append(
                [
                    str(r["classification"])[:20],
                    str(r["parameter"]).split(".")[-1],
                    f"{r['mean_delta']:+.4f}",
                    ci_str,
                    d_str,
                    Paragraph(str(r.get("variance_note") or ""), styles["Cell"]),
                ]
            )
        story.append(
            _styled_table(
                t_sens_rows,
                col_widths=[
                    1.35 * inch,
                    1.35 * inch,
                    0.75 * inch,
                    0.9 * inch,
                    0.6 * inch,
                    1.35 * inch,
                ],
            )
        )
        story.append(Spacer(1, 0.1 * inch))

    dead_cats = sorted(
        {
            c["classification"]
            for c in (active_sens.get("category_effects") or [])
            if c.get("is_dead")
        }
    )
    story.append(
        Paragraph(
            f"Dead categories (zero delta): {', '.join(dead_cats) if dead_cats else 'none'}. "
            "Note: categories absent from the reviewed-only chart (e.g., interpretability_and_control, "
            "open_source_and_proliferation, public_attention_and_trust) only contribute effects when unreviewed "
            "full-corpus signals are included.",
            styles["Caption"],
        )
    )

    story.append(
        Paragraph(
            "Step 19 Sensitivity: Reviewed-Only vs. Full Corpus (Corpus Signals)",
            styles["SubHeading"],
        )
    )
    rev_s = comp_sens["reviewed_only"]
    full_s = comp_sens["full_corpus"]

    def _top_eff_str(study: dict[str, Any]) -> str:
        te = study.get("top_effect")
        if not te:
            return "none"
        return f"{te['mean_delta']:+.4f} ({te['classification'][:14]} -> {te['parameter'].split('.')[-1]})"

    comp_rows = [
        [
            "Condition",
            "Signals (n)",
            "Dead Signals",
            "Top Effect (Mean Delta)",
            "Status",
        ],
        [
            "Reviewed-only",
            str(rev_s.get("total_signals", 0)),
            str(rev_s.get("dead_signal_count", 0)),
            Paragraph(_top_eff_str(rev_s), styles["Cell"]),
            "Exploratory (<30 pinned)" if comp_sens["exploratory"] else "Confirmatory",
        ],
        [
            "Full corpus (incl. unreviewed)",
            str(full_s.get("total_signals", 0)),
            str(full_s.get("dead_signal_count", 0)),
            Paragraph(_top_eff_str(full_s), styles["Cell"]),
            "Exploratory (<30 pinned)" if comp_sens["exploratory"] else "Confirmatory",
        ],
    ]
    story.append(
        _styled_table(
            comp_rows,
            col_widths=[1.5 * inch, 0.7 * inch, 0.75 * inch, 2.15 * inch, 1.2 * inch],
        )
    )
    story.append(
        Paragraph(
            "Why top effects may match across scopes: EvidenceParameterGenerator normalizes shifts by total category weight, "
            "so if reviewed_only contains >=1 signal in the highest-shift category with similar relevance/confidence, its per-category mean delta matches.",
            styles["Caption"],
        )
    )
    story.append(Spacer(1, 0.12 * inch))

    pts = arch.get("points") or []
    k_val = int(arch.get("k") or arch.get("cluster_count") or 0)
    story.append(
        Paragraph(
            f"Archetype Clustering: method={arch.get('method', 'k-means')}, k={k_val} "
            f"({arch.get('k_selection', 'silhouette maximization')}), silhouette={arch.get('silhouette_score', 0.0)}, "
            f"2-param space coverage={cov.get('covered_cells', 0)}/{cov.get('total_cells', 0)} cells. "
            "Clusters are k-means partitions in normalized [0,1] parameter space (not label groups), so cluster sizes "
            "remain stable unless underlying parameter distributions change.",
            styles["Body"],
        )
    )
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
        ax.set_title(
            f"Scenario Archetypes Map (n={len(pts)}, k={k_val}, silhouette={arch.get('silhouette_score', 0.0)})"
        )
        _add_chart_block(
            story,
            styles,
            title=f"Visualization 2: Scenario Archetypes Map (n={len(pts)})",
            description="Maps k-means scenario archetypes across horizon years and productivity multiplier to reveal empty regions of possibility space.",
            fig=fig,
        )

    if arch.get("archetypes"):
        t_rows = [["Cluster", "Archetype Label", "Cluster Size (n)"]]
        for a in arch["archetypes"][:8]:
            t_rows.append(
                [
                    str(a.get("cluster_id")),
                    Paragraph(str(a.get("label") or ""), styles["Cell"]),
                    str(a.get("count") or 0),
                ]
            )
        story.append(
            _styled_table(t_rows, col_widths=[0.8 * inch, 4.3 * inch, 1.2 * inch])
        )

    try:
        from analysis.claim_registry import evaluate_claim_registry

        claim_rep = evaluate_claim_registry(db_path=ctx.db_path)
        story.append(Spacer(1, 0.12 * inch))
        story.append(
            Paragraph(
                f"Research assertions (pinned={claim_rep['pinned_target_scenarios']}, "
                f"unpinned_latest={claim_rep['unpinned_latest_scenarios']}, "
                f"reviewed_signals={claim_rep['reviewed_signals']})",
                styles["SubHeading"],
            )
        )
        c_rows = [
            ["Claim", "Category", "Status", "Confirmatory Eligible", "Blocking Reason"]
        ]
        for cl in claim_rep["claims"]:
            c_rows.append(
                [
                    str(cl["claim_id"]),
                    str(cl["epistemic_category"]),
                    str(cl["status"]),
                    "Yes" if cl["eligible_for_confirmatory"] else "No",
                    Paragraph(
                        "; ".join(cl["blocking_reasons"]) or "None", styles["Cell"]
                    ),
                ]
            )
        story.append(
            _styled_table(
                c_rows,
                col_widths=[0.7 * inch, 1.6 * inch, 0.9 * inch, 1.0 * inch, 2.1 * inch],
            )
        )
    except Exception:
        pass

    try:
        from analysis.diversity import compare_matrix_before_and_after
        from parameter_engine.consistency_matrix import load_consistency_matrix

        matrix = load_consistency_matrix()
        cov = matrix.compute_coverage(existing_scenarios=ctx.scenarios.get_all())
        comp = compare_matrix_before_and_after(
            list(range(1000, 1012)), n_bootstrap=50, seed=42
        )
        story.append(Spacer(1, 0.12 * inch))
        story.append(
            Paragraph(
                "Tool Diagnostics: Morphological Consistency & Diversity Impact",
                styles["SubHeading"],
            )
        )
        from parameter_engine.consistency_matrix import (
            EXAMPLE_MATRIX_LABEL,
            is_example_matrix_version,
        )

        example_tag = (
            f" ({EXAMPLE_MATRIX_LABEL})"
            if is_example_matrix_version(cov.get("version"))
            else ""
        )
        story.append(
            Paragraph(
                f"Matrix v{cov['version']}{example_tag} excludes {cov['excluded_share']:.1%} of rated pairs "
                f"({cov['inconsistent_pairs']}/{cov['total_pairs']}); "
                f"{cov['existing_scenarios_inconsistent']}/{cov['existing_scenarios_checked']} existing scenarios are inconsistent. "
                f"{comp['tradeoff_note']}",
                styles["Body"],
            )
        )
        d_rows = [
            [
                "Diversity Metric",
                "Without Matrix (95% CI)",
                "With Matrix (95% CI)",
                "Delta",
            ]
        ]

        def _fmt_div_ci(ci_entry: dict[str, Any], n_val: int) -> str:
            if (
                ci_entry.get("suppressed")
                or ci_entry.get("ci_low") is None
                or ci_entry.get("ci_high") is None
            ):
                return (
                    f"{ci_entry['mean']:.3f} (n={n_val}; n too small for an interval)"
                )
            return f"{ci_entry['mean']:.3f} [{ci_entry['ci_low']:.3f}, {ci_entry['ci_high']:.3f}] (n={n_val})"

        for mk in ("mean_pairwise_gower", "pc_grid_occupied", "effective_archetypes"):
            b_ci = comp["without_matrix"]["confidence_intervals"][mk]
            a_ci = comp["with_matrix"]["confidence_intervals"][mk]
            d_rows.append(
                [
                    mk,
                    _fmt_div_ci(b_ci, comp["without_matrix"]["n"]),
                    _fmt_div_ci(a_ci, comp["with_matrix"]["n"]),
                    f"{comp['deltas'][mk]:+.3f}",
                ]
            )
        story.append(
            _styled_table(
                d_rows, col_widths=[1.65 * inch, 1.9 * inch, 1.9 * inch, 0.85 * inch]
            )
        )
    except Exception:
        pass


def _build_claims_section(
    ctx: ServiceContext,
    story: list[Any],
    styles: dict[str, Any],
    *,
    reviewed_only: bool = True,
) -> None:
    from forecasting.scoring import plot_calibration_curve, score_claims

    counts = (
        ctx.claims.get_claim_counts()
        if hasattr(ctx, "claims") and ctx.claims is not None
        else {"total": 0, "open": 0, "due": 0, "resolved": 0}
    )
    claims = (
        ctx.claims.list_claims(status="all")
        if hasattr(ctx, "claims") and ctx.claims is not None
        else []
    )
    ext_probs: dict[str, float] = {}
    if hasattr(ctx, "database") and ctx.database is not None:
        try:
            from database.repositories.external_forecast_repository import (
                ExternalForecastRepository,
            )

            matched = ExternalForecastRepository(
                ctx.database
            ).get_matched_external_probabilities()
            ext_probs = {k: float(v["probability"]) for k, v in matched.items()}
        except Exception:
            ext_probs = {}
    scored = score_claims(claims, external_probabilities=ext_probs or None)

    story.append(Paragraph("7. Claims and Calibration", styles["SectionHeading"]))
    story.append(
        Paragraph(
            f"Tracks {counts['total']} pre-registered short-horizon claims "
            f"(open={counts['open']}, due={counts['due']}, resolved={counts['resolved']}). "
            f"Probabilistic scored n={scored['n_resolved_probabilistic']}; "
            f"hit-only n={scored['n_resolved_hit_only']}; "
            f"excluded unresolved={scored['excluded_unresolved']}, "
            f"excluded non-binary={scored['excluded_non_binary']}.",
            styles["Body"],
        )
    )
    if scored.get("small_n_warning"):
        story.append(
            Paragraph(
                f"<b>Warning:</b> {scored['small_n_warning']}",
                styles["Body"],
            )
        )

    overall = scored.get("overall") or {}
    if overall.get("n", 0) > 0:
        story.append(
            Paragraph(
                f"Overall (n={overall['n']}): Brier={overall['brier_score']:.4f}, "
                f"Log={overall['log_score']:.4f}, Observed rate={overall['observed_rate']:.4f}. "
                f"LLM-assessed n={scored['llm_assessed']['n']}; "
                f"Human/External n={scored['human_and_external']['n']}.",
                styles["Body"],
            )
        )
        b_rows = [["Baseline", "Brier", "Log", "Brier Skill", "Log Skill"]]
        for b_name, b_vals in (overall.get("baselines") or {}).items():
            ss = (overall.get("skill_scores") or {}).get(b_name) or {}
            b_rows.append(
                [
                    b_name,
                    f"{b_vals['brier_score']:.4f}",
                    f"{b_vals['log_score']:.4f}",
                    (
                        f"{ss['brier_skill']:.4f}"
                        if ss.get("brier_skill") is not None
                        else "n/a"
                    ),
                    (
                        f"{ss['log_skill']:.4f}"
                        if ss.get("log_skill") is not None
                        else "n/a"
                    ),
                ]
            )
        story.append(
            _styled_table(
                b_rows,
                col_widths=[
                    1.6 * inch,
                    1.0 * inch,
                    1.0 * inch,
                    1.35 * inch,
                    1.35 * inch,
                ],
            )
        )

        # Slice summary (assessed_by, horizon, archetype) with n
        s_rows = [["Slice", "Group", "n", "Brier", "Log"]]
        for slice_name, groups in (scored.get("slices") or {}).items():
            for grp, vals in groups.items():
                s_rows.append(
                    [
                        slice_name,
                        grp,
                        str(vals["n"]),
                        (
                            f"{vals['brier_score']:.4f}"
                            if vals.get("brier_score") is not None
                            else "n/a"
                        ),
                        (
                            f"{vals['log_score']:.4f}"
                            if vals.get("log_score") is not None
                            else "n/a"
                        ),
                    ]
                )
        if len(s_rows) > 1:
            story.append(
                _styled_table(
                    s_rows,
                    col_widths=[
                        1.3 * inch,
                        1.8 * inch,
                        0.7 * inch,
                        1.25 * inch,
                        1.25 * inch,
                    ],
                )
            )

    rel = scored.get("reliability") or {}
    if rel.get("status") != "ok":
        story.append(
            Paragraph(
                f"Reliability curve: {rel.get('message', 'insufficient data')}",
                styles["Body"],
            )
        )
    else:
        rel_rows = [["Bin", "n", "Mean Prob", "Observed", "95% Wilson CI"]]
        for b in rel.get("bins") or []:
            rel_rows.append(
                [
                    f"[{b['bin_low']:.1f}, {b['bin_high']:.1f})",
                    str(b["count"]),
                    f"{b['mean_predicted']:.3f}",
                    f"{b['observed_frequency']:.3f}",
                    f"[{b['ci_low']:.3f}, {b['ci_high']:.3f}]",
                ]
            )
        story.append(
            Paragraph(
                f"Calibration intervals: {rel.get('uncertainty_label')}.",
                styles["Body"],
            )
        )
        story.append(
            _styled_table(
                rel_rows,
                col_widths=[1.2 * inch, 0.6 * inch, 1.2 * inch, 1.2 * inch, 2.1 * inch],
            )
        )
        plot_path = Path("reports") / "calibration_curve.png"
        rendered = plot_calibration_curve(rel, plot_path)
        if rendered is not None and rendered.exists():
            story.append(Image(str(rendered), width=4.8 * inch, height=3.6 * inch))

    hit_only = scored.get("hit_only") or {}
    if hit_only.get("n", 0) > 0:
        story.append(
            Paragraph(
                f"Non-probabilistic claims (hit/miss only, n={hit_only['n']}): "
                f"hits={hit_only['hits']}, misses={hit_only['misses']}.",
                styles["Body"],
            )
        )

    histories = scored.get("correction_histories") or []
    if histories:
        story.append(
            Paragraph(
                f"Resolution corrections recorded for {len(histories)} claim(s) "
                "(latest resolution used for scoring; prior rows retained).",
                styles["Body"],
            )
        )

    if claims:
        rows = [["ID", "Title", "Threshold", "Due Date", "Status", "Hash (SHA-256)"]]
        for c in claims[:25]:
            rows.append(
                [
                    str(c.get("id") or "")[:8],
                    Paragraph(str(c.get("title") or ""), styles["Cell"]),
                    f"{c.get('threshold_direction')} {c.get('threshold_value')} {c.get('threshold_unit')}",
                    str(c.get("resolution_date") or ""),
                    str(c.get("lifecycle_status") or ""),
                    str(c.get("content_hash") or "")[:12],
                ]
            )
        story.append(
            _styled_table(
                rows,
                col_widths=[
                    0.65 * inch,
                    2.0 * inch,
                    1.15 * inch,
                    0.85 * inch,
                    0.7 * inch,
                    0.95 * inch,
                ],
            )
        )


def _build_indicators_section(
    ctx: ServiceContext,
    story: list[Any],
    styles: dict[str, Any],
    *,
    reviewed_only: bool = True,
) -> None:
    if hasattr(ctx, "indicators") and ctx.indicators is not None:
        try:
            ctx.indicators.sync_from_config()
            summary = ctx.indicators.get_indicator_summary()
        except Exception:
            summary = []
    else:
        summary = []

    story.append(Paragraph("8. World Indicators", styles["SectionHeading"]))
    story.append(
        Paragraph(
            f"Tracks {len(summary)} structured world indicators (kept separate from Tool Health). "
            "Indicators pointing to unreviewed sources remain blocked_until_reviewed.",
            styles["Body"],
        )
    )
    if summary:
        rows = [
            [
                "ID",
                "Source",
                "Latest Value",
                "Latest Date",
                "Obs (n)",
                "Freshness / Status",
            ]
        ]
        for r in summary[:25]:
            val_str = (
                f"{r['latest_value']} {r['unit']}"
                if r.get("latest_value") is not None
                else "none"
            )
            rows.append(
                [
                    Paragraph(str(r.get("id") or ""), styles["Cell"]),
                    str(r.get("source_id") or ""),
                    Paragraph(val_str, styles["Cell"]),
                    str(r.get("latest_observed_at") or "none")[:10],
                    str(r.get("observation_count") or 0),
                    str(r.get("freshness") or r.get("status") or ""),
                ]
            )
        story.append(
            _styled_table(
                rows,
                col_widths=[
                    1.55 * inch,
                    0.9 * inch,
                    1.15 * inch,
                    0.85 * inch,
                    0.55 * inch,
                    1.3 * inch,
                ],
            )
        )
        adeq_rows = [
            [
                "Indicator",
                "n (rt/bf)",
                "Hist (d)",
                "Miss/Rev",
                "Noise",
                "MDC",
                "Status & Reasons",
            ]
        ]
        has_adeq = False
        for r in summary[:25]:
            ad = r.get("adequacy")
            if not ad:
                continue
            has_adeq = True
            mdc_str = (
                f"{ad.get('mdc_value')} {ad.get('mdc_unit') or ''} {ad.get('mdc_per') or ''}".strip()
                if ad.get("mdc_value") is not None
                else "none"
            )
            adeq_rows.append(
                [
                    Paragraph(str(r.get("id") or ""), styles["Cell"]),
                    f"{ad.get('n_observations', 0)} ({ad.get('n_realtime', 0)}/{ad.get('n_backfilled', 0)})",
                    str(ad.get("history_days") or 0),
                    f"{ad.get('missing_rate', 0.0):.2f}/{ad.get('revision_rate', 0.0):.2f}",
                    (
                        f"{ad.get('noise_level', 0.0):.3g}"
                        if ad.get("noise_level") is not None
                        else "n/a"
                    ),
                    Paragraph(mdc_str, styles["Cell"]),
                    Paragraph(
                        f"{ad.get('adequacy_status')}: {'; '.join(ad.get('reasons') or [])} ({str(ad.get('evaluated_at') or '')[:10]})",
                        styles["Cell"],
                    ),
                ]
            )
        if has_adeq:
            story.append(Spacer(1, 0.1 * inch))
            story.append(
                Paragraph(
                    "Indicator Adequacy & Minimum Detectable Change (MDC)",
                    styles["SubHeading"],
                )
            )
            story.append(
                Paragraph(
                    "Status definitions: adequate = satisfies all observation, history, missingness, revision, and MDC power thresholds; "
                    "marginal = near a threshold or MDC is large relative to observed range; "
                    "insufficient = below minimum observations/history, above missing/revision limits, or no MDC found.",
                    styles["Caption"],
                )
            )
            story.append(
                _styled_table(
                    adeq_rows,
                    col_widths=[
                        1.15 * inch,
                        0.65 * inch,
                        0.55 * inch,
                        0.65 * inch,
                        0.55 * inch,
                        0.95 * inch,
                        1.8 * inch,
                    ],
                )
            )

        for r in summary:
            series = r.get("series") or []
            if len(series) >= 1:
                fig, ax = plt.subplots(figsize=(6.4, 2.2))
                xs = [str(pt["observed_at"])[:10] for pt in series]
                ys = [float(pt["value"]) for pt in series]
                ax.plot(xs, ys, marker="o", color="#059669", linewidth=1.8)
                ax.set_ylabel(str(r.get("unit") or ""))
                ax.set_title(f"{r['name']} (n={len(series)})")
                if len(xs) > 6:
                    ax.tick_params(axis="x", rotation=30)
                _add_chart_block(
                    story,
                    styles,
                    title=f"World Indicator Series: {r['name']} (n={len(series)})",
                    description=str(r.get("direction_note") or ""),
                    fig=fig,
                )


def _build_hypotheses_section(
    ctx: ServiceContext,
    story: list[Any],
    styles: dict[str, Any],
    *,
    reviewed_only: bool = True,
) -> None:
    from interface.hypotheses_view import load_hypotheses_overview

    ov = load_hypotheses_overview(ctx)
    hyps = ov["hypotheses"]
    unrev = ov["unreviewed_deltas"]
    unlinked_claims = ov["unlinked_claims"]

    story.append(Paragraph("9. Causal Hypothesis Registry", styles["SectionHeading"]))
    story.append(
        Paragraph(
            f"Tracks {len(hyps)} causal hypotheses, {len(unrev)} unreviewed influence-model deltas "
            f"(assumption not yet reviewed), and {len(unlinked_claims)} unlinked claims. "
            "All empirical test results represent association, not causation.",
            styles["Body"],
        )
    )
    if hyps:
        rows = [
            [
                "Key (v)",
                "Status",
                "Author",
                "Basis",
                "Links",
                "Latest Test (association, not causation)",
            ]
        ]
        for h in hyps[:30]:
            lt = h.get("latest_test")
            test_str = f"{lt['result_label']} (lag={lt['lag']})" if lt else "not tested"
            links_str = (
                ", ".join(
                    f"{lnk['linked_type']}:{lnk['linked_ref']}"
                    for lnk in (h.get("links") or [])
                )
                or "none"
            )
            rows.append(
                [
                    Paragraph(
                        f"{h['hypothesis_key']} (v{h['version']})", styles["Cell"]
                    ),
                    str(h.get("status") or ""),
                    str(h.get("author") or ""),
                    str(h.get("evidence_basis") or ""),
                    Paragraph(links_str, styles["Cell"]),
                    Paragraph(test_str, styles["Cell"]),
                ]
            )
        story.append(
            _styled_table(
                rows,
                col_widths=[
                    1.4 * inch,
                    0.7 * inch,
                    0.9 * inch,
                    0.85 * inch,
                    1.35 * inch,
                    1.1 * inch,
                ],
            )
        )

    if unrev:
        story.append(Spacer(1, 0.1 * inch))
        story.append(
            Paragraph(
                f"Influence Deltas Without Active Hypothesis: Assumption Not Yet Reviewed (n={len(unrev)})",
                styles["SubHeading"],
            )
        )
        u_rows = [["Linked Delta", "Title"]]
        for d in unrev[:30]:
            u_rows.append(
                [
                    Paragraph(str(d["linked_ref"]), styles["Cell"]),
                    Paragraph(str(d["title"]), styles["Cell"]),
                ]
            )
        story.append(_styled_table(u_rows, col_widths=[2.3 * inch, 4.0 * inch]))

    if unlinked_claims:
        story.append(Spacer(1, 0.1 * inch))
        story.append(
            Paragraph(
                f"Claims Without Hypothesis Link (n={len(unlinked_claims)})",
                styles["SubHeading"],
            )
        )
        c_rows = [["Claim ID", "Title", "Resolution Date"]]
        for c in unlinked_claims[:25]:
            c_rows.append(
                [
                    str(c["id"])[:8],
                    Paragraph(str(c["title"]), styles["Cell"]),
                    str(c["resolution_date"]),
                ]
            )
        story.append(
            _styled_table(c_rows, col_widths=[0.9 * inch, 4.3 * inch, 1.1 * inch])
        )


def _build_trends_section(
    ctx: ServiceContext,
    story: list[Any],
    styles: dict[str, Any],
    *,
    reviewed_only: bool = True,
) -> None:
    from interface.trends_view import load_trends_overview

    ov = load_trends_overview(ctx)

    def _latest_run_only(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not rows:
            return []
        latest_ts = max(
            str(r.get("evaluated_at") or r.get("created_at") or "")[:19] for r in rows
        )
        if not latest_ts:
            return rows
        return [
            r
            for r in rows
            if str(r.get("evaluated_at") or r.get("created_at") or "")[:19] == latest_ts
        ]

    world = _latest_run_only(ov["world_signals"])
    tool = _latest_run_only(ov["tool_health"])

    def _rows_for(items: list[dict[str, Any]]) -> list[list[Any]]:
        rows: list[list[Any]] = [
            [
                "Series",
                "n",
                "Method",
                "Slope (95% CI, conditional)",
                "Adequacy",
                "Corr / Status",
            ]
        ]
        for r in items[:25]:
            ci = (
                f"{r.get('statistic')} [{r.get('interval_low')}, {r.get('interval_high')}]"
                if r.get("interval_low") is not None
                else "n/a"
            )
            adeq = str(r.get("adequacy_label") or r.get("adequacy_status") or "n/a")
            if r.get("mdc_value") is not None:
                adeq = f"{adeq} (MDC={r['mdc_value']})"
            status_str = f"{'sig' if r.get('survives_correction') else 'ns'} | {r.get('status_label')}"
            rows.append(
                [
                    Paragraph(str(r.get("series_id") or ""), styles["Cell"]),
                    str(r.get("n") or 0),
                    Paragraph(str(r.get("method") or ""), styles["Cell"]),
                    Paragraph(ci, styles["Cell"]),
                    Paragraph(adeq, styles["Cell"]),
                    Paragraph(status_str, styles["Cell"]),
                ]
            )
        return rows

    story.append(
        Paragraph("10. World Signals: Trend Detection", styles["SectionHeading"])
    )
    story.append(
        Paragraph(
            f"World indicator and coverage-adjusted signal trends (n={len(world)} rows). "
            "All intervals are conditional on the model structure.",
            styles["Body"],
        )
    )
    if world:
        story.append(
            _styled_table(
                _rows_for(world),
                col_widths=[
                    1.2 * inch,
                    0.4 * inch,
                    1.15 * inch,
                    1.35 * inch,
                    1.1 * inch,
                    1.1 * inch,
                ],
            )
        )
        if (
            hasattr(ctx, "trends")
            and ctx.trends is not None
            and hasattr(ctx, "collection")
            and ctx.collection is not None
        ):
            try:
                from analysis.trend_detection import (
                    build_coverage_adjusted_signal_series,
                )

                cov_s = build_coverage_adjusted_signal_series(
                    ctx.trends, ctx.collection, "alignment_and_safety"
                )
                if len(cov_s["weeks"]) >= 2:
                    fig, ax = plt.subplots(figsize=(6.4, 2.2))
                    ax.plot(
                        cov_s["weeks"],
                        cov_s["values"],
                        marker="o",
                        color="#2563eb",
                        linewidth=1.6,
                    )
                    for ev in cov_s["source_events"]:
                        wk = ev.get("iso_week")
                        if wk in cov_s["weeks"]:
                            ax.axvline(
                                x=cov_s["weeks"].index(wk),
                                color="#dc2626",
                                linestyle="--",
                                linewidth=1.0,
                            )
                    ax.set_ylabel("Share")
                    ax.set_title(
                        f"Coverage-Adjusted Share: alignment_and_safety (n={len(cov_s['weeks'])})"
                    )
                    _add_chart_block(
                        story,
                        styles,
                        title="Coverage-Adjusted Signal Share (with Source Event Markers)",
                        description="Dashed red vertical lines mark recorded source_events dates.",
                        fig=fig,
                    )
            except Exception:
                pass
    else:
        story.append(
            Paragraph(
                "No world signal trend evaluations recorded yet.", styles["Caption"]
            )
        )

    story.append(Spacer(1, 0.14 * inch))
    story.append(
        Paragraph(
            "11. Tool Health: Generator, Fitness & Narrative Trends",
            styles["SectionHeading"],
        )
    )
    story.append(
        Paragraph(
            f"Operational Tool Health trends (n={len(tool)} rows; kept separate from World Signals). "
            "All intervals are conditional on the model structure.",
            styles["Body"],
        )
    )
    if tool:
        story.append(
            _styled_table(
                _rows_for(tool),
                col_widths=[
                    1.2 * inch,
                    0.4 * inch,
                    1.15 * inch,
                    1.35 * inch,
                    1.1 * inch,
                    1.1 * inch,
                ],
            )
        )
    else:
        story.append(
            Paragraph(
                "No tool health trend evaluations recorded yet.", styles["Caption"]
            )
        )


def _build_signposts_section(
    ctx: ServiceContext,
    story: list[Any],
    styles: dict[str, Any],
    *,
    reviewed_only: bool = True,
) -> None:
    from interface.signposts_view import load_signposts_overview

    ov = load_signposts_overview(ctx)
    archetypes = ov["archetypes"]
    sps = ov["signposts"]
    non_disc = ov["non_discriminating_signposts"]

    story.append(
        Paragraph(
            "12. Monthly Signposts & Indicator Alignment", styles["SectionHeading"]
        )
    )
    story.append(Paragraph(ov["disclaimer"], styles["Body"]))

    if archetypes:
        a_rows = [
            [
                "Archetype",
                "Disc. Signposts",
                "Supp (Trig/Unc/Ins)",
                "Opp (Trig/Unc/Ins)",
                "Aligned",
            ]
        ]
        for a in archetypes:
            a_rows.append(
                [
                    Paragraph(str(a["archetype_id"]), styles["Cell"]),
                    str(a["discriminating_signposts_count"]),
                    f"{a['supporting_triggered']}/{a['supporting_uncertain']}/{a['supporting_insufficient']}",
                    f"{a['opposing_triggered']}/{a['opposing_uncertain']}/{a['opposing_insufficient']}",
                    "Yes" if a["aligned"] else "No",
                ]
            )
        story.append(
            _styled_table(
                a_rows,
                col_widths=[1.7 * inch, 1.0 * inch, 1.4 * inch, 1.4 * inch, 0.8 * inch],
            )
        )
    else:
        story.append(
            Paragraph(
                "No active discriminating signposts evaluated yet.", styles["Caption"]
            )
        )

    if sps:
        story.append(Spacer(1, 0.1 * inch))
        story.append(
            Paragraph("Signpost Statuses & Evidence Values", styles["SubHeading"])
        )
        s_rows = [
            ["Key", "Archetype", "Indicator", "Eval Status", "Value [CI]", "Adequacy"]
        ]
        for s in sps[:30]:
            ls = s.get("latest_status") or {}
            ci_str = (
                f"{ls.get('evidence_value')} [{ls.get('interval_low')}, {ls.get('interval_high')}]"
                if ls.get("interval_low") is not None
                else str(ls.get("evidence_value") or "n/a")
            )
            s_rows.append(
                [
                    Paragraph(str(s["signpost_key"]), styles["Cell"]),
                    str(s["archetype_id"]),
                    Paragraph(str(s["indicator_id"]), styles["Cell"]),
                    str(ls.get("status") or s["status"]),
                    Paragraph(ci_str, styles["Cell"]),
                    str(ls.get("adequacy_label") or ls.get("adequacy_status") or "n/a"),
                ]
            )
        story.append(
            _styled_table(
                s_rows,
                col_widths=[
                    1.2 * inch,
                    0.85 * inch,
                    1.2 * inch,
                    0.9 * inch,
                    1.3 * inch,
                    0.85 * inch,
                ],
            )
        )

    if non_disc:
        story.append(Spacer(1, 0.1 * inch))
        story.append(
            Paragraph(
                f"Non-Discriminating Signposts (n={len(non_disc)}, excluded from alignment summary)",
                styles["SubHeading"],
            )
        )
        nd_rows = [["Key", "Archetype", "Indicator", "Direction"]]
        for s in non_disc[:20]:
            nd_rows.append(
                [
                    Paragraph(str(s["signpost_key"]), styles["Cell"]),
                    str(s["archetype_id"]),
                    Paragraph(str(s["indicator_id"]), styles["Cell"]),
                    str(s["direction"]),
                ]
            )
        story.append(
            _styled_table(
                nd_rows, col_widths=[1.8 * inch, 1.2 * inch, 2.3 * inch, 1.0 * inch]
            )
        )


def _build_releases_section(
    ctx: ServiceContext,
    story: list[Any],
    styles: dict[str, Any],
    *,
    reviewed_only: bool = True,
) -> None:
    from interface.triggers_view import load_triggers_and_releases_overview

    ov = load_triggers_and_releases_overview(ctx)
    open_t = ov["open_triggers"]
    comp = ov.get("latest_comparison")

    story.append(
        Paragraph("13. Review Triggers & Release Comparison", styles["SectionHeading"])
    )
    story.append(
        Paragraph(
            f"Open review triggers: {len(open_t)}. Recorded releases: {len(ov['releases'])}. "
            "Review triggers never initiate scenario generation automatically.",
            styles["Body"],
        )
    )
    if open_t:
        t_rows = [["Type", "Summary", "Interval", "Adequacy", "Status"]]
        for t in open_t[:20]:
            iv = (
                f"[{t.get('interval_low')}, {t.get('interval_high')}]"
                if t.get("interval_low") is not None
                else "n/a"
            )
            t_rows.append(
                [
                    str(t.get("source_type") or ""),
                    Paragraph(str(t.get("summary") or ""), styles["Cell"]),
                    iv,
                    str(t.get("adequacy_status") or "n/a"),
                    str(t.get("status") or ""),
                ]
            )
        story.append(
            _styled_table(
                t_rows,
                col_widths=[
                    0.65 * inch,
                    2.75 * inch,
                    1.1 * inch,
                    0.95 * inch,
                    0.85 * inch,
                ],
            )
        )

    if comp:
        story.append(Spacer(1, 0.1 * inch))
        story.append(
            Paragraph(
                "Release Comparison (Corpus vs. Generator Settings)",
                styles["SubHeading"],
            )
        )
        story.append(Paragraph(comp["attribution_warning"], styles["Body"]))
        c_rows = [
            ["Dimension", "Details"],
            [
                "Corpus Changes",
                Paragraph(
                    json.dumps(comp["corpus_changes"], default=str), styles["Cell"]
                ),
            ],
            [
                "Generator Settings Changes",
                Paragraph(
                    json.dumps(comp["generator_settings_changes"], default=str)
                    or "none",
                    styles["Cell"],
                ),
            ],
            [
                "Parameter Mean Deltas",
                Paragraph(
                    json.dumps(
                        comp["output_changes"]["parameter_mean_deltas"], default=str
                    ),
                    styles["Cell"],
                ),
            ],
            [
                "Uncertainty (" + comp["uncertainty"]["label"] + ")",
                Paragraph(json.dumps(comp["uncertainty"], default=str), styles["Cell"]),
            ],
        ]
        story.append(_styled_table(c_rows, col_widths=[2.1 * inch, 4.2 * inch]))


def _build_stress_test_section(
    ctx: ServiceContext,
    story: list[Any],
    styles: dict[str, Any],
    *,
    reviewed_only: bool = True,
) -> None:
    from interface.wildcards_view import load_wildcards_overview

    ov = load_wildcards_overview(ctx)
    prof = ov["robustness_profile"]
    runs = ov["runs"]

    from parameter_engine.consistency_matrix import EXAMPLE_MATRIX_LABEL

    run_id = str(ov.get("run_id") or "n/a")
    run_ts = str(ov.get("created_at") or "n/a")[:19]
    arch_ids = [str(r.get("archetype_id") or "") for r in prof if r.get("archetype_id")]
    scheme_lbl = (
        f"k={len(arch_ids)} ({', '.join(arch_ids)})" if arch_ids else "none recorded"
    )
    story.append(Paragraph("14. Stress Test of Assumptions", styles["SectionHeading"]))
    story.append(
        Paragraph(
            f"Evaluates documented wild-card perturbations across existing archetypes for the latest run only "
            f"(run_id={run_id[:8]}, recorded={run_ts}, n={len(runs)} runs; archetype scheme: {scheme_lbl}). "
            "Reports coherence under the consistency matrix and parameter validator without generating narratives.",
            styles["Body"],
        )
    )
    if ov.get("uses_example_matrix"):
        m_vers = ", ".join(ov.get("matrix_versions") or [])
        story.append(
            Paragraph(
                f"Matrix notice ({m_vers}): {EXAMPLE_MATRIX_LABEL}.",
                styles["Body"],
            )
        )
    if prof:
        p_rows = [
            [
                "Archetype",
                "Runs (n)",
                "Coherent",
                "Conditional",
                "Incoherent",
                "Coherent Share",
            ]
        ]
        for r in prof:
            p_rows.append(
                [
                    str(r["archetype_id"]),
                    str(r["n_runs"]),
                    str(r["coherent_count"]),
                    str(r["conditional_count"]),
                    str(r["incoherent_count"]),
                    f"{r['coherent_share']:.1%}",
                ]
            )
        story.append(
            _styled_table(
                p_rows,
                col_widths=[
                    1.5 * inch,
                    0.8 * inch,
                    0.9 * inch,
                    0.95 * inch,
                    0.95 * inch,
                    1.2 * inch,
                ],
            )
        )
    else:
        story.append(
            Paragraph("No wild-card stress test runs recorded yet.", styles["Caption"])
        )


def _build_multi_asi_exploration_section(
    ctx: ServiceContext,
    story: list[Any],
    styles: dict[str, Any],
    *,
    reviewed_only: bool = True,
) -> None:
    from analysis.multi_asi_exploration import build_multi_asi_exploration_data

    data = build_multi_asi_exploration_data(ctx)
    story.append(Paragraph("Multi-ASI Exploration", styles["SectionHeading"]))
    story.append(Paragraph(data["epistemic_label"], styles["Caption"]))
    story.append(Paragraph(data["sampling_note"], styles["Caption"]))

    # Quota coverage
    q_rows = [["Stratum", "Min Quota", "Observed"]]
    for sid, info in sorted((data.get("quota_coverage") or {}).items()):
        q_rows.append([sid, str(info["min_count"]), str(info["observed_count"])])
    story.append(Paragraph("Coverage vs. Quotas", styles["SubHeading"]))
    story.append(_styled_table(q_rows, col_widths=[220, 100, 100]))

    # Contradiction rate, matrix coherence, archetype split, comparison
    comp = data.get("comparison") or {}
    comp_text = (
        f"Multi-ASI scenarios: {data.get('multi_asi_scenario_count', 0)}; "
        f"contradiction rate: {data.get('contradiction_rate')}; "
        f"matrix coherence: {data.get('matrix_coherence')}; "
        f"comparison status: {comp.get('status', 'ok')} ({comp.get('reason', 'matched')})."
    )
    story.append(Paragraph(comp_text, styles["Body"]))

    # Signpost indicator alignment
    sa = data.get("signpost_alignment") or {}
    story.append(Paragraph("Signpost Indicator Alignment", styles["SubHeading"]))
    story.append(
        Paragraph(
            f"Defined archetype alignment entries: {len(sa.get('archetypes') or {})}.",
            styles["Body"],
        )
    )

    # Simulation outputs
    story.append(
        Paragraph(
            "Simulation Outputs (model output under assumptions)", styles["SubHeading"]
        )
    )
    sim_rows = [
        ["Configuration", "One Dominant", "Stable Multiple", "No Stable Outcome"]
    ]
    for cfg in (data.get("simulation_outputs") or {}).get("configurations") or []:
        sh = cfg.get("outcome_shares") or {}
        sim_rows.append(
            [
                str(cfg.get("configuration")),
                str(sh.get("one_dominant", 0.0)),
                str(sh.get("stable_multiple", 0.0)),
                str(sh.get("no_stable_outcome", 0.0)),
            ]
        )
    story.append(_styled_table(sim_rows, col_widths=[180, 90, 90, 100]))

    # Composition subsection
    comp_sub = data.get("composition") or {}
    story.append(Paragraph("Composition", styles["SubHeading"]))
    story.append(
        Paragraph(
            f"Composed scenarios: {comp_sub.get('composed_scenario_count', 0)}. "
            f"{comp_sub.get('independence_note', '')}",
            styles["Body"],
        )
    )

    # Separate subsection: World Indicators
    story.append(
        Paragraph("World Indicators (Multi-ASI Candidates)", styles["SubHeading"])
    )
    story.append(
        Paragraph(
            f"Candidate indicators tracked (blocked_until_reviewed): {len(data.get('world_indicators') or [])}.",
            styles["Body"],
        )
    )

    # Separate subsection: Tool Diagnostics
    story.append(Paragraph("Tool Diagnostics", styles["SubHeading"]))
    td = data.get("tool_diagnostics") or {}
    story.append(
        Paragraph(
            f"Matrix v2: {td.get('consistency_matrix_v2')}; Validator: {td.get('validator_multi_asi_rules')}.",
            styles["Body"],
        )
    )


def _build_workbench_section(
    ctx: ServiceContext,
    story: list[Any],
    styles: dict[str, Any],
    *,
    reviewed_only: bool = True,
) -> None:
    from interface.workbench_view import load_workbench_overview

    ov = load_workbench_overview(ctx)
    story.append(Paragraph("Time-Series Workbench", styles["SectionHeading"]))
    story.append(
        Paragraph(
            f"Series definitions: {len(ov['series'])} | Plans: {len(ov['plans'])} | "
            f"Saved runs: {len(ov['runs'])} | Forecast baselines: {len(ov['baselines'])}. "
            "All outputs carry retrospective/real-time mode, adequacy, n, conditional on the model structure, and association, not causation.",
            styles["Body"],
        )
    )
    if ov["runs"]:
        rows = [["Series ID", "Recipe", "Planned Status", "Mode", "Adequacy", "n"]]
        for r in ov["runs"][:25]:
            rows.append(
                [
                    str(r.get("series_id") or "")[:8],
                    str(r.get("recipe") or ""),
                    str(r.get("planned_status") or ""),
                    str(r.get("mode") or ""),
                    str(r.get("adequacy_status") or ""),
                    str(r.get("n") or 0),
                ]
            )
        story.append(_styled_table(rows, col_widths=[80, 120, 110, 80, 80, 40]))
    else:
        story.append(
            Paragraph("No Time-Series Workbench runs recorded yet.", styles["Caption"])
        )


_SECTION_BUILDERS = {
    "workbench": _build_workbench_section,
    "multi_asi_exploration": _build_multi_asi_exploration_section,
    "stress_test": _build_stress_test_section,
    "dashboard": _build_dashboard_section,
    "experiments": _build_experiments_section,
    "scenarios": _build_scenarios_section,
    "signals": _build_signals_section,
    "evolution": _build_evolution_section,
    "analysis": _build_analysis_section,
    "claims": _build_claims_section,
    "indicators": _build_indicators_section,
    "hypotheses": _build_hypotheses_section,
    "trends": _build_trends_section,
    "signposts": _build_signposts_section,
    "releases": _build_releases_section,
}


def _append_phase_space_chart(
    ctx: ServiceContext,
    story: list[Any],
    styles: dict[str, Any],
    tracker: Any,
    phase_space_spec: dict[str, Any],
) -> None:
    """Optionally append the user-configured Scenario Phase Space chart to a PDF report."""
    from analysis import chart_builders as cb
    from analysis.pdf_report_sections import add_session26_figure_block
    from interface import scenario_view as _sv

    items = _sv.load_scenario_phase_space_items(ctx)
    res = cb.build_scenario_phase_space_chart(
        items,
        x_param=str(phase_space_spec.get("x_param") or "asi_emergence.emergence_mode"),
        y_param=str(phase_space_spec.get("y_param") or "geopolitical_competition.polarity"),
        size_param=phase_space_spec.get("size_param"),
        color_param=str(phase_space_spec.get("color_param") or "__weak_signal__"),
        opts={"scope": "well-formed and active scenarios", "include_plotly": False},
    )
    add_session26_figure_block(
        story,
        styles,
        tracker,
        chart_result=res,
        metric_ids=["scenario_phase_space"],
    )


def _append_section_charts(
    ctx: ServiceContext,
    sec_name: str,
    story: list[Any],
    styles: dict[str, Any],
    tracker: Any,
    *,
    reviewed_only: bool,
) -> None:
    from analysis import chart_builders as cb
    from analysis.pdf_report_sections import add_session26_figure_block
    from interface.governance_view import (
        build_registry_audit_rows,
        load_collection_control_status,
        load_governance_overview,
    )

    if sec_name == "dashboard":
        weekly_cov = (
            ctx.collection.get_weekly_coverage(weeks=8)
            if hasattr(ctx, "collection") and ctx.collection is not None
            else []
        )
        ctrl = load_collection_control_status(ctx)
        gov = load_governance_overview(ctx)
        aud = build_registry_audit_rows(ctx)
        add_session26_figure_block(
            story,
            styles,
            tracker,
            chart_result=cb.build_collection_coverage_heatmap(
                {"weekly_coverage": weekly_cov, "collection_controls": ctrl["rows"]},
                {"scope": "reviewed-only", "include_plotly": False},
            ),
            metric_ids=["collection_coverage"],
        )
        add_session26_figure_block(
            story,
            styles,
            tracker,
            chart_result=cb.build_governance_readiness_chart(
                {"rows": gov["rows"], "audit_rows": aud},
                {"scope": "all registered sources", "include_plotly": False},
            ),
            metric_ids=["governance_readiness"],
        )
    elif sec_name == "multi_asi_exploration":
        scenarios = ctx.scenarios.get_all()
        psets = ctx.parameters.get_all()
        pset_by_id = {
            str(ps["id"]): ps for ps in psets if isinstance(ps, dict) and ps.get("id")
        }
        by_method: dict[str, dict[str, int]] = {}
        by_cell: dict[str, dict[str, int]] = {}
        for sc in scenarios:
            meth = str(sc.get("generation_method") or "unknown").strip().lower()
            is_rej = (
                str(sc.get("status") or sc.get("validation_status") or "")
                .strip()
                .lower()
                == "rejected"
            )
            mb = by_method.setdefault(meth, {"total": 0, "rejected": 0})
            mb["total"] += 1
            if is_rej:
                mb["rejected"] += 1
            pid = sc.get("parameter_set_id")
            ps = pset_by_id.get(str(pid), {}) if pid else {}
            pr = ps.get("parameters") if isinstance(ps.get("parameters"), dict) else ps
            masi = pr.get("multi_asi") if isinstance(pr, dict) else None
            cell_val = (
                (masi.get("number_of_asis") or masi.get("asi_count_regime"))
                if isinstance(masi, dict)
                else None
            )
            if cell_val:
                cell = str(cell_val)
                cbk = by_cell.setdefault(cell, {"total": 0, "rejected": 0})
                cbk["total"] += 1
                if is_rej:
                    cbk["rejected"] += 1
        add_session26_figure_block(
            story,
            styles,
            tracker,
            chart_result=cb.build_multi_asi_rejection_chart(
                {"by_method": by_method, "by_cell": by_cell},
                {"scope": "all scenarios", "include_plotly": False},
            ),
            metric_ids=["multi_asi_rejection_rate"],
        )
    elif sec_name == "evolution":
        ov = evolution_view.load_evolution_overview(ctx)
        add_session26_figure_block(
            story,
            styles,
            tracker,
            chart_result=cb.build_evolution_fitness_chart(
                {"generations": ov.get("generations") or []},
                {"scope": "latest genetic experiment", "include_plotly": False},
            ),
            metric_ids=["evolution_fitness"],
        )
        add_session26_figure_block(
            story,
            styles,
            tracker,
            chart_result=cb.build_evolution_novelty_fitness_scatter(
                {"individuals": ov.get("individuals") or []},
                {"scope": "latest genetic experiment", "include_plotly": False},
            ),
            metric_ids=["evolution_novelty"],
        )
    elif sec_name == "indicators":
        summary = (
            ctx.indicators.get_indicator_summary()
            if hasattr(ctx, "indicators") and ctx.indicators is not None
            else []
        )
        first = summary[0] if summary else {}
        series = (
            ctx.indicators.get_observations(str(first["id"]))
            if first and hasattr(ctx, "indicators") and ctx.indicators is not None
            else []
        )
        add_session26_figure_block(
            story,
            styles,
            tracker,
            chart_result=cb.build_indicator_series_chart(
                {**first, "series": series} if first else {},
                {
                    "scope": f"indicator {first.get('id', 'none')}",
                    "include_plotly": False,
                },
            ),
            metric_ids=["indicator_adequacy", "indicator_mdc"],
        )
    elif sec_name == "trends":
        from collections import Counter as _Counter
        from datetime import datetime as _dt

        from analysis.canonical_counts import resolve_taxonomy_category

        sigs = ctx.signals.get_all(reviewed_only=reviewed_only)
        week_totals: _Counter[str] = _Counter()
        week_cat: _Counter[tuple[str, str]] = _Counter()
        for s in sigs:
            dt_raw = str(
                s.get("publication_date")
                or s.get("collection_date")
                or s.get("created_at")
                or ""
            )[:10]
            if len(dt_raw) < 10:
                continue
            try:
                yr, wk, _ = _dt.strptime(dt_raw, "%Y-%m-%d").isocalendar()
                period = f"{yr}-W{wk:02d}"
            except ValueError:
                continue
            cat = resolve_taxonomy_category(s.get("classification"))
            week_totals[period] += 1
            week_cat[(period, cat)] += 1
        cov_sig = [
            {
                "period": period,
                "classification": cat,
                "count": cnt,
                "share": (
                    round(cnt / week_totals[period], 4) if week_totals[period] else 0.0
                ),
            }
            for (period, cat), cnt in sorted(week_cat.items())
        ]
        add_session26_figure_block(
            story,
            styles,
            tracker,
            chart_result=cb.build_signal_coverage_adjusted_chart(
                {"series": cov_sig},
                {
                    "scope": "reviewed-only" if reviewed_only else "full-corpus",
                    "include_plotly": False,
                },
            ),
            metric_ids=["signal_coverage_adjusted"],
        )
    elif sec_name == "claims":
        from interface.claims_view import load_claims_calibration

        cal = load_claims_calibration(ctx)
        overall = (cal.get("scored") or {}).get("overall") or {}
        add_session26_figure_block(
            story,
            styles,
            tracker,
            chart_result=cb.build_claims_reliability_diagram(
                {
                    "n_resolved": overall.get("n", 0),
                    "bins": overall.get("reliability_bins") or [],
                },
                {"scope": "resolved claims", "include_plotly": False},
            ),
            metric_ids=["claims_calibration_brier"],
        )
        add_session26_figure_block(
            story,
            styles,
            tracker,
            chart_result=cb.build_claims_skill_scores_chart(
                {
                    "n_resolved": overall.get("n", 0),
                    "skill_scores": overall.get("skill_scores") or {},
                },
                {"scope": "resolved claims", "include_plotly": False},
            ),
            metric_ids=["claims_skill_score"],
        )
    elif sec_name == "signposts":
        from interface.signposts_view import load_signposts_overview

        sp_ov = load_signposts_overview(ctx)
        add_session26_figure_block(
            story,
            styles,
            tracker,
            chart_result=cb.build_signpost_alignment_chart(
                {"archetypes": sp_ov.get("archetypes") or []},
                {"scope": "active discriminating signposts", "include_plotly": False},
            ),
            metric_ids=["signpost_alignment"],
        )
        add_session26_figure_block(
            story,
            styles,
            tracker,
            chart_result=cb.build_signpost_bullet_chart(
                {"signposts": sp_ov.get("signposts") or []},
                {"scope": "evaluated signposts", "include_plotly": False},
            ),
            metric_ids=["signpost_evidence_interval"],
        )
    elif sec_name == "stress_test":
        from interface.wildcards_view import load_wildcards_overview
        from parameter_engine.consistency_matrix import EXAMPLE_MATRIX_LABEL

        wc_ov = load_wildcards_overview(ctx)
        st_scope = "stress test perturbations"
        if wc_ov.get("uses_example_matrix"):
            st_scope = f"stress test perturbations ({EXAMPLE_MATRIX_LABEL})"
        add_session26_figure_block(
            story,
            styles,
            tracker,
            chart_result=cb.build_stress_test_coherence_shell(
                {"robustness_profile": wc_ov.get("robustness_profile") or []},
                {"scope": st_scope, "include_plotly": False},
            ),
            metric_ids=["stress_test_coherence"],
        )


def generate_pdf_report(
    output_path: str | Path,
    *,
    ctx: Optional[ServiceContext] = None,
    db_path: Optional[str | Path] = None,
    sections: Optional[Sequence[str]] = None,
    report_type: str = "full",
    title: str = "OASIOS Observatory Research Report",
    reviewed_only: bool = True,
    allow_dirty: bool = False,
    allow_pending_definitions: bool = True,
    snapshot_id: Optional[str] = None,
    phase_space_spec: Optional[dict[str, Any]] = None,
) -> Path:
    """Generate a PDF report containing selected sections or a report type ('monitoring', 'study', 'full')."""
    from analysis.pdf_report_sections import (
        NumberedCanvas,
        ReportTracker,
        TrackingDocTemplate,
        build_appendices,
        build_executive_summary_and_findings,
        build_how_to_read_page,
        build_toc_section,
        tag_toc_flowable,
    )

    rtype = str(report_type or "full").strip().lower()
    if rtype not in REPORT_TYPES:
        raise ValueError(
            f"Unsupported report_type: {rtype!r}. Valid: {tuple(REPORT_TYPES)}"
        )

    git_info = _get_git_provenance()
    if git_info.get("dirty") and not allow_dirty:
        raise RuntimeError(
            "Refusing to generate report from a dirty git working tree (-dirty); "
            "commit your changes or pass --allow-dirty."
        )

    chosen = [
        s.strip().lower()
        for s in (sections if sections is not None else REPORT_TYPES[rtype])
        if s.strip()
    ]
    for sec in chosen:
        if sec not in _SECTION_BUILDERS:
            raise ValueError(
                f"Unsupported report section: {sec!r}. Valid: {REPORT_SECTIONS}"
            )

    owns_ctx = ctx is None
    active_ctx = (
        ctx
        if ctx is not None
        else open_services(db_path=db_path, with_ollama=False, snapshot_id=snapshot_id)
    )
    if snapshot_id is not None:
        if (
            ctx is not None
            and hasattr(active_ctx, "snapshots")
            and active_ctx.snapshots is not None
        ):
            from database.repositories.snapshot_repository import (
                SnapshotSignalRepository,
            )

            payload = active_ctx.snapshots.load_snapshot_payload(snapshot_id)
            active_ctx.signals = SnapshotSignalRepository(payload["signals"])  # type: ignore[assignment]
            active_ctx.active_snapshot = payload["snapshot"]
        setattr(active_ctx, "_pinned_to_snapshot", True)

    try:
        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        scope_label = "reviewed_only" if reviewed_only else "full_corpus"

        base_styles = getSampleStyleSheet()
        styles = {
            "Title": ParagraphStyle(
                "ReportTitle",
                parent=base_styles["Title"],
                fontSize=18,
                textColor=colors.HexColor("#0f172a"),
                spaceAfter=6,
            ),
            "SectionHeading": ParagraphStyle(
                "SecHead",
                parent=base_styles["Heading2"],
                fontSize=13,
                textColor=colors.HexColor("#1e3a8a"),
                spaceBefore=10,
                spaceAfter=6,
                keepWithNext=True,
            ),
            "SubHeading": ParagraphStyle(
                "SubHead",
                parent=base_styles["Heading3"],
                fontSize=10.5,
                textColor=colors.HexColor("#1f2937"),
                spaceBefore=6,
                spaceAfter=3,
                keepWithNext=True,
            ),
            "Body": ParagraphStyle(
                "BodyText",
                parent=base_styles["BodyText"],
                fontSize=9.5,
                leading=13,
                spaceAfter=6,
            ),
            "Caption": ParagraphStyle(
                "VizCaption",
                parent=base_styles["BodyText"],
                fontSize=8.5,
                leading=11.5,
                textColor=colors.HexColor("#475569"),
                spaceAfter=4,
            ),
            "Cell": ParagraphStyle(
                "TableCell",
                parent=base_styles["BodyText"],
                fontSize=8,
                leading=10,
                spaceAfter=0,
            ),
        }

        prev_run = None
        if hasattr(active_ctx, "snapshots") and active_ctx.snapshots is not None:
            try:
                from datetime import timedelta

                runs = active_ctx.snapshots.list_report_runs(
                    report_type=rtype, scope=scope_label, limit=30
                )
                cand_runs = (
                    [
                        r
                        for r in runs
                        if str(r.get("snapshot_id") or "") != str(snapshot_id)
                    ]
                    if snapshot_id is not None
                    else runs
                )
                cutoff_7d = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
                prev_7d = next(
                    (
                        r
                        for r in cand_runs
                        if str(r.get("created_at") or "") <= cutoff_7d
                    ),
                    None,
                )
                prev_run = prev_7d or (cand_runs[0] if cand_runs else None)
            except Exception:
                prev_run = None

        def _assemble_story(
            toc_entries: Optional[list[dict[str, Any]]],
        ) -> tuple[list[Any], dict[str, Any]]:
            global _CURRENT_TRACKER
            tracker = ReportTracker()
            _CURRENT_TRACKER = tracker
            st_list: list[Any] = [
                Paragraph(f"{title} ({rtype.title()})", styles["Title"]),
                Spacer(1, 0.08 * inch),
            ]
            _build_provenance_header(
                active_ctx,
                st_list,
                styles,
                sections=chosen,
                reviewed_only=reviewed_only,
                git_info=git_info,
            )
            st_list.append(PageBreak())
            build_toc_section(st_list, styles, toc_entries)
            build_how_to_read_page(st_list, styles)
            f_res = build_executive_summary_and_findings(
                active_ctx,
                st_list,
                styles,
                tracker,
                reviewed_only=reviewed_only,
                report_type=rtype,
                previous_run=prev_run,
                git_info=git_info,
            )
            for idx, sec_name in enumerate(chosen):
                if idx > 0:
                    st_list.append(PageBreak())
                sec_title = (
                    sec_name.replace("_", " ").title().replace("Multi Asi", "Multi-ASI")
                )
                marker = Paragraph(
                    f"Section: {sec_title}",
                    styles["SectionHeading"],
                )
                tag_toc_flowable(marker, "section", sec_title)
                st_list.append(marker)
                _SECTION_BUILDERS[sec_name](
                    active_ctx, st_list, styles, reviewed_only=reviewed_only
                )
                _append_section_charts(
                    active_ctx,
                    sec_name,
                    st_list,
                    styles,
                    tracker,
                    reviewed_only=reviewed_only,
                )
                if sec_name == "scenarios" and phase_space_spec:
                    _append_phase_space_chart(
                        active_ctx, st_list, styles, tracker, phase_space_spec
                    )
            if phase_space_spec and "scenarios" not in chosen:
                _append_phase_space_chart(
                    active_ctx, st_list, styles, tracker, phase_space_spec
                )
            build_appendices(
                st_list,
                styles,
                tracker,
                git_info=git_info,
                report_type=rtype,
                versions_info=_collect_report_versions(active_ctx),
            )
            _CURRENT_TRACKER = None
            return st_list, f_res

        # Pass 1: collect initial TOC entries and check pending definitions gate
        toc_records: list[dict[str, Any]] = []
        story_p1, _ = _assemble_story(None)
        if not allow_pending_definitions:
            from analysis.metric_registry import (
                find_pending_definitions,
                load_metric_registry,
            )

            reg = load_metric_registry()
            pending_defs = find_pending_definitions(sorted(reg.keys()), registry=reg)
            if pending_defs:
                raise RuntimeError(
                    f"Refusing to build report: {len(pending_defs)} metric(s) have TODO or missing "
                    f"definitions ({', '.join(pending_defs[:5])}...). Pass --allow-pending-definitions to override."
                )
        doc_p1 = TrackingDocTemplate(
            io.BytesIO(),
            pagesize=letter,
            title=title,
            leftMargin=0.75 * inch,
            rightMargin=0.75 * inch,
            topMargin=0.7 * inch,
            bottomMargin=0.7 * inch,
            toc_records=toc_records,
        )
        doc_p1.build(story_p1)

        # Stabilize TOC page numbers after TOC table + PageBreak are rendered
        for _ in range(3):
            next_toc: list[dict[str, Any]] = []
            story_chk, _ = _assemble_story(toc_records)
            doc_chk = TrackingDocTemplate(
                io.BytesIO(),
                pagesize=letter,
                title=title,
                leftMargin=0.75 * inch,
                rightMargin=0.75 * inch,
                topMargin=0.7 * inch,
                bottomMargin=0.7 * inch,
                toc_records=next_toc,
            )
            doc_chk.build(story_chk)
            prev_sig = [(e["kind"], e["title"], e["page"]) for e in toc_records]
            next_sig = [(e["kind"], e["title"], e["page"]) for e in next_toc]
            toc_records = next_toc
            if prev_sig == next_sig:
                break

        # Final pass: build final PDF with stabilized TOC and NumberedCanvas
        story_p2, findings_res = _assemble_story(toc_records)
        doc_p2 = SimpleDocTemplate(
            str(out_file),
            pagesize=letter,
            title=title,
            leftMargin=0.75 * inch,
            rightMargin=0.75 * inch,
            topMargin=0.7 * inch,
            bottomMargin=0.7 * inch,
        )
        footer_lbl = f"OASIOS Observatory | type={rtype} | scope={scope_label}"
        doc_p2.build(
            story_p2,
            canvasmaker=lambda *a, **kw: NumberedCanvas(
                *a, footer_label=footer_lbl, **kw
            ),
        )

        if hasattr(active_ctx, "snapshots") and active_ctx.snapshots is not None:
            try:
                snap_obj = getattr(active_ctx, "active_snapshot", None)
                active_ctx.snapshots.record_report_run(
                    snapshot_id=str(snap_obj["id"]) if snap_obj else None,
                    report_type=rtype,
                    output_path=out_file,
                    sections=chosen,
                    scope=scope_label,
                    summary=findings_res.get("metrics_snapshot") or {},
                    findings=findings_res.get("findings") or [],
                )
            except Exception:
                pass
        return out_file
    finally:
        if owns_ctx:
            active_ctx.close()


DETAIL_REPORT_TYPES: tuple[str, ...] = ("scenarios_detail", "signals_detail")


def _parse_param_filters(raw_filters: Optional[Sequence[str]]) -> list[tuple[str, str]]:
    parsed: list[tuple[str, str]] = []
    for item in raw_filters or ():
        s = str(item or "").strip()
        if "=" not in s:
            raise ValueError(
                f"Parameter filter must be 'section.field=value', got: {s!r}"
            )
        k, v = s.split("=", 1)
        parsed.append((k.strip(), v.strip()))
    return parsed


def _get_nested_param(params: dict[str, Any], dotted_key: str) -> Any:
    cur: Any = params
    for part in dotted_key.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def filter_scenarios_for_report(
    ctx: ServiceContext,
    *,
    limit: int = 10,
    method: Optional[str] = None,
    status: Optional[str] = None,
    model_name: Optional[str] = None,
    seed: Optional[int] = None,
    min_horizon: Optional[int] = None,
    max_horizon: Optional[int] = None,
    takeoff_speed: Optional[str] = None,
    param_filters: Optional[Sequence[str]] = None,
) -> list[dict[str, Any]]:
    """Select up to `limit` scenarios from the DB filtered by scenario and parameter criteria."""
    rows = scenario_view.load_scenarios_list(
        ctx,
        method_filter=method,
        status_filter=status,
        takeoff_filter=takeoff_speed,
        min_horizon=min_horizon,
        max_horizon=max_horizon,
        seed_filter=seed,
    )
    parsed_pf = _parse_param_filters(param_filters)
    pset_cache = {
        str(ps["id"]): ps.get("parameters") or {} for ps in ctx.parameters.get_all()
    }
    raw_scen_cache = {str(s["id"]): s for s in ctx.scenarios.get_all()}

    selected: list[dict[str, Any]] = []
    for r in rows:
        if model_name and model_name.lower() != "all":
            if (
                str(r.get("model_name") or "").strip().lower()
                != model_name.strip().lower()
            ):
                continue
        params = pset_cache.get(str(r.get("parameter_set_id") or "")) or {}
        if parsed_pf:
            ok = True
            for k, expected_v in parsed_pf:
                actual_v = _get_nested_param(params, k)
                if (
                    actual_v is None
                    or str(actual_v).strip().lower() != expected_v.lower()
                ):
                    ok = False
                    break
            if not ok:
                continue
        raw_sc = raw_scen_cache.get(str(r["id"])) or {}
        assembled_sc = (raw_sc.get("assembled_data") or {}).get("scenario") or {}
        linked_sigs = ctx.scenarios.get_signals(str(r["id"]))
        enriched = dict(r)
        enriched["parameters"] = params
        enriched["summary"] = (
            raw_sc.get("summary") or assembled_sc.get("executive_summary") or ""
        )
        enriched["narrative"] = raw_sc.get("narrative") or ""
        enriched["narrative_arcs"] = assembled_sc.get("narrative_arcs") or {}
        enriched["implications"] = assembled_sc.get("implications") or {}
        enriched["wildcards"] = assembled_sc.get("wildcards") or []
        enriched["linked_signals"] = linked_sigs
        enriched["created_at"] = raw_sc.get("created_at") or r.get("created_at") or ""
        enriched["model_name"] = (
            raw_sc.get("model_name") or r.get("model_name") or "unspecified"
        )
        enriched["model_version"] = (
            raw_sc.get("model_version") or r.get("model_version") or "unpinned"
        )
        selected.append(enriched)
        if len(selected) >= max(1, int(limit)):
            break
    return selected


def filter_signals_for_report(
    ctx: ServiceContext,
    *,
    limit: int = 100,
    classification: Optional[str] = None,
    source_name: Optional[str] = None,
    signal_type: Optional[str] = None,
    min_relevance: float = 0.0,
    min_confidence: float = 0.0,
    reviewed_only: bool = True,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    query: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Select up to `limit` signals from the DB filtered by signal parameters."""
    all_sigs = ctx.signals.get_all(include_excluded=False, reviewed_only=reviewed_only)
    selected: list[dict[str, Any]] = []
    q_low = query.strip().lower() if query and query.strip() else None

    for s in all_sigs:
        cls_name = str(s.get("classification") or "unclassified")
        src_name = str(s.get("source_name") or "unknown")
        sig_type = str(s.get("signal_type") or "")
        rel = float(s.get("relevance_score") or 0.0)
        conf = float(
            s.get("classification_confidence")
            if s.get("classification_confidence") is not None
            else (s.get("confidence_score") or 0.0)
        )
        col_date = str(s.get("collection_date") or s.get("created_at") or "")[:10]

        if (
            classification
            and classification.lower() != "all"
            and cls_name.lower() != classification.strip().lower()
        ):
            continue
        if (
            source_name
            and source_name.lower() != "all"
            and src_name.lower() != source_name.strip().lower()
        ):
            continue
        if (
            signal_type
            and signal_type.lower() != "all"
            and sig_type.lower() != signal_type.strip().lower()
        ):
            continue
        if rel < min_relevance:
            continue
        if conf < min_confidence:
            continue
        if date_from and col_date and col_date < date_from[:10]:
            continue
        if date_to and col_date and col_date > date_to[:10]:
            continue
        if q_low:
            blob = f"{s.get('title') or ''} {s.get('description') or ''} {s.get('content') or ''}".lower()
            if q_low not in blob:
                continue

        item = dict(s)
        item["classification_confidence"] = conf
        selected.append(item)
        if len(selected) >= max(1, int(limit)):
            break
    return selected


def generate_scenarios_report(
    output_path: str | Path,
    *,
    ctx: Optional[ServiceContext] = None,
    db_path: Optional[str | Path] = None,
    limit: int = 10,
    method: Optional[str] = None,
    status: Optional[str] = None,
    model_name: Optional[str] = None,
    seed: Optional[int] = None,
    min_horizon: Optional[int] = None,
    max_horizon: Optional[int] = None,
    takeoff_speed: Optional[str] = None,
    param_filters: Optional[Sequence[str]] = None,
    snapshot_id: Optional[str] = None,
    allow_dirty: bool = False,
    title: str = "OASIOS Selected Scenarios Report",
    phase_space_spec: Optional[dict[str, Any]] = None,
) -> Path:
    """Generate a PDF report of up to `limit` (default 10) parameter-filtered scenarios."""
    git_info = _get_git_provenance()
    if git_info.get("dirty") and not allow_dirty:
        raise RuntimeError(
            "Refusing to generate report from a dirty git working tree (-dirty); "
            "commit your changes or pass --allow-dirty."
        )

    owns_ctx = ctx is None
    active_ctx = (
        ctx
        if ctx is not None
        else open_services(db_path=db_path, with_ollama=False, snapshot_id=snapshot_id)
    )
    try:
        selected = filter_scenarios_for_report(
            active_ctx,
            limit=limit,
            method=method,
            status=status,
            model_name=model_name,
            seed=seed,
            min_horizon=min_horizon,
            max_horizon=max_horizon,
            takeoff_speed=takeoff_speed,
            param_filters=param_filters,
        )
        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        base_styles = getSampleStyleSheet()
        styles = {
            "Title": ParagraphStyle(
                "ReportTitle",
                parent=base_styles["Title"],
                fontSize=18,
                textColor=colors.HexColor("#0f172a"),
                spaceAfter=6,
            ),
            "SectionHeading": ParagraphStyle(
                "SecHead",
                parent=base_styles["Heading2"],
                fontSize=13,
                textColor=colors.HexColor("#1e3a8a"),
                spaceBefore=10,
                spaceAfter=6,
            ),
            "SubHeading": ParagraphStyle(
                "SubHead",
                parent=base_styles["Heading3"],
                fontSize=10.5,
                textColor=colors.HexColor("#1f2937"),
                spaceBefore=6,
                spaceAfter=3,
            ),
            "Body": ParagraphStyle(
                "BodyText",
                parent=base_styles["BodyText"],
                fontSize=9.5,
                leading=13,
                spaceAfter=6,
            ),
            "Caption": ParagraphStyle(
                "VizCaption",
                parent=base_styles["BodyText"],
                fontSize=8.5,
                leading=11.5,
                textColor=colors.HexColor("#475569"),
                spaceAfter=4,
            ),
            "Cell": ParagraphStyle(
                "TableCell",
                parent=base_styles["BodyText"],
                fontSize=8,
                leading=10,
                spaceAfter=0,
            ),
        }
        story: list[Any] = [Paragraph(title, styles["Title"]), Spacer(1, 0.08 * inch)]
        _build_provenance_header(
            active_ctx,
            story,
            styles,
            sections=["scenarios_detail"],
            reviewed_only=True,
            git_info=git_info,
        )
        filter_desc = (
            f"limit={limit}, method={method or 'all'}, status={status or 'all'}, model={model_name or 'all'}, "
            f"seed={seed if seed is not None else 'all'}, horizon=[{min_horizon or '*'}..{max_horizon or '*'}], "
            f"takeoff={takeoff_speed or 'all'}, param_filters={list(param_filters or ())}"
        )
        story.append(
            Paragraph(
                f"Selected Scenarios (n={len(selected)})", styles["SectionHeading"]
            )
        )
        story.append(Paragraph(f"Active filters: {filter_desc}", styles["Caption"]))

        if selected:
            t_rows = [
                ["Title", "Method", "Status", "Horizon", "Takeoff", "Model", "Seed"]
            ]
            for r in selected:
                raw_status = str(
                    r.get("validation_status") or r.get("status") or "draft"
                )
                status_str = "well-formed" if raw_status == "validated" else raw_status
                t_rows.append(
                    [
                        Paragraph(str(r.get("title") or "Untitled"), styles["Cell"]),
                        str(r.get("generation_method") or ""),
                        status_str,
                        str(
                            r.get("target_horizon_years")
                            or r.get("horizon_years")
                            or ""
                        ),
                        str(r.get("takeoff_speed") or ""),
                        Paragraph(
                            f"{r.get('model_name') or 'unspecified'} ({r.get('model_version') or 'unpinned'})",
                            styles["Cell"],
                        ),
                        str(r.get("random_seed") or ""),
                    ]
                )
            story.append(
                _styled_table(
                    t_rows,
                    col_widths=[
                        1.8 * inch,
                        0.85 * inch,
                        0.75 * inch,
                        0.55 * inch,
                        0.9 * inch,
                        1.0 * inch,
                        0.45 * inch,
                    ],
                )
            )
            story.append(Spacer(1, 0.14 * inch))

            from xml.sax.saxutils import escape as _xml_escape

            for idx, r in enumerate(selected, start=1):
                params = r.get("parameters") or {}
                econ = params.get("economic_transformation") or {}
                gov = params.get("governance_regime") or {}
                align = params.get("alignment_and_control") or {}
                gen_date = (
                    str(r.get("created_at") or "")[:19].replace("T", " ") or "unknown"
                )
                model_str = f"{r.get('model_name') or 'unspecified'} ({r.get('model_version') or 'unpinned'})"
                story.append(
                    Paragraph(
                        f"{idx}. {_xml_escape(str(r.get('title') or 'Untitled'))} ({str(r['id'])[:8]})",
                        styles["SubHeading"],
                    )
                )
                story.append(
                    Paragraph(
                        f"<b>Model:</b> {_xml_escape(model_str)} | "
                        f"<b>Generated:</b> {_xml_escape(gen_date)} | "
                        f"<b>Method:</b> {_xml_escape(str(r.get('generation_method') or ''))} | "
                        f"<b>Seed:</b> {r.get('random_seed')}",
                        styles["Caption"],
                    )
                )
                story.append(
                    Paragraph(
                        f"Productivity: {econ.get('productivity_multiplier', 'n/a')} | "
                        f"Governance: {gov.get('regulatory_model', 'n/a')} | "
                        f"Alignment maturity: {align.get('alignment_maturity', 'n/a')} | "
                        f"Corrigibility: {align.get('corrigibility', 'n/a')}",
                        styles["Caption"],
                    )
                )
                if r.get("summary"):
                    story.append(
                        Paragraph(
                            f"<b>Executive Summary:</b> {_xml_escape(str(r['summary']))}",
                            styles["Body"],
                        )
                    )

                arcs = r.get("narrative_arcs") or {}
                if isinstance(arcs, dict) and any(arcs.values()):
                    story.append(Paragraph("<b>Narrative Arcs:</b>", styles["Body"]))
                    for arc_key in (
                        "catalyst",
                        "acceleration",
                        "inflection_point",
                        "stabilization",
                    ):
                        if arcs.get(arc_key):
                            story.append(
                                Paragraph(
                                    f"• <b>{arc_key.replace('_', ' ').title()}:</b> {_xml_escape(str(arcs[arc_key]))}",
                                    styles["Caption"],
                                )
                            )
                elif r.get("narrative"):
                    story.append(
                        Paragraph(
                            f"<b>Narrative:</b> {_xml_escape(str(r['narrative']))}",
                            styles["Body"],
                        )
                    )

                imps = r.get("implications") or {}
                if isinstance(imps, dict) and any(imps.values()):
                    story.append(Paragraph("<b>Implications:</b>", styles["Body"]))
                    for imp_key in (
                        "economic",
                        "geopolitical",
                        "societal",
                        "alignment",
                    ):
                        if imps.get(imp_key):
                            story.append(
                                Paragraph(
                                    f"• <b>{imp_key.title()}:</b> {_xml_escape(str(imps[imp_key]))}",
                                    styles["Caption"],
                                )
                            )

                wcs = r.get("wildcards") or []
                if wcs:
                    wc_text = "; ".join(_xml_escape(str(w)) for w in wcs)
                    story.append(
                        Paragraph(f"<b>Wildcards:</b> {wc_text}", styles["Body"])
                    )

                linked = r.get("linked_signals") or []
                if linked:
                    story.append(
                        Paragraph(
                            f"<b>Linked Signals (n={len(linked)}):</b>", styles["Body"]
                        )
                    )
                    for sig in linked:
                        rel_desc = (
                            f" — {sig.get('relationship_description')}"
                            if sig.get("relationship_description")
                            else ""
                        )
                        story.append(
                            Paragraph(
                                f"• [{_xml_escape(str(sig.get('source_name') or 'unknown'))} | "
                                f"{_xml_escape(str(sig.get('classification') or 'unclassified'))}] "
                                f"{_xml_escape(str(sig.get('title') or ''))}{_xml_escape(rel_desc)}",
                                styles["Caption"],
                            )
                        )
                else:
                    story.append(
                        Paragraph(
                            "<b>Linked Signals:</b> none (speculative / unlinked)",
                            styles["Caption"],
                        )
                    )
                story.append(Spacer(1, 0.1 * inch))
        else:
            story.append(
                Paragraph(
                    "No scenarios matched the specified parameter filters.",
                    styles["Body"],
                )
            )

        if phase_space_spec:
            from analysis.pdf_report_sections import ReportTracker as _RT

            _append_phase_space_chart(
                active_ctx, story, styles, _RT(), phase_space_spec
            )

        doc = SimpleDocTemplate(
            str(out_file),
            pagesize=letter,
            title=title,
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


def generate_signals_report(
    output_path: str | Path,
    *,
    ctx: Optional[ServiceContext] = None,
    db_path: Optional[str | Path] = None,
    limit: int = 100,
    classification: Optional[str] = None,
    source_name: Optional[str] = None,
    signal_type: Optional[str] = None,
    min_relevance: float = 0.0,
    min_confidence: float = 0.0,
    reviewed_only: bool = True,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    query: Optional[str] = None,
    allow_dirty: bool = False,
    title: str = "OASIOS Filtered Signals Report",
) -> Path:
    """Generate a PDF report of up to `limit` (default 100) parameter-filtered signals."""
    git_info = _get_git_provenance()
    if git_info.get("dirty") and not allow_dirty:
        raise RuntimeError(
            "Refusing to generate report from a dirty git working tree (-dirty); "
            "commit your changes or pass --allow-dirty."
        )

    owns_ctx = ctx is None
    active_ctx = (
        ctx if ctx is not None else open_services(db_path=db_path, with_ollama=False)
    )
    try:
        selected = filter_signals_for_report(
            active_ctx,
            limit=limit,
            classification=classification,
            source_name=source_name,
            signal_type=signal_type,
            min_relevance=min_relevance,
            min_confidence=min_confidence,
            reviewed_only=reviewed_only,
            date_from=date_from,
            date_to=date_to,
            query=query,
        )
        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        base_styles = getSampleStyleSheet()
        styles = {
            "Title": ParagraphStyle(
                "ReportTitle",
                parent=base_styles["Title"],
                fontSize=18,
                textColor=colors.HexColor("#0f172a"),
                spaceAfter=6,
            ),
            "SectionHeading": ParagraphStyle(
                "SecHead",
                parent=base_styles["Heading2"],
                fontSize=13,
                textColor=colors.HexColor("#1e3a8a"),
                spaceBefore=10,
                spaceAfter=6,
            ),
            "SubHeading": ParagraphStyle(
                "SubHead",
                parent=base_styles["Heading3"],
                fontSize=10.5,
                textColor=colors.HexColor("#1f2937"),
                spaceBefore=6,
                spaceAfter=3,
            ),
            "Body": ParagraphStyle(
                "BodyText",
                parent=base_styles["BodyText"],
                fontSize=9.5,
                leading=13,
                spaceAfter=6,
            ),
            "Caption": ParagraphStyle(
                "VizCaption",
                parent=base_styles["BodyText"],
                fontSize=8.5,
                leading=11.5,
                textColor=colors.HexColor("#475569"),
                spaceAfter=4,
            ),
            "Cell": ParagraphStyle(
                "TableCell",
                parent=base_styles["BodyText"],
                fontSize=7.5,
                leading=9.5,
                spaceAfter=0,
            ),
        }
        story: list[Any] = [Paragraph(title, styles["Title"]), Spacer(1, 0.08 * inch)]
        _build_provenance_header(
            active_ctx,
            story,
            styles,
            sections=["signals_detail"],
            reviewed_only=reviewed_only,
            git_info=git_info,
        )
        filter_desc = (
            f"limit={limit}, scope={'reviewed_only' if reviewed_only else 'full_corpus'}, "
            f"classification={classification or 'all'}, source={source_name or 'all'}, "
            f"type={signal_type or 'all'}, min_rel={min_relevance}, min_conf={min_confidence}, "
            f"dates=[{date_from or '*'}..{date_to or '*'}], query={query or 'none'}"
        )
        story.append(
            Paragraph(f"Selected Signals (n={len(selected)})", styles["SectionHeading"])
        )
        story.append(Paragraph(f"Active filters: {filter_desc}", styles["Caption"]))

        if selected:
            t_rows = [
                [
                    "#",
                    "Title",
                    "Classification",
                    "Source",
                    "Rel",
                    "Conf",
                    "Date",
                    "Review",
                ]
            ]
            for idx, s in enumerate(selected, start=1):
                t_rows.append(
                    [
                        str(idx),
                        Paragraph(str(s.get("title") or "Untitled"), styles["Cell"]),
                        Paragraph(
                            str(s.get("classification") or "unclassified"),
                            styles["Cell"],
                        ),
                        str(s.get("source_name") or "unknown"),
                        f"{float(s.get('relevance_score') or 0.0):.2f}",
                        f"{float(s.get('classification_confidence') or 0.0):.2f}",
                        str(s.get("collection_date") or s.get("created_at") or "")[:10],
                        str(s.get("review_status_at_collection") or "unreviewed"),
                    ]
                )
            story.append(
                _styled_table(
                    t_rows,
                    col_widths=[
                        0.3 * inch,
                        2.2 * inch,
                        1.15 * inch,
                        0.75 * inch,
                        0.4 * inch,
                        0.4 * inch,
                        0.65 * inch,
                        0.65 * inch,
                    ],
                )
            )
        else:
            story.append(
                Paragraph(
                    "No signals matched the specified filter criteria.", styles["Body"]
                )
            )

        doc = SimpleDocTemplate(
            str(out_file),
            pagesize=letter,
            title=title,
            leftMargin=0.65 * inch,
            rightMargin=0.65 * inch,
            topMargin=0.7 * inch,
            bottomMargin=0.7 * inch,
        )
        doc.build(story)
        return out_file
    finally:
        if owns_ctx:
            active_ctx.close()
