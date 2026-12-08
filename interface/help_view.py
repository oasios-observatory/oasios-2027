"""In-app Help & Docs page rendering local markdown documentation, search, glossary, guides, and metadata."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from interface import ServiceContext
from interface.docs_helper import (
    DOCUMENT_NOT_WRITTEN_MSG,
    HELP_DOCUMENTS,
    PROJECT_ROOT,
    get_about_metadata,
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
    for key, meta in HELP_DOCUMENTS.items():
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
    st: Any, doc_info: dict[str, Any], *, heading: Optional[str] = None
) -> None:
    if heading:
        st.subheader(heading)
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

    t_start, t_howto, t_gloss, t_meth, t_guides, t_about = st.tabs(
        [
            "Getting started",
            "How-to guides",
            "Glossary",
            "Methodology",
            "Page guides",
            "About",
        ]
    )

    with t_start:
        _render_doc_section(st, docs["user_guide"], heading="User Guide")
        _render_doc_section(st, docs["installation"], heading="Installation")

    with t_howto:
        _render_doc_section(st, docs["user_guide"], heading="How-To Guides")
        _render_doc_section(st, docs["experiments"], heading="Experiments")
        _render_doc_section(st, docs["multi_asi"], heading="Multi-ASI Protocol")

    with t_gloss:
        _render_doc_section(st, docs["glossary"], heading="Glossary")

    with t_meth:
        _render_doc_section(st, docs["methodology"], heading="Methodology")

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

    with t_about:
        st.subheader("About OASIOS")
        c1, c2, c3 = st.columns(3)
        c1.metric("App Version", about["app_version"])
        c2.metric("Docs Version", about["docs_version"])
        c3.metric("Schema Version", about["schema_version"])
        st.caption(f"Database Path: `{about['db_path']}`")
        st.caption(
            f"Documents reviewed before `{about['minor_release_date']}` "
            "(or missing a reviewed date) are flagged."
        )
        stale_docs = [d for d in about["documents"] if d["stale_review"]]
        if stale_docs:
            st.warning(
                f"{len(stale_docs)} document(s) have missing or pre-{about['minor_release_date']} review dates."
            )
        st.dataframe(about["documents"], width="stretch")
