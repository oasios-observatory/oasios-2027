"""In-app documentation loader, search, TOC, glossary term helper, and metadata."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from interface import ServiceContext

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MIN_DOC_LINES = 30
DOCUMENT_NOT_WRITTEN_MSG = "Document not yet written"
APP_MINOR_RELEASE_DATE = date(2026, 12, 1)

HELP_DOCUMENTS: dict[str, dict[str, str]] = {
    "user_guide": {
        "title": "User Guide",
        "rel_path": "docs/USER_GUIDE.md",
    },
    "installation": {
        "title": "Installation",
        "rel_path": "docs/installation.md",
    },
    "experiments": {
        "title": "Experiments",
        "rel_path": "docs/experiments.md",
    },
    "glossary": {
        "title": "Glossary",
        "rel_path": "docs/GLOSSARY.md",
    },
    "methodology": {
        "title": "Methodology",
        "rel_path": "docs/methodology.md",
    },
    "multi_asi": {
        "title": "Multi-ASI Protocol",
        "rel_path": "docs/MULTI_ASI_PROTOCOL.md",
    },
}


def _parse_version_tuple(ver: Optional[str]) -> Optional[tuple[int, ...]]:
    if not ver:
        return None
    cleaned = str(ver).strip().lstrip("vV")
    parts = cleaned.split(".")
    nums: list[int] = []
    for part in parts:
        m = re.match(r"^(\d+)", part)
        if not m:
            return None
        nums.append(int(m.group(1)))
    return tuple(nums) if nums else None


def is_doc_older_than_app(doc_version: Optional[str], app_version: str) -> bool:
    """Return True when doc_version is missing or strictly older than app_version."""
    dv = _parse_version_tuple(doc_version)
    av = _parse_version_tuple(app_version)
    if dv is None or av is None:
        return dv is None
    n = max(len(dv), len(av))
    dv_pad = dv + (0,) * (n - len(dv))
    av_pad = av + (0,) * (n - len(av))
    return dv_pad < av_pad


def discover_help_documents(
    project_root: Optional[Path] = None,
) -> dict[str, dict[str, str]]:
    """Return all HELP_DOCUMENTS plus every remaining markdown file in docs/."""
    root = Path(project_root or PROJECT_ROOT)
    docs_map: dict[str, dict[str, str]] = {
        k: dict(v) for k, v in HELP_DOCUMENTS.items()
    }
    docs_map["timeseries_guide"] = {
        "title": "Time-Series Workbench Guide",
        "rel_path": "docs/TIMESERIES_GUIDE.md",
    }
    known_paths = {v["rel_path"] for v in docs_map.values()}
    docs_dir = root / "docs"
    if docs_dir.is_dir():
        for md_path in sorted(docs_dir.glob("*.md")):
            rel = f"docs/{md_path.name}"
            if rel in known_paths:
                continue
            stem = md_path.stem
            key = re.sub(r"[^a-z0-9]+", "_", stem.lower()).strip("_")
            while key in docs_map:
                key = f"{key}_doc"
            title = stem.replace("_", " ").replace("-", " ")
            docs_map[key] = {"title": title, "rel_path": rel}
    return docs_map


KEY_GLOSSARY_TERMS: tuple[str, ...] = (
    "Well-formed",
    "Indicator alignment",
    "Adequacy",
    "MDC",
    "Influence model",
    "Snapshot",
    "Claim",
    "Hypothesis",
    "Reviewed source",
)


@dataclass(frozen=True)
class TermEntry:
    """Glossary term label and definition returned by term()."""

    label: str
    definition: str

    def __str__(self) -> str:
        return f"{self.label}: {self.definition}"

    def __contains__(self, item: object) -> bool:
        if not isinstance(item, str):
            return False
        needle = item.lower()
        return needle in self.label.lower() or needle in self.definition.lower()


def _slugify(heading: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s-]", "", heading.strip().lower())
    return re.sub(r"\s+", "-", cleaned).strip("-")


def parse_front_matter(text: str) -> dict[str, Optional[str]]:
    """Extract version and reviewed date from YAML front-matter or header metadata lines."""
    version: Optional[str] = None
    reviewed: Optional[str] = None
    lines = text.splitlines()

    if lines and lines[0].strip() == "---":
        for ln in lines[1:30]:
            if ln.strip() == "---":
                break
            if ":" in ln:
                k, v = ln.split(":", 1)
                key = k.strip().lower()
                val = v.strip().strip("'\"")
                if key in {"version", "docs_version"} and val:
                    version = val
                elif key in {"reviewed", "last_reviewed", "review_date"} and val:
                    reviewed = val[:10]

    if version is None or reviewed is None:
        header_block = "\n".join(lines[:25])
        if version is None:
            m_ver = re.search(
                r"(?:\*\*Version:\*\*|version:)\s*`?([0-9]+\.[0-9]+(?:\.[0-9]+)?)`?",
                header_block,
                re.IGNORECASE,
            )
            if m_ver:
                version = m_ver.group(1)
        if reviewed is None:
            m_rev = re.search(
                r"(?:\*\*(?:Last Verified|Last Updated|Last Reviewed):\*\*|reviewed:|last_reviewed:)\s*`?(\d{4}-\d{2}-\d{2})`?",
                header_block,
                re.IGNORECASE,
            )
            if m_rev:
                reviewed = m_rev.group(1)

    return {"version": version, "reviewed": reviewed}


def extract_toc(markdown_text: str) -> list[dict[str, Any]]:
    """Extract markdown headings (#, ##, ###) with slug anchors."""
    toc: list[dict[str, Any]] = []
    in_code_block = False
    for raw in markdown_text.splitlines():
        stripped = raw.strip()
        if stripped.startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue
        m = re.match(r"^(#{1,3})\s+(.+?)\s*$", raw)
        if m:
            title = m.group(2).strip()
            toc.append(
                {
                    "level": len(m.group(1)),
                    "title": title,
                    "anchor": _slugify(title),
                }
            )
    return toc


def _non_empty_line_count(text: str) -> int:
    return sum(1 for ln in text.splitlines() if ln.strip())


def load_doc_content(path: Path) -> dict[str, Any]:
    """Load a markdown file from disk; mark missing or <30 non-empty lines as stub."""
    if not path.exists():
        return {
            "exists": False,
            "is_stub": True,
            "non_empty_lines": 0,
            "content": None,
            "message": DOCUMENT_NOT_WRITTEN_MSG,
            "toc": [],
            "front_matter": {"version": None, "reviewed": None},
        }
    text = path.read_text(encoding="utf-8")
    non_empty = _non_empty_line_count(text)
    fm = parse_front_matter(text)
    if non_empty < MIN_DOC_LINES:
        return {
            "exists": True,
            "is_stub": True,
            "non_empty_lines": non_empty,
            "content": None,
            "message": DOCUMENT_NOT_WRITTEN_MSG,
            "toc": [],
            "front_matter": fm,
        }
    return {
        "exists": True,
        "is_stub": False,
        "non_empty_lines": non_empty,
        "content": text,
        "message": None,
        "toc": extract_toc(text),
        "front_matter": fm,
    }


def _split_sections(markdown_text: str) -> list[dict[str, str]]:
    sections: list[dict[str, str]] = []
    cur_title = "Introduction"
    cur_anchor = "introduction"
    cur_lines: list[str] = []
    for raw in markdown_text.splitlines():
        m = re.match(r"^(#{1,3})\s+(.+?)\s*$", raw)
        if m:
            if cur_lines:
                sections.append(
                    {
                        "title": cur_title,
                        "anchor": cur_anchor,
                        "body": "\n".join(cur_lines).strip(),
                    }
                )
            cur_title = m.group(2).strip()
            cur_anchor = _slugify(cur_title)
            cur_lines = []
        else:
            cur_lines.append(raw)
    if cur_lines:
        sections.append(
            {
                "title": cur_title,
                "anchor": cur_anchor,
                "body": "\n".join(cur_lines).strip(),
            }
        )
    return sections


def _highlight_snippet(text: str, query: str, *, radius: int = 120) -> str:
    idx = text.lower().find(query.lower())
    if idx < 0:
        return text[: radius * 2]
    start = max(0, idx - radius)
    end = min(len(text), idx + len(query) + radius)
    snippet = text[start:end].replace("\n", " ")
    pattern = re.compile(re.escape(query), re.IGNORECASE)
    highlighted = pattern.sub(lambda m: f"**{m.group(0)}**", snippet)
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(text) else ""
    return f"{prefix}{highlighted}{suffix}"


def search_docs(
    query: str, *, project_root: Optional[Path] = None
) -> list[dict[str, str]]:
    """Search all Help markdown files locally and return matching sections with highlighted snippets."""
    q = str(query or "").strip()
    if not q:
        return []
    root = Path(project_root or PROJECT_ROOT)
    results: list[dict[str, str]] = []
    for doc_key, meta in discover_help_documents(root).items():
        path = root / meta["rel_path"]
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        for sec in _split_sections(text):
            haystack = f"{sec['title']}\n{sec['body']}"
            if q.lower() in haystack.lower():
                results.append(
                    {
                        "doc_key": doc_key,
                        "doc_title": meta["title"],
                        "section_title": sec["title"],
                        "anchor": sec["anchor"],
                        "snippet": _highlight_snippet(haystack, q),
                    }
                )
    return results


def parse_glossary(
    glossary_path: Optional[Path] = None,
) -> dict[str, TermEntry]:
    """Parse docs/GLOSSARY.md entries into a normalized lookup dict."""
    path = Path(glossary_path or (PROJECT_ROOT / "docs" / "GLOSSARY.md"))
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    entries: dict[str, TermEntry] = {}

    # Pattern 1: - **Term** *(note)*: definition  OR  **Term**: definition
    bullet_pat = re.compile(
        r"^\s*(?:[-*]\s+)?\*\*([^*]+?)\*\*(?:\s*\*[^*]+\*)?\s*:\s*(.+?)\s*$"
    )
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        raw = lines[i]
        m = bullet_pat.match(raw)
        if m:
            label = m.group(1).strip()
            defn = m.group(2).strip()
            entries[label.lower()] = TermEntry(label=label, definition=defn)
            i += 1
            continue
        # Pattern 2: **Term** on its own line followed by definition paragraph
        m_bold_line = re.match(r"^\*\*([^*]+?)\*\*\s*$", raw.strip())
        if m_bold_line:
            label = m_bold_line.group(1).strip()
            body_lines: list[str] = []
            j = i + 1
            while j < len(lines):
                nxt = lines[j].strip()
                if (
                    re.match(r"^#{1,3}\s+", lines[j])
                    or re.match(r"^\*\*([^*]+?)\*\*\s*$", nxt)
                    or nxt == "---"
                ):
                    break
                if nxt:
                    body_lines.append(nxt)
                elif body_lines:
                    break
                j += 1
            if body_lines:
                entries[label.lower()] = TermEntry(
                    label=label, definition=" ".join(body_lines)
                )
            i = j
            continue
        # Pattern 3: ### Term followed by definition paragraph
        m_h = re.match(r"^#{2,3}\s+(.+?)\s*$", raw)
        if m_h:
            label = m_h.group(1).strip()
            body_lines = []
            j = i + 1
            while j < len(lines) and not re.match(r"^#{1,3}\s+", lines[j]):
                if lines[j].strip():
                    body_lines.append(lines[j].strip())
                elif body_lines:
                    break
                j += 1
            if body_lines and label.lower() not in {"oasios glossary", "glossary"}:
                entries[label.lower()] = TermEntry(
                    label=label, definition=" ".join(body_lines)
                )
            i = j
            continue
        i += 1
    return entries


def term(name: str, *, glossary_path: Optional[Path] = None) -> TermEntry:
    """Return TermEntry from docs/GLOSSARY.md; raises KeyError if missing."""
    key = str(name or "").strip().lower()
    if not key:
        raise KeyError("Glossary term name cannot be empty.")
    entries = parse_glossary(glossary_path=glossary_path)
    if key not in entries:
        raise KeyError(f"Glossary term {name!r} is missing from docs/GLOSSARY.md.")
    return entries[key]


def render_term_help(label: str, *, glossary_path: Optional[Path] = None) -> None:
    """Render a UI term badge with glossary help/popover in Streamlit."""
    import streamlit as st

    try:
        entry = term(label, glossary_path=glossary_path)
        help_text = entry.definition
        display = entry.label
    except KeyError:
        display = label
        help_text = f"{DOCUMENT_NOT_WRITTEN_MSG} in docs/GLOSSARY.md."

    if hasattr(st, "popover"):
        with st.popover(display):
            st.write(help_text)
    else:
        st.caption(f"**{display}**: {help_text}")


def get_about_metadata(
    ctx: Optional["ServiceContext"] = None,
    *,
    project_root: Optional[Path] = None,
) -> dict[str, Any]:
    """Return app version, docs version, schema version, db_path, and per-doc review dates."""
    root = Path(project_root or PROJECT_ROOT)
    app_version = "unknown"
    pyproject = root / "pyproject.toml"
    if pyproject.exists():
        m = re.search(
            r'^version\s*=\s*["\']([^"\']+)["\']',
            pyproject.read_text(encoding="utf-8"),
            re.MULTILINE,
        )
        if m:
            app_version = m.group(1)

    mig_dir = root / "database" / "migrations"
    schema_version = "unknown"
    if mig_dir.is_dir():
        nums = sorted(
            p.name.split("_", 1)[0]
            for p in mig_dir.glob("*.sql")
            if p.name[:3].isdigit()
        )
        if nums:
            schema_version = nums[-1]

    docs_rows: list[dict[str, Any]] = []
    docs_version = app_version
    for key, meta in discover_help_documents(root).items():
        path = root / meta["rel_path"]
        info = load_doc_content(path)
        fm = info["front_matter"]
        rev_str = fm.get("reviewed")
        stale = False
        if not rev_str:
            stale = True
        else:
            try:
                stale = date.fromisoformat(rev_str[:10]) < APP_MINOR_RELEASE_DATE
            except ValueError:
                stale = True
        older_ver = is_doc_older_than_app(fm.get("version"), app_version)
        if fm.get("version") and docs_version == app_version:
            docs_version = str(fm["version"])
        docs_rows.append(
            {
                "document": meta["title"],
                "path": meta["rel_path"],
                "exists": info["exists"],
                "is_stub": info["is_stub"],
                "version": fm.get("version") or "missing",
                "last_reviewed": rev_str or "missing",
                "reviewed": rev_str or "missing",
                "older_than_app_version": older_ver,
                "stale_review": stale or older_ver,
            }
        )

    return {
        "app_version": app_version,
        "docs_version": docs_version,
        "schema_version": schema_version,
        "db_path": str(ctx.db_path) if ctx is not None else "n/a",
        "minor_release_date": APP_MINOR_RELEASE_DATE.isoformat(),
        "documents": docs_rows,
    }
