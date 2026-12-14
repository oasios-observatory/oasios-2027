"""Central ReportModel assembler."""

from __future__ import annotations

from typing import Any, Optional

from analysis.report_model.builders.dashboard import build_dashboard_bundle
from analysis.report_model.builders.findings import build_findings_bundle
from analysis.report_model.builders.provenance import build_provenance_bundle
from analysis.report_model.labels import format_label
from analysis.report_model.models import REPORT_TYPE_PRESETS, ReportModel, Section


def assemble_report_model(
    ctx: Any,
    *,
    title: str = "OASIOS Observatory Research Report",
    report_type: str = "full",
    reviewed_only: bool = True,
    allow_unreviewed: bool = False,
    allow_dirty: bool = False,
    git_info: Optional[dict[str, Any]] = None,
    previous_run: Optional[dict[str, Any]] = None,
    page_size: str = "letter",
) -> ReportModel:
    """Assemble a ReportModel and assign sequential central figure numbers."""
    chosen = list(REPORT_TYPE_PRESETS.get(report_type, REPORT_TYPE_PRESETS["full"]))
    meta, _ = build_provenance_bundle(
        ctx,
        title=title,
        report_type=report_type,
        sections=chosen,
        reviewed_only=reviewed_only,
        allow_unreviewed=allow_unreviewed,
        allow_dirty=allow_dirty,
        git_info=git_info,
        page_size=page_size,
    )
    f_bundle = build_findings_bundle(
        ctx, reviewed_only=reviewed_only, previous_run=previous_run, git_info=git_info
    )
    d_bundle = build_dashboard_bundle(ctx, reviewed_only=reviewed_only)

    sections: list[Section] = []
    for sec_id in chosen:
        if sec_id == "dashboard":
            sections.append(d_bundle["section"])
        else:
            sections.append(
                Section(
                    id=sec_id,
                    title=format_label(sec_id),
                    empty_reason="Section extraction pending in later Strangler step.",
                    what_is_needed="Extract section builder in Stage B Steps 4-8.",
                )
            )

    # Central figure numbering across all non-suppressed figures
    fig_num = 0
    for sec in sections:
        for fig in sec.figures:
            if not fig.suppressed:
                fig_num += 1
                fig.number = fig_num

    return ReportModel(
        meta=meta,
        population=d_bundle["population"],
        kpis=d_bundle["kpis"],
        findings=f_bundle["findings"],
        actions=f_bundle["actions"],
        changes=f_bundle["changes"],
        sections=sections,
        appendices=[],
    )
