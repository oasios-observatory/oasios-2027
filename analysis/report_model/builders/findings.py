"""Step 2 builder: Findings, Actions, Changes, and Snapshot KPIs."""

from __future__ import annotations

from typing import Any, Optional

from analysis.report_findings import compare_report_runs, evaluate_report_findings
from analysis.report_model.models import Action, Change, Column, Finding, Table


def build_findings_bundle(
    ctx: Any,
    *,
    reviewed_only: bool,
    previous_run: Optional[dict[str, Any]] = None,
    git_info: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Evaluate report findings, next actions, and run-to-run changes into typed models."""
    findings_res = evaluate_report_findings(
        ctx, reviewed_only=reviewed_only, git_info=git_info
    )
    raw_findings = findings_res.get("findings") or []
    snap_metrics = findings_res.get("metrics_snapshot") or {}
    raw_actions = findings_res.get("next_actions") or []
    delta = compare_report_runs(snap_metrics, raw_findings, previous_run)

    findings = [
        Finding(
            id=str(f.get("id") or ""),
            severity=str(f.get("severity") or "info"),
            title=str(f.get("id") or ""),
            statement=str(f.get("statement") or ""),
            does_not_show="",
            metric=str(f.get("metric") or "") or None,
            figure_ref=str(f.get("figure") or "") or None,
            value=f.get("value"),
            threshold=f.get("threshold"),
        )
        for f in raw_findings
    ]
    actions = [
        Action(
            priority=str(a.get("priority") or "medium"),
            area=str(a.get("area") or "general"),
            action=str(a.get("action") or ""),
            rationale=str(a.get("rationale") or ""),
            trade_off=str(a.get("trade_off") or ""),
            finding_ids=[str(a["finding_id"])] if a.get("finding_id") else [],
        )
        for a in raw_actions
    ]
    changes = [
        Change(
            metric=str(d.get("metric") or ""),
            previous=d.get("previous"),
            current=d.get("current"),
            delta=d.get("delta"),
        )
        for d in (delta.get("metric_deltas") or [])
    ]
    snapshot_table = Table(
        title="Observatory Key Metrics Snapshot",
        n=len(snap_metrics),
        population_stage="total",
        columns=[
            Column(key="metric", label="Metric", align="left"),
            Column(key="value", label="Value", align="right"),
        ],
        rows=[[k, v] for k, v in snap_metrics.items()],
        display_rows=[[str(k), str(v)] for k, v in snap_metrics.items()],
        max_rows=50,
    )
    return {
        "findings": findings,
        "actions": actions,
        "changes": changes,
        "snapshot_table": snapshot_table,
        "findings_res": findings_res,
        "delta": delta,
    }
