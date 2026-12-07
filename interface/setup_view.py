"""Setup & Readiness Checklist page for OASIOS."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from interface import ServiceContext
from interface.governance_view import (
    _load_registry_rows,
    build_registry_audit_rows,
    load_collection_control_status,
)
from interface.safeguards import render_security_banner
from interface.ui_guides import render_page_guide

VALID_CHECKLIST_STATUSES = frozenset({"not started", "in progress", "done"})


def load_setup_checklist(
    ctx: ServiceContext,
    *,
    as_of: Optional[datetime] = None,
    json_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Compute setup checklist counts and statuses using explicit, documented rules."""
    now = as_of or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    # 1. Reviewed sources with complete governance evidence
    # Rule:
    # - "not started": 0 reviewed sources
    # - "in progress": >= 1 reviewed source, but >= 1 reviewed source lacks valid terms_url, notes, or has license/class conflict
    # - "done": >= 1 reviewed source AND 0 reviewed sources with missing/conflicting evidence
    reg_rows = _load_registry_rows(ctx, json_path=json_path)
    total_sources = len(reg_rows)
    reviewed_sources = sum(1 for r in reg_rows if bool(r.get("reviewed")))
    audit_issues = build_registry_audit_rows(ctx, json_path=json_path)
    reviewed_with_evidence = max(0, reviewed_sources - len(audit_issues))
    if reviewed_sources == 0:
        src_status = "not started"
    elif len(audit_issues) > 0:
        src_status = "in progress"
    else:
        src_status = "done"

    # 2. Last collection run
    # Rule:
    # - "not started": 0 collection_runs recorded
    # - "in progress": >= 1 collection_runs recorded, but latest run is > 8 days old
    # - "done": >= 1 collection_runs recorded AND latest run is <= 8 days old
    ctrl = load_collection_control_status(ctx, as_of=now, json_path=json_path)
    total_runs = int(ctrl["total_runs"])
    days_since = ctrl["overall_days_since_last_run"]
    if total_runs == 0:
        col_status = "not started"
    elif days_since is None or days_since > ctrl["stale_threshold_days"]:
        col_status = "in progress"
    else:
        col_status = "done"

    # 3. Corpus snapshots
    # Rule:
    # - "not started": 0 corpus snapshots recorded
    # - "done": >= 1 corpus snapshot recorded
    snapshots = (
        ctx.snapshots.list_snapshots()
        if getattr(ctx, "snapshots", None) is not None
        else []
    )
    snap_count = len(snapshots)
    snap_status = "done" if snap_count >= 1 else "not started"

    # 4. Indicator observations and adequacy status
    # Rule:
    # - "not started": 0 indicators configured OR 0 total observations recorded
    # - "in progress": >= 1 observation recorded, but some observed indicators lack adequacy evaluation OR 0 are "adequate"
    # - "done": >= 1 observation recorded, all observed indicators evaluated for adequacy, AND >= 1 indicator is "adequate"
    ind_summary = (
        ctx.indicators.get_indicator_summary()
        if getattr(ctx, "indicators", None) is not None
        else []
    )
    ind_total = len(ind_summary)
    ind_with_obs = sum(
        1 for i in ind_summary if int(i.get("observation_count") or 0) > 0
    )
    total_obs = sum(int(i.get("observation_count") or 0) for i in ind_summary)
    adeq_evaluated = sum(1 for i in ind_summary if i.get("adequacy") is not None)
    adeq_adequate = sum(
        1
        for i in ind_summary
        if (i.get("adequacy") or {}).get("adequacy_status") == "adequate"
    )
    adeq_marginal = sum(
        1
        for i in ind_summary
        if (i.get("adequacy") or {}).get("adequacy_status") == "marginal"
    )
    adeq_insufficient = sum(
        1
        for i in ind_summary
        if (i.get("adequacy") or {}).get("adequacy_status") == "insufficient"
    )
    if ind_total == 0 or total_obs == 0:
        ind_status = "not started"
    elif adeq_evaluated < ind_with_obs or adeq_adequate == 0:
        ind_status = "in progress"
    else:
        ind_status = "done"

    # 5. Claims registered, due and resolved
    # Rule:
    # - "not started": 0 claims registered
    # - "in progress": >= 1 claim registered, but 0 resolved OR >= 1 due claim awaiting resolution
    # - "done": >= 1 claim registered, >= 1 resolved, AND 0 due claims awaiting resolution
    claim_counts = (
        ctx.claims.get_claim_counts(as_of_date=now.date())
        if getattr(ctx, "claims", None) is not None
        else {"total": 0, "open": 0, "due": 0, "resolved": 0}
    )
    if claim_counts["total"] == 0:
        claim_status = "not started"
    elif claim_counts["resolved"] == 0 or claim_counts["due"] > 0:
        claim_status = "in progress"
    else:
        claim_status = "done"

    # 6. Active hypotheses
    # Rule:
    # - "not started": 0 hypotheses registered
    # - "in progress": >= 1 hypothesis registered, but 0 active
    # - "done": >= 1 active hypothesis
    hyps = (
        ctx.hypotheses.list_hypotheses()
        if getattr(ctx, "hypotheses", None) is not None
        else []
    )
    hyp_total = len(hyps)
    hyp_active = sum(1 for h in hyps if h.get("status") == "active")
    if hyp_total == 0:
        hyp_status = "not started"
    elif hyp_active == 0:
        hyp_status = "in progress"
    else:
        hyp_status = "done"

    # 7. Signposts
    # Rule:
    # - "not started": 0 signposts registered
    # - "in progress": >= 1 signpost registered, but 0 have an evaluated status
    # - "done": >= 1 signpost registered AND >= 1 has an evaluated status
    signposts = (
        ctx.signposts.list_signposts()
        if getattr(ctx, "signposts", None) is not None
        else []
    )
    sp_total = len(signposts)
    sp_with_status = sum(
        1
        for s in signposts
        if ctx.signposts.get_latest_status(str(s["id"])) is not None
    )
    if sp_total == 0:
        sp_status = "not started"
    elif sp_with_status == 0:
        sp_status = "in progress"
    else:
        sp_status = "done"

    # 8. Open collection alerts
    # Rule:
    # - "not started": 0 collection runs AND 0 alerts recorded
    # - "in progress": >= 1 open alert requiring attention
    # - "done": collection has run (or alerts exist) AND 0 open alerts
    open_alerts = (
        ctx.collection.get_alerts(status="open")
        if getattr(ctx, "collection", None) is not None
        else []
    )
    all_alerts = (
        ctx.collection.get_alerts(status="all")
        if getattr(ctx, "collection", None) is not None
        else []
    )
    open_alert_count = len(open_alerts)
    total_alert_count = len(all_alerts)
    if total_runs == 0 and total_alert_count == 0:
        alert_status = "not started"
    elif open_alert_count > 0:
        alert_status = "in progress"
    else:
        alert_status = "done"

    items = [
        {
            "key": "reviewed_sources",
            "step": "Reviewed sources with evidence",
            "status": src_status,
            "counts": {
                "total": total_sources,
                "reviewed": reviewed_sources,
                "with_complete_evidence": reviewed_with_evidence,
                "audit_issues": len(audit_issues),
            },
            "summary": (
                f"{reviewed_with_evidence}/{reviewed_sources} reviewed with full evidence "
                f"({total_sources} total, {len(audit_issues)} audit issue(s))"
            ),
            "target_page": "Source Governance",
        },
        {
            "key": "collection_runs",
            "step": "Last collection run",
            "status": col_status,
            "counts": {
                "total_runs": total_runs,
                "last_run_at": ctrl["overall_last_run_at"],
                "days_since_last_run": days_since,
            },
            "summary": (
                f"{total_runs} run(s); last: {ctrl['overall_last_run_at'] or 'never'}"
                + (f" ({days_since}d ago)" if days_since is not None else "")
            ),
            "target_page": "Source Governance",
        },
        {
            "key": "snapshots",
            "step": "Corpus snapshots",
            "status": snap_status,
            "counts": {"snapshots": snap_count},
            "summary": f"{snap_count} snapshot(s) frozen",
            "target_page": "Review & Releases",
        },
        {
            "key": "indicators",
            "step": "Indicator observations & adequacy",
            "status": ind_status,
            "counts": {
                "indicators_total": ind_total,
                "indicators_with_observations": ind_with_obs,
                "total_observations": total_obs,
                "adequacy_evaluated": adeq_evaluated,
                "adequate": adeq_adequate,
                "marginal": adeq_marginal,
                "insufficient": adeq_insufficient,
            },
            "summary": (
                f"{total_obs} obs across {ind_with_obs}/{ind_total} indicators; "
                f"adequacy: {adeq_adequate} adequate, {adeq_marginal} marginal, {adeq_insufficient} insufficient"
            ),
            "target_page": "World Indicators",
        },
        {
            "key": "claims",
            "step": "Claims registered, due & resolved",
            "status": claim_status,
            "counts": claim_counts,
            "summary": (
                f"{claim_counts['total']} total ({claim_counts['open']} open, "
                f"{claim_counts['due']} due, {claim_counts['resolved']} resolved)"
            ),
            "target_page": "Claims",
        },
        {
            "key": "hypotheses",
            "step": "Active hypotheses",
            "status": hyp_status,
            "counts": {"total": hyp_total, "active": hyp_active},
            "summary": f"{hyp_active} active / {hyp_total} total",
            "target_page": "Hypotheses",
        },
        {
            "key": "signposts",
            "step": "Signposts",
            "status": sp_status,
            "counts": {"total": sp_total, "with_status": sp_with_status},
            "summary": f"{sp_with_status} evaluated / {sp_total} total",
            "target_page": "Signposts",
        },
        {
            "key": "open_alerts",
            "step": "Open collection alerts",
            "status": alert_status,
            "counts": {"open": open_alert_count, "total": total_alert_count},
            "summary": f"{open_alert_count} open ({total_alert_count} total)",
            "target_page": "Dashboard",
        },
    ]

    return {
        "total_steps": len(items),
        "done_count": sum(1 for i in items if i["status"] == "done"),
        "in_progress_count": sum(1 for i in items if i["status"] == "in progress"),
        "not_started_count": sum(1 for i in items if i["status"] == "not started"),
        "items": items,
    }


def render(ctx: ServiceContext) -> None:
    """Render the Setup Checklist page in Streamlit."""
    import streamlit as st

    st.header("Setup & Operational Checklist")
    render_security_banner(ctx)
    render_page_guide("setup")
    st.caption(
        "Read-only readiness checklist across governance, collection, snapshots, "
        "indicators, claims, hypotheses, signposts, and open alerts."
    )

    checklist = load_setup_checklist(ctx)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Steps", checklist["total_steps"])
    c2.metric("Done", checklist["done_count"])
    c3.metric("In Progress", checklist["in_progress_count"])
    c4.metric("Not Started", checklist["not_started_count"])

    for item in checklist["items"]:
        col_step, col_status, col_summary, col_link = st.columns(4)
        with col_step:
            st.markdown(f"**{item['step']}**")
        with col_status:
            status = item["status"]
            if status == "done":
                st.success("done")
            elif status == "in progress":
                st.warning("in progress")
            else:
                st.info("not started")
        with col_summary:
            st.write(item["summary"])
        with col_link:
            target = item["target_page"]

            def _navigate_to(page_name: str = target) -> None:
                st.session_state["oasios_nav"] = page_name

            st.button(
                f"Open {target}",
                key=f"setup_nav_{item['key']}",
                on_click=_navigate_to,
            )
