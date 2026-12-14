"""Session 27 PDF report helpers: numbered canvas, TOC, metric boxes, findings, deltas, and appendices."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any, Optional, Sequence

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import (
    ParagraphStyle as _PStyle,
)
from reportlab.lib.styles import (
    getSampleStyleSheet as _getSS,
)
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from analysis.metric_registry import (
    find_pending_definitions,
    format_how_to_read_box,
    load_metric_registry,
)
from analysis.pdf_charts import render_chart_to_matplotlib
from analysis.report_findings import FINDINGS_FOOTER


def wrap_long_token(text: Any, chunk: int = 24) -> str:
    """Insert zero-width spaces into long unbroken tokens (hashes, digests, IDs) for clean wrapping."""
    s = str(text or "")
    if len(s) <= chunk or " " in s:
        return s
    return "\u200b".join(s[i : i + chunk] for i in range(0, len(s), chunk))


class NumberedCanvas(rl_canvas.Canvas):
    """Canvas that stamps 'Page X of Y' and report scope in the footer of every page."""

    def __init__(
        self, *args: Any, footer_label: str = "OASIOS Observatory", **kwargs: Any
    ) -> None:
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []
        self._footer_label = footer_label

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_footer(num_pages)
            super().showPage()
        super().save()

    def _draw_footer(self, page_count: int) -> None:
        self.saveState()
        self.setFont("Helvetica", 7.5)
        self.setFillColor(colors.HexColor("#64748b"))
        self.drawString(0.75 * inch, 0.42 * inch, self._footer_label)
        self.drawRightString(
            letter[0] - 0.75 * inch,
            0.42 * inch,
            f"Page {self._pageNumber} of {page_count}",
        )
        self.restoreState()


class TrackingDocTemplate(SimpleDocTemplate):
    """SimpleDocTemplate that records page numbers of tagged headings/captions for TOC."""

    def __init__(
        self,
        *args: Any,
        toc_records: Optional[list[dict[str, Any]]] = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.toc_records = toc_records if toc_records is not None else []

    def afterFlowable(self, flowable: Any) -> None:
        tag = getattr(flowable, "_oasios_toc_tag", None)
        if tag is not None:
            self.toc_records.append(
                {
                    "kind": tag["kind"],
                    "title": tag["title"],
                    "page": self.page,
                }
            )


def tag_toc_flowable(flowable: Any, kind: str, title: str) -> Any:
    flowable._oasios_toc_tag = {"kind": kind, "title": title}
    return flowable


class ReportTracker:
    """Tracks figure/table numbering and all metric IDs used across a report build."""

    def __init__(self, *, registry: Optional[dict[str, dict[str, Any]]] = None) -> None:
        self.figure_num = 0
        self.table_num = 0
        self.used_metrics: list[str] = []
        self.unavailable_items: list[dict[str, str]] = []
        self.registry = registry if registry is not None else load_metric_registry()

    def next_figure(self) -> int:
        self.figure_num += 1
        return self.figure_num

    def next_table(self) -> int:
        self.table_num += 1
        return self.table_num

    def add_unavailable(self, component: str, reason: str, what_is_needed: str) -> None:
        self.unavailable_items.append(
            {
                "component": component,
                "reason": reason,
                "what_is_needed": what_is_needed,
            }
        )

    def register_metrics(self, metric_ids: Sequence[str]) -> None:
        for mid in metric_ids:
            if mid not in self.used_metrics:
                self.used_metrics.append(mid)


_LOCAL_CELL = _PStyle(
    "LocalAutoCell",
    parent=_getSS()["BodyText"],
    fontSize=7.5,
    leading=9.5,
    spaceAfter=0,
)
_LOCAL_HDR = _PStyle(
    "LocalAutoHdr",
    parent=_getSS()["BodyText"],
    fontName="Helvetica-Bold",
    fontSize=7.5,
    leading=9.5,
    textColor=colors.white,
    spaceAfter=0,
)


def _styled_table_local(
    rows: list[list[Any]], col_widths: Optional[list[float]] = None
) -> Table:
    wrapped: list[list[Any]] = []
    for r_idx, row in enumerate(rows):
        wrow: list[Any] = []
        for cell in row:
            if isinstance(cell, str) and len(cell) > 10:
                st = _LOCAL_HDR if r_idx == 0 else _LOCAL_CELL
                safe = (
                    cell.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                )
                wrow.append(Paragraph(safe, st))
            else:
                wrow.append(cell)
        wrapped.append(wrow)
    tbl = Table(wrapped, colWidths=col_widths, repeatRows=1)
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


def _how_to_read_box_flowable(
    styles: dict[str, Any],
    metric_ids: Sequence[str],
    tracker: ReportTracker,
) -> Table:
    tracker.register_metrics(metric_ids)
    box = format_how_to_read_box(metric_ids, registry=tracker.registry)
    text = f"<b>How to read this:</b> {box['text']}"
    tbl = Table([[Paragraph(text, styles["Cell"])]], colWidths=[6.9 * inch])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#94a3b8")),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return tbl


def add_session26_figure_block(
    story: list[Any],
    styles: dict[str, Any],
    tracker: ReportTracker,
    *,
    chart_result: dict[str, Any],
    metric_ids: Sequence[str],
    caption: Optional[str] = None,
) -> None:
    """Render a Session 26 chart result into the PDF, routing insufficient_data to the Not Yet Available table."""
    tracker.register_metrics(metric_ids)
    meta = chart_result.get("metadata") or {}
    import re as _re

    raw_title = str(caption or chart_result.get("title") or "Chart")
    title = _re.sub(
        r"^(?:Visualization|Figure)\s*(?:\d+\s*)?:\s*", "", raw_title
    ).strip()
    if chart_result.get("status") == "insufficient_data":
        reason = str(chart_result.get("reason") or "Below minimum data threshold.")
        tracker.add_unavailable(
            component=title,
            reason=reason,
            what_is_needed=f"Collect or evaluate sufficient data for {meta.get('scope') or 'this scope'}.",
        )
        return

    fnum = tracker.next_figure()
    cap_text = f"Figure {fnum}: {title}"
    n_val = meta.get("n", 0)
    scope = str(meta.get("scope") or "all")
    label = str(meta.get("badge") or "tool diagnostics")

    fig, alt_text = render_chart_to_matplotlib(chart_result)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    import matplotlib.pyplot as plt

    plt.close(fig)
    buf.seek(0)
    img = Image(buf, width=6.2 * inch, height=2.6 * inch)
    # Attach alt text as PDF/flowable metadata (not visible body text)
    img._oasios_alt_text = alt_text

    head_p = tag_toc_flowable(
        Paragraph(cap_text, styles["SubHeading"]),
        "figure",
        f"{fnum}. {title}",
    )
    meta_p = Paragraph(
        f"n={n_val} | scope={scope} | label={label}",
        styles["Caption"],
    )
    htr_box = _how_to_read_box_flowable(styles, metric_ids, tracker)
    story.append(
        KeepTogether(
            [
                head_p,
                meta_p,
                img,
                Spacer(1, 0.05 * inch),
                htr_box,
                Spacer(1, 0.14 * inch),
            ]
        )
    )


def build_not_yet_available_table(
    story: list[Any],
    styles: dict[str, Any],
    tracker: ReportTracker,
) -> None:
    """Render a single consolidated 'Not Yet Available' table for insufficient-data components."""
    if not tracker.unavailable_items:
        return
    story.append(
        tag_toc_flowable(
            Paragraph(
                "Not Yet Available (Insufficient Data Components)",
                styles["SectionHeading"],
            ),
            "section",
            "Not Yet Available",
        )
    )
    rows = [["Component", "Reason", "What Is Needed"]]
    for item in tracker.unavailable_items:
        rows.append(
            [
                Paragraph(item["component"], styles["Cell"]),
                Paragraph(item["reason"], styles["Cell"]),
                Paragraph(item["what_is_needed"], styles["Cell"]),
            ]
        )
    story.append(
        _styled_table_local(rows, col_widths=[2.1 * inch, 2.4 * inch, 2.4 * inch])
    )
    story.append(Spacer(1, 0.14 * inch))


def add_numbered_table_block(
    story: list[Any],
    styles: dict[str, Any],
    tracker: ReportTracker,
    *,
    caption: str,
    rows: list[list[Any]],
    col_widths: Optional[list[float]],
    n_val: int,
    scope: str,
    label: str,
    metric_ids: Sequence[str],
) -> None:
    """Render a numbered table with n/scope/label metadata and How-to-read box."""
    tnum = tracker.next_table()
    cap_text = f"Table {tnum}: {caption}"
    head_p = tag_toc_flowable(
        Paragraph(cap_text, styles["SubHeading"]),
        "table",
        f"{tnum}. {caption}",
    )
    meta_p = Paragraph(f"n={n_val} | scope={scope} | label={label}", styles["Caption"])
    tbl = _styled_table_local(rows, col_widths=col_widths)
    htr_box = _how_to_read_box_flowable(styles, metric_ids, tracker)
    story.append(
        KeepTogether(
            [
                head_p,
                meta_p,
                tbl,
                Spacer(1, 0.05 * inch),
                htr_box,
                Spacer(1, 0.14 * inch),
            ]
        )
    )


def build_toc_section(
    story: list[Any],
    styles: dict[str, Any],
    toc_entries: Optional[list[dict[str, Any]]],
) -> None:
    story.append(Paragraph("Table of Contents", styles["SectionHeading"]))
    if not toc_entries:
        story.append(Paragraph("Contents populated on final pass.", styles["Caption"]))
        return
    rows = [["Type", "Entry", "Page"]]
    for e in toc_entries:
        rows.append(
            [
                str(e["kind"]).title(),
                Paragraph(str(e["title"]), styles["Cell"]),
                str(e["page"]),
            ]
        )
    story.append(
        _styled_table_local(rows, col_widths=[0.9 * inch, 5.2 * inch, 0.8 * inch])
    )
    story.append(PageBreak())


def build_how_to_read_page(story: list[Any], styles: dict[str, Any]) -> None:
    story.append(
        tag_toc_flowable(
            Paragraph("How to Read This Report", styles["SectionHeading"]),
            "section",
            "How to Read This Report",
        )
    )
    bullets = [
        "<b>Purpose:</b> OASIOS is an exploratory research instrument, not a predictive forecasting engine. Scenario counts reflect generator configuration, not real-world likelihood.",
        "<b>World Signals vs. Tool Diagnostics:</b> World Signals (empirical indicators, coverage-adjusted signals, resolved claims, signpost alignment) are strictly separated from Tool Diagnostics (scenario counts, rejection rates, narrative audits, collection health).",
        "<b>Well-Formed vs. Accurate:</b> 'Well-formed' means a scenario passed structural, semantic, and consistency checks; it does not mean the narrative is empirically accurate.",
        "<b>Epistemic Labels:</b> Records separate Imagined, Evidence-supported, Predicted, and Resolved statements. Language-model assessments are never treated as independent confirmation.",
        "<b>Uncertainty & Thresholds:</b> Uncertainty intervals are labeled 'conditional on the model structure'. Thin data below minimum thresholds renders an 'Insufficient data' panel rather than empty axes or fitted lines.",
        "<b>Metric Definitions:</b> Every figure and table carries a 'How to read this' box from config/metrics.yaml. Metrics without a human-authored definition are marked 'Definition pending'.",
    ]
    for b in bullets:
        story.append(Paragraph(f"- {b}", styles["Body"]))
    story.append(PageBreak())


def build_executive_summary_and_findings(
    ctx: Any,
    story: list[Any],
    styles: dict[str, Any],
    tracker: ReportTracker,
    *,
    reviewed_only: bool,
    report_type: str,
    previous_run: Optional[dict[str, Any]],
    git_info: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Build Executive Summary, Findings Engine table, and 'What changed since the last report'."""
    from analysis.report_model.builders.findings import build_findings_bundle

    scope_label = "reviewed_only" if reviewed_only else "full_corpus"
    f_bundle = build_findings_bundle(
        ctx,
        reviewed_only=reviewed_only,
        previous_run=previous_run,
        git_info=git_info,
    )
    findings_res = f_bundle["findings_res"]
    findings = findings_res["findings"]
    snap_metrics = findings_res["metrics_snapshot"]

    story.append(
        tag_toc_flowable(
            Paragraph(
                "Executive Summary & Data-Quality Findings", styles["SectionHeading"]
            ),
            "section",
            "Executive Summary & Data-Quality Findings",
        )
    )

    sum_rows = [["Metric", "Value"]]
    for k, v in snap_metrics.items():
        sum_rows.append([str(k), str(v)])
    add_numbered_table_block(
        story,
        styles,
        tracker,
        caption="Observatory Key Metrics Snapshot",
        rows=sum_rows,
        col_widths=[3.6 * inch, 3.3 * inch],
        n_val=len(snap_metrics),
        scope=scope_label,
        label="tool diagnostics",
        metric_ids=[
            "experiments_count",
            "scenarios_well_formed_count",
            "scenarios_rejected_count",
            "signals_count",
            "unclassified_share",
            "corroboration_count",
        ],
    )

    story.append(Paragraph("Rule-Based Findings", styles["SubHeading"]))
    if findings:
        f_rows = [
            [
                "ID",
                "Severity",
                "Metric",
                "Value / Threshold",
                "Statement",
                "Related Figure",
            ]
        ]
        for f in findings:
            f_rows.append(
                [
                    Paragraph(str(f["id"]), styles["Cell"]),
                    str(f["severity"]),
                    Paragraph(str(f["metric"]), styles["Cell"]),
                    f"{f['value']} (thr={f['threshold']})",
                    Paragraph(str(f["statement"]), styles["Cell"]),
                    Paragraph(str(f["figure"]), styles["Cell"]),
                ]
            )
        story.append(
            _styled_table_local(
                f_rows,
                col_widths=[
                    1.15 * inch,
                    0.65 * inch,
                    1.05 * inch,
                    0.95 * inch,
                    2.0 * inch,
                    1.1 * inch,
                ],
            )
        )
    else:
        story.append(
            Paragraph(
                "No data-quality or tool-diagnostic findings triggered.", styles["Body"]
            )
        )
    story.append(Paragraph(FINDINGS_FOOTER, styles["Caption"]))
    story.append(Spacer(1, 0.1 * inch))

    next_actions = findings_res.get("next_actions") or []
    story.append(Paragraph("Next Actions", styles["SubHeading"]))
    if next_actions:
        for act in next_actions:
            story.append(
                Paragraph(
                    f"- [{act['priority']}] {act['action']} ({act['finding_id']})",
                    styles["Body"],
                )
            )
    else:
        story.append(Paragraph("No immediate actions triggered.", styles["Body"]))
    story.append(Spacer(1, 0.08 * inch))

    # What changed since the last report
    delta = f_bundle["delta"]
    story.append(Paragraph("What Changed Since the Last Report", styles["SubHeading"]))
    story.append(Paragraph(delta["message"], styles["Body"]))
    if delta["has_previous"]:
        d_rows = [["Metric", "Previous", "Current", "Delta"]]
        for d in delta["metric_deltas"]:
            d_rows.append(
                [
                    str(d["metric"]),
                    str(d["previous"]),
                    str(d["current"]),
                    str(d["delta"]),
                ]
            )
        if len(d_rows) > 1:
            story.append(
                _styled_table_local(
                    d_rows, col_widths=[2.7 * inch, 1.4 * inch, 1.4 * inch, 1.4 * inch]
                )
            )
        story.append(
            Paragraph(
                f"New findings: {', '.join(delta['new_findings']) or 'none'} | "
                f"Resolved findings: {', '.join(delta['resolved_findings']) or 'none'} | "
                f"Persisting findings: {', '.join(delta['persisting_findings']) or 'none'}",
                styles["Caption"],
            )
        )
    story.append(PageBreak())
    return findings_res


def build_appendices(
    story: list[Any],
    styles: dict[str, Any],
    tracker: ReportTracker,
    *,
    git_info: dict[str, Any],
    report_type: str,
    glossary_path: Optional[Path] = None,
    versions_info: Optional[dict[str, Any]] = None,
) -> None:
    """Build Appendices A (Metric Dictionary), B (Limits), C (Versions), D (Glossary Excerpt)."""
    story.append(PageBreak())
    build_not_yet_available_table(story, styles, tracker)
    story.append(
        tag_toc_flowable(
            Paragraph("Appendix A: Metric Dictionary", styles["SectionHeading"]),
            "section",
            "Appendix A: Metric Dictionary",
        )
    )
    metric_ids = tracker.used_metrics or sorted(tracker.registry.keys())
    pending = find_pending_definitions(metric_ids, registry=tracker.registry)
    if pending:
        story.append(
            Paragraph(
                f"Metrics with missing or TODO definitions (Definition pending): {', '.join(pending)}",
                styles["Caption"],
            )
        )
    m_rows = [["ID", "Name", "Definition", "Unit", "Does Not Show", "Produced By"]]
    for mid in metric_ids:
        entry = tracker.registry.get(mid) or {}
        raw_def = str(entry.get("definition") or "").strip()
        defn_disp = (
            "Definition pending"
            if (not raw_def or raw_def.upper() == "TODO")
            else raw_def
        )
        m_rows.append(
            [
                Paragraph(str(mid), styles["Cell"]),
                Paragraph(str(entry.get("name") or mid), styles["Cell"]),
                Paragraph(defn_disp, styles["Cell"]),
                Paragraph(str(entry.get("unit") or "n/a"), styles["Cell"]),
                Paragraph(str(entry.get("does_not_show") or "n/a"), styles["Cell"]),
                Paragraph(str(entry.get("produced_by") or "n/a"), styles["Cell"]),
            ]
        )
    story.append(
        _styled_table_local(
            m_rows,
            col_widths=[
                1.1 * inch,
                1.1 * inch,
                1.2 * inch,
                0.85 * inch,
                1.65 * inch,
                1.0 * inch,
            ],
        )
    )

    story.append(Spacer(1, 0.14 * inch))
    story.append(
        tag_toc_flowable(
            Paragraph(
                "Appendix B: Limits & Methodological Caveats", styles["SectionHeading"]
            ),
            "section",
            "Appendix B: Limits & Methodological Caveats",
        )
    )
    limits = [
        "Scenarios are structured exploratory descriptions, not calibrated predictions.",
        "Well-formed status checks structural, semantic, and consistency rules only.",
        "Evidence-based parameter shifts depend on a hand-authored influence model.",
        "Language-model outputs are never treated as independent empirical confirmation.",
    ]
    for lim in limits:
        story.append(Paragraph(f"- {lim}", styles["Body"]))

    story.append(Spacer(1, 0.14 * inch))
    story.append(
        tag_toc_flowable(
            Paragraph("Appendix C: Versions & Provenance", styles["SectionHeading"]),
            "section",
            "Appendix C: Versions & Provenance",
        )
    )
    from core.version import APP_VERSION

    vinfo = versions_info or {}
    v_rows = [
        ["Component", "Version / Value"],
        ["Application Version", f"v{vinfo.get('app_version') or APP_VERSION}"],
        ["Report Type", report_type],
        ["Influence Model", str(vinfo.get("influence_model_version") or "n/a")],
        ["Consistency Matrix", str(vinfo.get("consistency_matrix_version") or "n/a")],
        [
            "Prompt Version(s)",
            Paragraph(
                str(vinfo.get("prompt_versions") or "none recorded"), styles["Cell"]
            ),
        ],
        ["Schema / Migration Level", str(vinfo.get("schema_level") or "n/a")],
        ["Git Commit", wrap_long_token(git_info.get("commit") or "unavailable")],
        ["Metric Registry", "config/metrics.yaml v1.0"],
        ["Report Thresholds", "config/report_thresholds.yaml v1.0"],
    ]
    story.append(_styled_table_local(v_rows, col_widths=[2.4 * inch, 4.5 * inch]))

    story.append(Spacer(1, 0.14 * inch))
    story.append(
        tag_toc_flowable(
            Paragraph("Appendix D: Glossary Excerpt", styles["SectionHeading"]),
            "section",
            "Appendix D: Glossary Excerpt",
        )
    )
    gpath = glossary_path or (
        Path(__file__).resolve().parents[1] / "docs" / "GLOSSARY.md"
    )
    if gpath.exists():
        import re as _re

        for line in gpath.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                s = _re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
                s = _re.sub(r"\*(.+?)\*", r"<i>\1</i>", s)
                s = _re.sub(r"`(.+?)`", '<font name="Courier">\\1</font>', s)
                story.append(Paragraph(s, styles["Body"]))
    else:
        story.append(Paragraph("docs/GLOSSARY.md not found.", styles["Caption"]))
