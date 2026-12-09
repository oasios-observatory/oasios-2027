"""Human Source Governance, Registry Audit & Collection Control view for OASIOS."""

from __future__ import annotations

import csv
import io
import json
import math
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Optional

from interface import ServiceContext
from interface.safeguards import (
    assert_writable_db,
    render_security_banner,
    require_acting_person,
    require_confirmation,
)
from analysis.chart_builders import (
    build_collection_coverage_heatmap,
    build_governance_readiness_chart,
)
from interface.chart_renderer import render_chart_result
from interface.docs_helper import render_term_help
from interface.ui_guides import render_page_guide
from signal_intelligence.connectors.source_registry import (
    VALID_ACCESS_CLASSES,
    SourceRegistry,
)

_DEFAULT_JSON_PATH = (
    Path(__file__).resolve().parents[1] / "config" / "source_registry.json"
)
_DEFAULT_YAML_PATH = Path(__file__).resolve().parents[1] / "config" / "sources.yaml"
_CONTRADICTORY_LICENSE_TERMS = ("conditional", "non-commercial", "terms-review")
_REVIEW_MAX_AGE_DAYS = 180  # 6 months (~180 days) before flagging for re-review.
_COLLECTION_STALE_DAYS = 8  # Banner shown after 8 days without a collection run.


def _dump_sources_yaml(data: dict[str, Any]) -> str:
    try:
        import yaml  # type: ignore

        return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
    except ImportError:
        lines = [f"version: '{data.get('version', '1.0')}'", "sources:"]
        for sid, entry in (data.get("sources") or {}).items():
            lines.append(f"  {sid}:")
            for k, v in entry.items():
                if v is None:
                    val = "null"
                elif isinstance(v, bool):
                    val = "true" if v else "false"
                elif isinstance(v, (int, float)):
                    val = str(v)
                else:
                    s = str(v).replace("'", "''")
                    val = f"'{s}'"
                lines.append(f"    {k}: {val}")
        return "\n".join(lines) + "\n"


def check_license_access_warning(access_class: str, license_text: str) -> Optional[str]:
    """Warn when access_class is OPEN but license text indicates conditional/non-commercial terms."""
    acc = str(access_class or "").strip().upper()
    lic = str(license_text or "").strip().lower()
    if acc == "OPEN" and any(term in lic for term in _CONTRADICTORY_LICENSE_TERMS):
        return (
            f"Warning: access_class is 'OPEN' but license ({license_text!r}) "
            "contains conditional, non-commercial, or terms-review wording."
        )
    return None


def is_review_stale(
    review_date: Optional[str],
    *,
    as_of: Optional[date] = None,
    max_age_days: int = _REVIEW_MAX_AGE_DAYS,
) -> bool:
    """Return True if review_date is older than max_age_days (default 6 months / 180 days)."""
    raw = str(review_date or "").strip()
    if not raw:
        return False
    try:
        rev_dt = date.fromisoformat(raw[:10])
    except ValueError:
        return False
    today = as_of or datetime.now(timezone.utc).date()
    return (today - rev_dt).days > max_age_days


def _is_valid_http_url(url: Optional[str]) -> bool:
    clean = str(url or "").strip().lower()
    return clean.startswith("http://") or clean.startswith("https://")


def _load_registry_rows(
    ctx: ServiceContext, *, json_path: Optional[Path] = None
) -> list[dict[str, Any]]:
    """Load source registry rows from json_path, or DB via CollectionRepository, or default JSON."""
    if json_path is None and getattr(ctx, "collection", None) is not None:
        db_rows = ctx.collection.list_source_registry()
        if db_rows:
            return db_rows

    reg = SourceRegistry(registry_path=json_path)
    return [
        {
            "source_id": e.source_id,
            "display_name": e.display_name,
            "access_class": e.access_class,
            "reviewed": e.reviewed,
            "review_date": e.review_date,
            "reviewer": e.reviewer,
            "license": e.license,
            "terms_url": e.terms_url,
            "metadata_allowed": e.metadata_allowed,
            "full_text_allowed": e.full_text_allowed,
            "rate_limit_seconds": e.rate_limit_seconds,
            "attribution": e.attribution,
            "notes": e.notes,
        }
        for e in sorted(reg.all_entries().values(), key=lambda x: x.source_id)
    ]


def load_governance_overview(
    ctx: ServiceContext,
    *,
    json_path: Optional[Path] = None,
    as_of: Optional[date] = None,
) -> dict[str, Any]:
    """Return all registered sources and summary governance counts."""
    reg = SourceRegistry(registry_path=json_path)
    entries = reg.all_entries()
    rows = [
        {
            "source_id": e.source_id,
            "display_name": e.display_name,
            "access_class": e.access_class,
            "reviewed": e.reviewed,
            "review_date": e.review_date,
            "review_stale": (
                is_review_stale(e.review_date, as_of=as_of) if e.reviewed else False
            ),
            "reviewer": e.reviewer,
            "license": e.license,
            "terms_url": e.terms_url,
            "metadata_allowed": e.metadata_allowed,
            "full_text_allowed": e.full_text_allowed,
            "rate_limit_seconds": e.rate_limit_seconds,
            "attribution": e.attribution,
            "notes": e.notes,
        }
        for e in sorted(entries.values(), key=lambda x: x.source_id)
    ]
    from analysis.canonical_counts import get_canonical_registry_counts

    canon = get_canonical_registry_counts(ctx, json_path=json_path)
    return {
        "total": canon["total"],
        "reviewed": canon["reviewed"],
        "unreviewed": canon["unreviewed"],
        "stale_reviews": sum(1 for r in rows if r["review_stale"]),
        "open_count": canon["open"],
        "conditional_count": canon["conditional"],
        "excluded_count": canon["excluded"],
        "missing_terms_url": canon["missing_terms_url"],
        "rows": rows,
    }


def build_registry_audit_rows(
    ctx: ServiceContext, *, json_path: Optional[Path] = None
) -> list[dict[str, Any]]:
    """Return read-only audit rows for reviewed sources missing evidence or with contradictory license/class."""
    rows = _load_registry_rows(ctx, json_path=json_path)
    audit_rows: list[dict[str, Any]] = []
    for r in rows:
        if not bool(r.get("reviewed")):
            continue
        issues: list[str] = []
        terms_url = str(r.get("terms_url") or "").strip()
        if not _is_valid_http_url(terms_url):
            issues.append("missing_terms_url")
        notes = str(r.get("notes") or "").strip()
        if not notes:
            issues.append("empty_notes")
        warn = check_license_access_warning(
            str(r.get("access_class") or ""), str(r.get("license") or "")
        )
        if warn is not None:
            issues.append("contradictory_license_access_class")
        if issues:
            audit_rows.append(
                {
                    "source_id": r.get("source_id"),
                    "display_name": r.get("display_name") or r.get("source_id"),
                    "access_class": r.get("access_class"),
                    "license": r.get("license"),
                    "terms_url": terms_url,
                    "notes": notes,
                    "reviewer": r.get("reviewer"),
                    "review_date": r.get("review_date"),
                    "issues": ", ".join(issues),
                    "issue_count": len(issues),
                }
            )
    return audit_rows


def audit_rows_to_csv(rows: list[dict[str, Any]]) -> str:
    """Serialize registry audit rows to CSV text."""
    fieldnames = [
        "source_id",
        "display_name",
        "access_class",
        "license",
        "terms_url",
        "notes",
        "reviewer",
        "review_date",
        "issues",
        "issue_count",
    ]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buf.getvalue()


def submit_human_source_review(
    ctx: ServiceContext,
    source_id: str,
    *,
    reviewer_name: str,
    access_class: str,
    tos_checked: bool,
    scope_checked: bool,
    rate_checked: bool,
    metadata_allowed: bool = True,
    full_text_allowed: bool = False,
    terms_url: Optional[str] = None,
    license: Optional[str] = None,
    rate_limit_seconds: Optional[float] = None,
    notes: Optional[str] = None,
    json_path: Optional[Path] = None,
    yaml_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Persist a human-signed governance review to JSON, YAML, and SQLite."""
    assert_writable_db(ctx.db_path)

    reviewer = require_acting_person(reviewer_name, "marking a source reviewed")
    if not (tos_checked and scope_checked and rate_checked):
        raise ValueError(
            "All three review checklist boxes must be checked before saving."
        )
    acc = str(access_class or "").strip().upper()
    if acc not in VALID_ACCESS_CLASSES:
        raise ValueError(f"Invalid access_class {access_class!r}.")

    j_path = Path(json_path) if json_path is not None else _DEFAULT_JSON_PATH
    y_path = Path(yaml_path) if yaml_path is not None else _DEFAULT_YAML_PATH
    data = json.loads(j_path.read_text(encoding="utf-8"))
    sources = data.get("sources") or {}
    if source_id not in sources:
        raise KeyError(f"Unknown source_id: {source_id!r}")

    entry = sources[source_id]

    eff_terms_url = (
        str(terms_url).strip()
        if terms_url is not None
        else str(entry.get("terms_url") or "").strip()
    )
    if not _is_valid_http_url(eff_terms_url):
        raise ValueError(
            "terms_url is required and must start with 'http://' or 'https://' to mark a source reviewed."
        )

    eff_license = (
        str(license).strip()
        if license is not None
        else str(entry.get("license") or "").strip()
    )
    if not eff_license or eff_license.lower() == "unknown":
        raise ValueError("license is required to mark a source reviewed.")

    raw_rate = (
        rate_limit_seconds
        if rate_limit_seconds is not None
        else entry.get("rate_limit_seconds")
    )
    if raw_rate is None or isinstance(raw_rate, bool):
        raise ValueError(
            "rate_limit_seconds is required and must be a positive number."
        )
    try:
        eff_rate = float(raw_rate)
    except (TypeError, ValueError) as exc:
        raise ValueError("rate_limit_seconds must be numeric.") from exc
    if not math.isfinite(eff_rate) or eff_rate <= 0:
        raise ValueError("rate_limit_seconds must be greater than 0.")

    eff_notes = (
        str(notes).strip()
        if notes is not None
        else str(entry.get("notes") or "").strip()
    )
    if not eff_notes:
        raise ValueError("notes (review note) is required to mark a source reviewed.")

    warn = check_license_access_warning(acc, eff_license)

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    entry["access_class"] = acc
    entry["reviewed"] = True
    entry["review_date"] = today
    entry["reviewer"] = reviewer
    entry["metadata_allowed"] = bool(metadata_allowed)
    entry["full_text_allowed"] = bool(full_text_allowed)
    entry["terms_url"] = eff_terms_url
    entry["license"] = eff_license
    entry["rate_limit_seconds"] = eff_rate
    entry["notes"] = eff_notes

    j_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    y_path.write_text(_dump_sources_yaml(data), encoding="utf-8")

    reg = SourceRegistry(registry_path=j_path)
    with ctx.database.transaction():
        reg.sync_to_database(ctx.database)

    result = dict(entry)
    result["warnings"] = [warn] if warn else []
    return result


def revoke_source_review(
    ctx: ServiceContext,
    source_id: str,
    *,
    acting_person: Optional[str] = None,
    json_path: Optional[Path] = None,
    yaml_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Reset a source back to unreviewed across JSON, YAML, and SQLite."""
    assert_writable_db(ctx.db_path)

    j_path = Path(json_path) if json_path is not None else _DEFAULT_JSON_PATH
    y_path = Path(yaml_path) if yaml_path is not None else _DEFAULT_YAML_PATH
    data = json.loads(j_path.read_text(encoding="utf-8"))
    sources = data.get("sources") or {}
    if source_id not in sources:
        raise KeyError(f"Unknown source_id: {source_id!r}")

    entry = sources[source_id]
    entry["reviewed"] = False
    entry["review_date"] = None
    entry["reviewer"] = None
    if acting_person and str(acting_person).strip():
        actor = str(acting_person).strip()
        existing_notes = str(entry.get("notes") or "").strip()
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        entry["notes"] = (
            f"{existing_notes} [Review reset by {actor} on {stamp}]".strip()
        )

    j_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    y_path.write_text(_dump_sources_yaml(data), encoding="utf-8")

    reg = SourceRegistry(registry_path=j_path)
    with ctx.database.transaction():
        reg.sync_to_database(ctx.database)
    return dict(entry)


def _parse_iso_datetime(ts: Optional[str]) -> Optional[datetime]:
    raw = str(ts or "").strip()
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def load_collection_control_status(
    ctx: ServiceContext,
    *,
    as_of: Optional[datetime] = None,
    json_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Load per-source last collection run timestamps and staleness status."""
    now = as_of or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    reg_rows = _load_registry_rows(ctx, json_path=json_path)
    runs = (
        ctx.collection.get_collection_runs(limit=500)
        if getattr(ctx, "collection", None) is not None
        else []
    )

    latest_by_source: dict[str, dict[str, Any]] = {}
    overall_latest_dt: Optional[datetime] = None
    overall_latest_ts: Optional[str] = None

    for run in runs:
        sid = str(run.get("source_id") or "").strip().lower()
        ts = str(run.get("started_at") or run.get("ended_at") or "").strip()
        dt = _parse_iso_datetime(ts)
        if dt is not None and (overall_latest_dt is None or dt > overall_latest_dt):
            overall_latest_dt = dt
            overall_latest_ts = ts
        if sid not in latest_by_source:
            latest_by_source[sid] = run

    source_rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for reg in reg_rows:
        sid = str(reg.get("source_id") or "").strip().lower()
        seen_ids.add(sid)
        last_run = latest_by_source.get(sid)
        last_ts = (
            str(last_run.get("started_at") or last_run.get("ended_at") or "")
            if last_run
            else None
        )
        last_dt = _parse_iso_datetime(last_ts)
        days_since = (now - last_dt).days if last_dt is not None else None
        source_rows.append(
            {
                "source_id": sid,
                "access_class": reg.get("access_class"),
                "reviewed": bool(reg.get("reviewed")),
                "last_run_at": last_ts or "never",
                "days_since_last_run": days_since,
                "last_items_kept": last_run.get("items_kept") if last_run else 0,
                "last_error": last_run.get("error_text") if last_run else None,
            }
        )

    for sid, last_run in sorted(latest_by_source.items()):
        if sid in seen_ids:
            continue
        last_ts = str(last_run.get("started_at") or last_run.get("ended_at") or "")
        last_dt = _parse_iso_datetime(last_ts)
        days_since = (now - last_dt).days if last_dt is not None else None
        source_rows.append(
            {
                "source_id": sid,
                "access_class": last_run.get("access_class_at_run"),
                "reviewed": last_run.get("review_status_at_run") == "reviewed",
                "last_run_at": last_ts or "never",
                "days_since_last_run": days_since,
                "last_items_kept": last_run.get("items_kept"),
                "last_error": last_run.get("error_text"),
            }
        )

    overall_days = (
        (now - overall_latest_dt).days if overall_latest_dt is not None else None
    )
    stale_banner = overall_days is None or overall_days > _COLLECTION_STALE_DAYS
    return {
        "total_runs": len(runs),
        "overall_last_run_at": overall_latest_ts,
        "overall_days_since_last_run": overall_days,
        "stale_banner": stale_banner,
        "stale_threshold_days": _COLLECTION_STALE_DAYS,
        "rows": source_rows,
    }


def run_all_reviewed_collection(
    ctx: ServiceContext,
    *,
    acting_person: str,
    confirmed: bool,
    query: str = "artificial intelligence",
    max_items: int = 10,
    sources: Optional[list[str]] = None,
    registry: Optional[SourceRegistry] = None,
) -> dict[str, Any]:
    """Run scheduled collection strictly on reviewed OPEN sources (strictly reviewed OPEN sources only)."""
    from signal_intelligence.scheduled_collector import collect_reviewed_sources

    assert_writable_db(ctx.db_path)
    actor = require_acting_person(acting_person, "running reviewed collection")
    require_confirmation(confirmed, "running reviewed collection")

    res = collect_reviewed_sources(
        signal_repository=ctx.signals,
        collection_repository=ctx.collection,
        config=ctx.config,
        logger_manager=ctx.logger_manager,
        registry=registry,
        sources=sources,
        query=query,
        max_items=max_items,
    )
    res["triggered_by"] = actor
    return res


def build_scheduler_commands(project_root: Optional[Path] = None) -> dict[str, str]:
    """Generate copyable Linux cron and Windows Task Scheduler commands from project_root."""
    root = Path(project_root or Path(__file__).resolve().parents[1]).resolve()
    cron_log = root / "logs" / "scheduled_collect.log"
    cron_line = (
        f"0 3 * * 0 cd {root} && python main.py collect --all-reviewed "
        f">> {cron_log} 2>&1"
    )
    win_log = f"{root}\\logs\\scheduled_collect.log"
    win_cmd = (
        f'schtasks /Create /SC WEEKLY /D SUN /ST 03:00 /TN "OASIOS_Collect_Reviewed" '
        f'/TR "cmd /c cd /d \\"{root}\\" && python main.py collect --all-reviewed '
        f'>> \\"{win_log}\\" 2>&1" /F'
    )
    return {
        "project_path": str(root),
        "cron": cron_line,
        "windows_task_scheduler": win_cmd,
    }


def render(ctx: ServiceContext) -> None:
    """Render the Source Governance, Audit, and Collection Control page in Streamlit."""
    import streamlit as st

    st.header("Source Governance & Human Review")
    is_demo = render_security_banner(ctx)
    render_page_guide("governance")
    render_term_help("Reviewed source")
    st.caption(
        "Only a human reviewer may mark a source reviewed after checking its Terms of Service, "
        "license, rate limits, and review notes. Changes sync to config/source_registry.json, "
        "config/sources.yaml, and SQLite."
    )

    overview = load_governance_overview(ctx)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Sources", overview["total"])
    c2.metric("Reviewed", overview["reviewed"])
    c3.metric("OPEN", overview["open_count"])
    c4.metric("Stale Reviews (>6m)", overview["stale_reviews"])

    rows = overview["rows"]
    audit_rows = build_registry_audit_rows(ctx)
    gov_chart = build_governance_readiness_chart(
        {"rows": rows, "audit_rows": audit_rows},
        {"scope": "all registered sources"},
    )
    render_chart_result(st, gov_chart, key="gov_readiness_chart")
    if rows:
        st.dataframe(rows, width="stretch")

    st.subheader("Human Source Review")
    st.caption(
        "Required: Reviewer name, Terms URL (http/https), License, Rate limit (s), Notes, "
        "all three checklist boxes, and confirmation."
    )
    source_ids = [r["source_id"] for r in rows]
    if not source_ids:
        st.info("No sources registered.")
        return

    selected_id = st.selectbox(
        "Select source to review", source_ids, key="gov_source_select"
    )
    cur = next((r for r in rows if r["source_id"] == selected_id), rows[0])

    st.markdown(
        f"**Display Name:** {cur['display_name']} | **Access Class:** `{cur['access_class']}` | "
        f"**Reviewed:** `{cur['reviewed']}` | **Reviewer:** `{cur.get('reviewer') or 'none'}` | "
        f"**Review Date:** `{cur.get('review_date') or 'none'}`"
    )
    if cur.get("review_stale"):
        st.warning(
            f"Review for '{selected_id}' is older than 6 months ({cur.get('review_date')}); please re-verify."
        )
    st.caption(f"Attribution: {cur['attribution']}")

    reviewer_name = st.text_input(
        "Acting Reviewer Name (required)", value="", key="gov_reviewer_name"
    )
    access_options = ["OPEN", "CONDITIONAL", "EXCLUDED"]
    default_acc_idx = (
        access_options.index(cur["access_class"])
        if cur["access_class"] in access_options
        else 1
    )
    new_access = st.selectbox(
        "Access Class", access_options, index=default_acc_idx, key="gov_access_class"
    )
    new_terms_url = st.text_input(
        "Terms URL (required, must start with http/https)",
        value=str(cur.get("terms_url") or ""),
        key="gov_terms_url",
    )
    new_license = st.text_input(
        "License (required)",
        value=str(cur.get("license") or ""),
        key="gov_license",
    )
    new_rate_limit = st.number_input(
        "Rate limit seconds (required, > 0)",
        min_value=0.1,
        value=float(cur.get("rate_limit_seconds") or 1.0),
        step=0.5,
        key="gov_rate_limit",
    )
    new_notes = st.text_area(
        "Review Notes (required)",
        value=str(cur.get("notes") or ""),
        key="gov_notes",
    )

    live_warn = check_license_access_warning(new_access, new_license)
    if live_warn:
        st.warning(live_warn)

    b1, b2 = st.columns(2)
    with b1:
        meta_allowed = st.checkbox(
            "Metadata collection allowed",
            value=bool(cur["metadata_allowed"]),
            key="gov_meta_ok",
        )
    with b2:
        full_allowed = st.checkbox(
            "Full-text collection allowed",
            value=bool(cur["full_text_allowed"]),
            key="gov_full_ok",
        )

    tos_checked = st.checkbox(
        "I have read the Terms of Service / API license for this source",
        key="gov_chk_tos",
    )
    scope_checked = st.checkbox(
        "Metadata-only vs. full-text scope and ML-use clauses verified",
        key="gov_chk_scope",
    )
    rate_checked = st.checkbox(
        "Rate limit and attribution requirements verified", key="gov_chk_rate"
    )
    gov_confirmed = st.checkbox(
        "Confirm: I want to write this governance change to JSON, YAML, and SQLite",
        key="gov_confirm_write",
    )

    col_save, col_reset = st.columns(2)
    with col_save:
        if st.button("Save Human Review", key="gov_save_btn", disabled=is_demo):
            try:
                require_confirmation(gov_confirmed, "saving a human source review")
                updated = submit_human_source_review(
                    ctx,
                    selected_id,
                    reviewer_name=reviewer_name,
                    access_class=new_access,
                    tos_checked=tos_checked,
                    scope_checked=scope_checked,
                    rate_checked=rate_checked,
                    metadata_allowed=meta_allowed,
                    full_text_allowed=full_allowed,
                    terms_url=new_terms_url,
                    license=new_license,
                    rate_limit_seconds=float(new_rate_limit),
                    notes=new_notes,
                )
                for w in updated.get("warnings") or []:
                    st.warning(w)
                st.success(
                    f"Marked '{selected_id}' reviewed by {updated['reviewer']} "
                    f"({updated['access_class']}, {updated['review_date']})."
                )
            except Exception as exc:
                st.error(f"Could not save review: {exc}")
    with col_reset:
        if st.button("Reset to Unreviewed", key="gov_reset_btn", disabled=is_demo):
            try:
                actor = require_acting_person(
                    reviewer_name, "resetting a source review"
                )
                require_confirmation(gov_confirmed, "resetting a source review")
                revoke_source_review(ctx, selected_id, acting_person=actor)
                st.warning(f"Reset '{selected_id}' to unreviewed (by {actor}).")
            except Exception as exc:
                st.error(f"Could not reset source: {exc}")

    st.subheader("Registry Audit Panel (Read-Only)")
    st.caption(
        "Reviewed sources missing a valid Terms URL, with empty notes, or with a "
        "contradictory OPEN / conditional-or-non-commercial license."
    )
    if audit_rows:
        st.warning(
            f"{len(audit_rows)} reviewed source(s) have incomplete or conflicting evidence."
        )
        st.dataframe(audit_rows, width="stretch")
        st.download_button(
            "Export Audit CSV",
            data=audit_rows_to_csv(audit_rows),
            file_name="oasios_registry_audit.csv",
            mime="text/csv",
            key="gov_audit_csv_btn",
        )
    else:
        st.success("All reviewed sources have complete governance evidence.")

    st.subheader("Collection Control Panel")
    ctrl = load_collection_control_status(ctx)
    if ctrl["stale_banner"]:
        days_msg = (
            "no collection runs recorded yet"
            if ctrl["overall_days_since_last_run"] is None
            else f"{ctrl['overall_days_since_last_run']} days since last collection run"
        )
        st.warning(
            f"Collection stale banner (>{ctrl['stale_threshold_days']} days): {days_msg}."
        )
    weekly_cov = (
        ctx.collection.get_weekly_coverage(weeks=8)
        if hasattr(ctx, "collection") and ctx.collection is not None
        else []
    )
    gov_cov = build_collection_coverage_heatmap(
        {"weekly_coverage": weekly_cov, "collection_controls": ctrl["rows"]},
        {"scope": "reviewed-only"},
    )
    render_chart_result(st, gov_cov, key="gov_cov_heatmap")
    if ctrl["rows"]:
        st.dataframe(ctrl["rows"], width="stretch")

    col_q, col_m = st.columns(2)
    with col_q:
        col_query = st.text_input(
            "Collection query", value="artificial intelligence", key="gov_col_query"
        )
    with col_m:
        col_max = st.number_input(
            "Max items per source",
            min_value=1,
            max_value=50,
            value=10,
            key="gov_col_max",
        )
    col_actor = st.text_input(
        "Acting person's name (required to run collection)",
        value="",
        key="gov_col_actor",
    )
    col_confirm = st.checkbox(
        "Confirm: run collection on reviewed OPEN sources only",
        key="gov_col_confirm",
    )
    if st.button("Run all reviewed now", key="gov_run_reviewed_btn", disabled=is_demo):
        try:
            res = run_all_reviewed_collection(
                ctx,
                acting_person=col_actor,
                confirmed=col_confirm,
                query=col_query.strip() or "artificial intelligence",
                max_items=int(col_max),
            )
            st.success(
                f"Collected {len(res.get('runs') or [])} reviewed source(s) (triggered by {res.get('triggered_by')})."
            )
            st.json(res)
        except Exception as exc:
            st.error(f"Collection failed: {exc}")

    st.markdown("**External Scheduler Commands (copy & run outside the app)**")
    cmds = build_scheduler_commands()
    st.caption(f"Project path: `{cmds['project_path']}`")
    st.code(cmds["cron"], language="bash")
    st.code(cmds["windows_task_scheduler"], language="powershell")
