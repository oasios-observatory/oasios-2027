"""Streamlit view for OASIOS Review Triggers and Scheduled Scenario Releases."""

from __future__ import annotations

from typing import Any

from analysis.release_refresh import compare_releases
from interface import ServiceContext
from interface.docs_helper import render_term_help
from interface.safeguards import (
    assert_writable_db,
    render_security_banner,
    require_acting_person,
    require_confirmation,
)
from interface.ui_guides import render_page_guide


def load_triggers_and_releases_overview(ctx: ServiceContext) -> dict[str, Any]:
    """Load open/decided review triggers and scenario releases."""
    if not hasattr(ctx, "triggers") or ctx.triggers is None:
        return {
            "open_triggers": [],
            "all_triggers": [],
            "releases": [],
            "latest_comparison": None,
        }
    open_t = ctx.triggers.list_triggers(status="open")
    all_t = ctx.triggers.list_triggers(status="all")
    releases = ctx.triggers.list_releases()
    comp = None
    if len(releases) >= 2:
        try:
            comp = compare_releases(
                ctx, releases[1]["release_id"], releases[0]["release_id"]
            )
        except Exception:
            comp = None
    return {
        "open_triggers": open_t,
        "all_triggers": all_t,
        "releases": releases,
        "latest_comparison": comp,
    }


def load_review_and_export_overview(
    ctx: ServiceContext, *, include_rejected: bool = False
) -> dict[str, Any]:
    """Load unified review queue, corpus snapshots, and scenario releases."""
    from database.repositories.review_repository import ReviewRepository

    rev_repo = ReviewRepository(ctx.database)
    queue = rev_repo.list_review_queue(include_rejected=include_rejected)
    snaps = (
        ctx.snapshots.list_snapshots()
        if hasattr(ctx, "snapshots") and ctx.snapshots is not None
        else []
    )
    return {
        "review_queue": queue,
        "snapshots": snaps,
    }


def render(ctx: ServiceContext) -> None:
    """Render the Review & Releases page."""
    import streamlit as st

    st.header("Review Triggers & Scenario Releases")
    is_demo = render_security_banner(ctx)
    render_page_guide("triggers")
    render_term_help("Snapshot")
    st.caption(
        "Review triggers are proposals for human review—they never start generation automatically. "
        "Scheduled refreshes require a pinned model digest and a frozen corpus snapshot."
    )

    with st.expander("Trigger, Snapshot & Export Actions", expanded=False):
        st.caption(
            "Guideline: Triggers flag changes for human review; snapshots freeze the reviewed corpus; provenance exports exclude restricted full text."
        )
        trg_actor = st.text_input(
            "Acting person's name (required for write actions)",
            value="",
            key="trg_actor_name",
        )
        trg_confirm = st.checkbox(
            "Confirm: execute trigger evaluation, snapshot creation, or bundle export",
            key="trg_confirm_write",
        )
        ca, cb, cc = st.columns(3)
        with ca:
            if st.button(
                "Evaluate Review Triggers", key="trg_eval_btn", disabled=is_demo
            ):
                try:
                    assert_writable_db(ctx.db_path)
                    require_acting_person(trg_actor, "evaluating review triggers")
                    require_confirmation(trg_confirm, "evaluating review triggers")
                    from analysis.review_triggers import evaluate_review_triggers

                    res = evaluate_review_triggers(ctx)
                    st.success(
                        f"Checked triggers ({len(res.get('triggered', []))} fired)."
                    )
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
        with cb:
            snap_lbl = st.text_input("Snapshot label (optional)", key="trg_snap_lbl")
            if st.button(
                "Create Corpus Snapshot", key="trg_snap_btn", disabled=is_demo
            ):
                try:
                    assert_writable_db(ctx.db_path)
                    actor = require_acting_person(
                        trg_actor, "creating a corpus snapshot"
                    )
                    require_confirmation(trg_confirm, "creating a corpus snapshot")
                    snap = ctx.snapshots.create_snapshot(
                        label=snap_lbl.strip() or f"ui:{actor}"
                    )
                    st.success(f"Created snapshot {str(snap['id'])[:8]}")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
        with cc:
            if st.button(
                "Export Latest Release (PROV)", key="trg_exp_btn", disabled=is_demo
            ):
                try:
                    assert_writable_db(ctx.db_path)
                    require_acting_person(trg_actor, "exporting release bundle")
                    require_confirmation(trg_confirm, "exporting release bundle")
                    rels = ctx.triggers.list_releases()
                    if not rels:
                        st.warning("No scenario releases found to export.")
                    else:
                        from analysis.provenance_export import export_release_bundle

                        out = export_release_bundle(
                            ctx.database,
                            release_id=str(rels[0]["release_id"]),
                            fmt="prov",
                        )
                        st.success(f"Exported bundle to {out['bundle_dir']}")
                except Exception as exc:
                    st.error(str(exc))

    ov = load_triggers_and_releases_overview(ctx)
    c1, c2, c3 = st.columns(3)
    c1.metric("Open Triggers", len(ov["open_triggers"]))
    c2.metric("Total Triggers", len(ov["all_triggers"]))
    c3.metric("Releases", len(ov["releases"]))

    st.subheader("Open Review Triggers")
    if ov["open_triggers"]:
        st.dataframe(ov["open_triggers"], width="stretch")
    else:
        st.info("No open review triggers.")

    st.subheader("Release Comparison")
    comp = ov.get("latest_comparison")
    if comp:
        if comp["settings_changed"]:
            st.warning(comp["attribution_warning"])
        else:
            st.info(comp["attribution_warning"])
        st.json(comp)
    else:
        st.info("At least two completed releases are required for comparison.")

    st.subheader("Unified Review Queue")
    st.caption(
        "Approve, annotate, or reject scenarios, entity mentions, hypotheses, and triggers. "
        "Rejected items are hidden by default and never deleted."
    )
    show_rej = st.checkbox("Include rejected items", value=False, key="rev_show_rej")
    rev_ov = load_review_and_export_overview(ctx, include_rejected=show_rej)
    if rev_ov["review_queue"]:
        st.dataframe(rev_ov["review_queue"][:50], width="stretch")
    else:
        st.info("Review queue is empty.")

    st.subheader("Corpus Snapshots & Open Provenance Export")
    st.caption(
        "Lists frozen corpus snapshots and exports verifiable PROV-JSON or RO-Crate release bundles "
        "(refusing excluded sources and redacting disallowed full text)."
    )
    if rev_ov["snapshots"]:
        st.dataframe(rev_ov["snapshots"], width="stretch")
    else:
        st.info("No corpus snapshots recorded yet.")

    with st.expander(
        "Snapshot Verify/Export, Bundle Verify & Release Refresh", expanded=False
    ):
        from pathlib import Path as _Path

        snaps = rev_ov["snapshots"]
        t_sv, t_bv, t_rr = st.tabs(
            [
                "Verify / Export Snapshot",
                "Verify / RO-Crate Bundle",
                "Scheduled Release Refresh",
            ]
        )
        with t_sv:
            if snaps:
                s_map = {
                    f"{str(s['id'])[:8]} | {s.get('label') or ''}": str(s["id"])
                    for s in snaps
                }
                sel_s = st.selectbox("Snapshot", list(s_map.keys()), key="trg_sv_sel")
                if st.button("Verify Snapshot Integrity", key="trg_sv_btn"):
                    st.json(ctx.snapshots.verify_snapshot(s_map[sel_s]))
                exp_dir = st.text_input(
                    "Export destination path",
                    value="data/snapshots/ui_export.json",
                    key="trg_sv_dest",
                )
                if st.button("Export Snapshot JSON", key="trg_sv_exp_btn"):
                    out_p = ctx.snapshots.export_snapshot(
                        s_map[sel_s], _Path(exp_dir.strip())
                    )
                    st.success(f"Exported snapshot to {out_p}")
            else:
                st.info("No corpus snapshots available.")

        with t_bv:
            exp_fmt = st.selectbox(
                "Bundle format", ["prov", "rocrate"], key="trg_bv_fmt"
            )
            if st.button(
                "Export Latest Release Bundle", key="trg_bv_exp_btn", disabled=is_demo
            ):
                try:
                    assert_writable_db(ctx.db_path)
                    require_acting_person(trg_actor, "exporting release bundle")
                    require_confirmation(trg_confirm, "exporting release bundle")
                    rels = ov["releases"]
                    if not rels:
                        st.warning("No scenario releases found.")
                    else:
                        from analysis.provenance_export import export_release_bundle

                        out = export_release_bundle(
                            ctx.database,
                            release_id=str(rels[0]["release_id"]),
                            fmt=exp_fmt,
                        )
                        st.success(f"Exported {exp_fmt} bundle to {out['bundle_dir']}")
                except Exception as exc:
                    st.error(str(exc))

            b_dir = st.text_input(
                "Bundle directory to verify", value="", key="trg_bv_dir"
            )
            if st.button("Verify Bundle Checksums", key="trg_bv_btn"):
                try:
                    from analysis.provenance_export import verify_bundle

                    st.json(verify_bundle(b_dir.strip()))
                except Exception as exc:
                    st.error(str(exc))

        with t_rr:
            if snaps:
                s_map2 = {
                    f"{str(s['id'])[:8]} | {s.get('label') or ''}": str(s["id"])
                    for s in snaps
                }
                sel_rs = st.selectbox(
                    "Frozen snapshot for refresh",
                    list(s_map2.keys()),
                    key="trg_rr_snap",
                )
                rr_dry = st.checkbox("Dry-run only", value=True, key="trg_rr_dry")
                if st.button(
                    "Run Release Refresh",
                    key="trg_rr_btn",
                    disabled=(not rr_dry and is_demo),
                ):
                    try:
                        from analysis.release_refresh import run_scheduled_refresh

                        if not rr_dry:
                            assert_writable_db(ctx.db_path)
                            require_acting_person(trg_actor, "running release refresh")
                            require_confirmation(trg_confirm, "running release refresh")
                        st.json(
                            run_scheduled_refresh(
                                ctx,
                                snapshot_id=s_map2[sel_rs],
                                dry_run=bool(rr_dry),
                            )
                        )
                    except Exception as exc:
                        st.error(str(exc))
            else:
                st.info(
                    "Create a corpus snapshot first before running a release refresh."
                )
