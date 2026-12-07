"""Human Source Governance & Terms-of-Service Review view for OASIOS."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from interface import ServiceContext
from interface.ui_guides import render_page_guide
from signal_intelligence.connectors.source_registry import (
    VALID_ACCESS_CLASSES,
    SourceRegistry,
)

_DEFAULT_JSON_PATH = (
    Path(__file__).resolve().parents[1] / "config" / "source_registry.json"
)
_DEFAULT_YAML_PATH = Path(__file__).resolve().parents[1] / "config" / "sources.yaml"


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


def load_governance_overview(
    ctx: ServiceContext,
    *,
    json_path: Optional[Path] = None,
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
    return {
        "total": len(rows),
        "reviewed": sum(1 for r in rows if r["reviewed"]),
        "unreviewed": sum(1 for r in rows if not r["reviewed"]),
        "open_count": sum(1 for r in rows if r["access_class"] == "OPEN"),
        "conditional_count": sum(1 for r in rows if r["access_class"] == "CONDITIONAL"),
        "excluded_count": sum(1 for r in rows if r["access_class"] == "EXCLUDED"),
        "rows": rows,
    }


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
    json_path: Optional[Path] = None,
    yaml_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Persist a human-signed governance review to JSON, YAML, and SQLite."""
    reviewer = str(reviewer_name or "").strip()
    if not reviewer:
        raise ValueError("Reviewer name is required to mark a source reviewed.")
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

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    entry = sources[source_id]
    entry["access_class"] = acc
    entry["reviewed"] = True
    entry["review_date"] = today
    entry["reviewer"] = reviewer
    entry["metadata_allowed"] = bool(metadata_allowed)
    entry["full_text_allowed"] = bool(full_text_allowed)

    j_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    y_path.write_text(_dump_sources_yaml(data), encoding="utf-8")

    reg = SourceRegistry(registry_path=j_path)
    with ctx.database.transaction():
        reg.sync_to_database(ctx.database)
    return dict(entry)


def revoke_source_review(
    ctx: ServiceContext,
    source_id: str,
    *,
    json_path: Optional[Path] = None,
    yaml_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Reset a source back to unreviewed across JSON, YAML, and SQLite."""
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

    j_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    y_path.write_text(_dump_sources_yaml(data), encoding="utf-8")

    reg = SourceRegistry(registry_path=j_path)
    with ctx.database.transaction():
        reg.sync_to_database(ctx.database)
    return dict(entry)


def render(ctx: ServiceContext) -> None:
    """Render the Source Governance & Human Review page in Streamlit."""
    import streamlit as st

    st.header("Source Governance & Human Review")
    render_page_guide("governance")
    st.caption(
        "Only a human reviewer may mark a source reviewed after checking its Terms of Service, "
        "metadata/full-text scope, and rate limits. Changes sync to config/source_registry.json, "
        "config/sources.yaml, and SQLite."
    )

    overview = load_governance_overview(ctx)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Sources", overview["total"])
    c2.metric("Reviewed", overview["reviewed"])
    c3.metric("OPEN", overview["open_count"])
    c4.metric("CONDITIONAL", overview["conditional_count"])

    rows = overview["rows"]
    if rows:
        st.dataframe(rows, width="stretch")

    st.subheader("Human Source Review")
    st.caption(
        "Guideline: Verify ToS, scope, and rate limits before saving. All three checkboxes and a Reviewer name are required."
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
        f"**Reviewed:** `{cur['reviewed']}` | **Reviewer:** `{cur.get('reviewer') or 'none'}`"
    )
    st.markdown(
        f"**License:** `{cur['license']}` | **Rate Limit:** `{cur['rate_limit_seconds']}s` | "
        f"**Terms URL:** {cur.get('terms_url') or 'not set'}"
    )
    st.caption(f"Attribution: {cur['attribution']}")
    if cur.get("notes"):
        st.info(cur["notes"])

    reviewer_name = st.text_input(
        "Reviewer Name (required)", value="", key="gov_reviewer_name"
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

    col_save, col_reset = st.columns(2)
    with col_save:
        if st.button("Save Human Review", key="gov_save_btn"):
            try:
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
                )
                st.success(
                    f"Marked '{selected_id}' reviewed by {updated['reviewer']} "
                    f"({updated['access_class']}, {updated['review_date']})."
                )
            except Exception as exc:
                st.error(f"Could not save review: {exc}")
    with col_reset:
        if st.button("Reset to Unreviewed", key="gov_reset_btn"):
            try:
                revoke_source_review(ctx, selected_id)
                st.warning(f"Reset '{selected_id}' to unreviewed.")
            except Exception as exc:
                st.error(f"Could not reset source: {exc}")
