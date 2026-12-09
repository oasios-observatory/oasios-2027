"""In-app Help & Docs page rendering local markdown documentation, search, glossary, guides, and metadata."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from interface import ServiceContext
from interface.docs_helper import (
    DOCUMENT_NOT_WRITTEN_MSG,
    PROJECT_ROOT,
    discover_help_documents,
    get_about_metadata,
    is_doc_older_than_app,
    load_doc_content,
    search_docs,
)
from interface.safeguards import render_security_banner
from interface.ui_guides import PAGE_GUIDES, render_page_guide


def load_help_overview(
    ctx: Optional[ServiceContext] = None,
    *,
    project_root: Optional[Path] = None,
) -> dict[str, Any]:
    """Load status, TOC, and content for all Help documents plus About metadata."""
    root = Path(project_root or PROJECT_ROOT)
    docs: dict[str, dict[str, Any]] = {}
    for key, meta in discover_help_documents(root).items():
        docs[key] = {
            "title": meta["title"],
            "rel_path": meta["rel_path"],
            **load_doc_content(root / meta["rel_path"]),
        }
    return {
        "documents": docs,
        "about": get_about_metadata(ctx, project_root=root),
        "page_guides": PAGE_GUIDES,
    }


def _render_doc_section(
    st: Any,
    doc_info: dict[str, Any],
    *,
    heading: Optional[str] = None,
    app_version: Optional[str] = None,
) -> None:
    if heading:
        st.subheader(heading)
    fm = doc_info.get("front_matter") or {}
    doc_ver = fm.get("version") or "missing"
    last_rev = fm.get("reviewed") or "missing"
    st.caption(
        f"Source: `{doc_info.get('rel_path', '')}` | Version: `{doc_ver}` | Last reviewed: `{last_rev}`"
    )
    if app_version and is_doc_older_than_app(fm.get("version"), app_version):
        st.warning(
            f"This document (version `{doc_ver}`) is older than app version `{app_version}` or lacks version metadata."
        )
    if doc_info.get("is_stub") or not doc_info.get("content"):
        st.warning(f"{doc_info.get('rel_path')}: {DOCUMENT_NOT_WRITTEN_MSG}")
        return
    toc = doc_info.get("toc") or []
    if toc:
        with st.expander("Table of Contents", expanded=False):
            for item in toc:
                indent = "  " * max(0, int(item["level"]) - 1)
                st.markdown(f"{indent}- [{item['title']}](#{item['anchor']})")
    st.markdown(doc_info["content"])


def render(ctx: ServiceContext) -> None:
    """Render the Help & Docs page in Streamlit."""
    import streamlit as st

    st.header("Help & Docs")
    render_security_banner(ctx)
    render_page_guide("help")
    st.caption(
        "Offline documentation viewer, local section search, glossary definitions, page guides, and version metadata."
    )

    query = st.text_input(
        "Search documentation",
        value="",
        placeholder="Search methodology, glossary, user guide...",
        key="help_search_query",
    )
    if query.strip():
        matches = search_docs(query.strip())
        st.subheader(f"Search Results ({len(matches)})")
        if matches:
            for m in matches:
                st.markdown(
                    f"**{m['doc_title']}** — [{m['section_title']}](#{m['anchor']})"
                )
                st.markdown(m["snippet"])
        else:
            st.info("No matching sections found.")

    ov = load_help_overview(ctx)
    docs = ov["documents"]
    about = ov["about"]
    app_ver = about["app_version"]

    t_start, t_howto, t_workflows, t_gloss, t_meth, t_all, t_guides, t_about = st.tabs(
        [
            "Getting started",
            "How-to guides",
            "Research workflows",
            "Glossary",
            "Methodology",
            "All docs",
            "Page guides",
            "About",
        ]
    )

    with t_start:
        _render_doc_section(
            st, docs["user_guide"], heading="User Guide", app_version=app_ver
        )
        _render_doc_section(
            st, docs["installation"], heading="Installation", app_version=app_ver
        )

    with t_howto:
        _render_doc_section(
            st, docs["user_guide"], heading="How-To Guides", app_version=app_ver
        )
        _render_doc_section(
            st, docs["experiments"], heading="Experiments", app_version=app_ver
        )
        _render_doc_section(
            st, docs["multi_asi"], heading="Multi-ASI Protocol", app_version=app_ver
        )

    with t_workflows:
        st.subheader("Research Workflows")
        st.markdown(
            "- **Time-Series Workbench Guide**: `docs/TIMESERIES_GUIDE.md` "
            "(question -> series definition -> audit -> recipe -> plan -> run -> record)\n"
            "- **User Guide Sections**: `docs/USER_GUIDE.md` "
            "(Setup Checklist, Signals, Scenarios, Multi-ASI, Time-Series Workbench, Reports)"
        )
        ts_doc = docs.get("timeseries_guide")
        if ts_doc:
            _render_doc_section(
                st,
                ts_doc,
                heading="Time-Series Workbench Guide",
                app_version=app_ver,
            )
        ug_toc = (docs.get("user_guide") or {}).get("toc") or []
        if ug_toc:
            st.subheader("User Guide Sections")
            for item in ug_toc:
                st.markdown(f"- [{item['title']}](docs/USER_GUIDE.md#{item['anchor']})")

    with t_gloss:
        _render_doc_section(
            st, docs["glossary"], heading="Glossary", app_version=app_ver
        )

    with t_meth:
        _render_doc_section(
            st, docs["methodology"], heading="Methodology", app_version=app_ver
        )

    with t_all:
        st.subheader("All Documentation Files (`docs/`)")
        doc_keys = list(docs.keys())
        selected_key = st.selectbox(
            "Select document",
            doc_keys,
            format_func=lambda k: f"{docs[k]['title']} ({docs[k]['rel_path']})",
            key="help_all_docs_select",
        )
        if selected_key and selected_key in docs:
            _render_doc_section(
                st,
                docs[selected_key],
                heading=docs[selected_key]["title"],
                app_version=app_ver,
            )

    with t_guides:
        st.subheader("All Page Guides")
        for key, guide in PAGE_GUIDES.items():
            with st.expander(f"{key}", expanded=False):
                st.markdown(f"**Purpose**: {guide.get('purpose', '')}")
                st.markdown(f"**How to Read**: {guide.get('how_to_read', '')}")
                st.markdown(f"**Limits**: {guide.get('limits', '')}")
                st.markdown(f"**Workflow**: {guide.get('workflow', '')}")
                if guide.get("related_terms"):
                    st.markdown(
                        "**Related Terms**: "
                        + ", ".join(f"`{t}`" for t in guide["related_terms"])
                    )
                controls = guide.get("controls") or guide.get("active_guidelines")
                if controls:
                    st.markdown("**Controls**")
                    for ctrl in controls:
                        st.markdown(f"- {ctrl}")

    with t_about:
        st.subheader("About OASIOS")
        c1, c2, c3 = st.columns(3)
        c1.metric("App Version", about["app_version"])
        c2.metric("Docs Version", about["docs_version"])
        c3.metric("Schema Version", about["schema_version"])
        st.caption(f"Database Path: `{about['db_path']}`")
        st.caption(
            f"Documents reviewed before `{about['minor_release_date']}` "
            "(or missing a reviewed date) or older than app version `{app_ver}` are flagged."
        )
        stale_docs = [d for d in about["documents"] if d["stale_review"]]
        if stale_docs:
            st.warning(
                f"{len(stale_docs)} document(s) have missing/stale review dates or versions older than {app_ver}."
            )
        st.dataframe(about["documents"], width="stretch")
