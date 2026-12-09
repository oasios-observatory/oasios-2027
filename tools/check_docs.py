"""CLI and programmatic documentation consistency checker for OASIOS."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from interface.docs_helper import (  # noqa: E402
    discover_help_documents,
    extract_toc,
    is_doc_older_than_app,
    load_doc_content,
    parse_front_matter,
    parse_glossary,
)
from interface.ui_guides import PAGE_GUIDES  # noqa: E402

_TERM_CALL_RE = re.compile(r"""(?:render_term_help|term)\(\s*["']([^"']+)["']""")
_MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
_CLI_INVOCATION_RE = re.compile(
    r"(?:python3?|oasios)\s+main\.py\s+([a-z0-9][a-z0-9_-]*)((?:\s+--[a-z0-9_-]+)*)"
)
_CONTROL_PATTERNS = (
    re.compile(r"\*\*(?:Button|Control)\s*:\s*([^*\n]+?)\*\*", re.IGNORECASE),
    re.compile(
        r"(?:click|press|select|toggle)\s+(?:the\s+)?(?:\*\*([^*\n]+?)\*\*|`([^`\n]+?)`)",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:\*\*([^*\n]+?)\*\*|`([^`\n]+?)`)\s+(?:button|checkbox|toggle|control|tab)\b",
        re.IGNORECASE,
    ),
)


def extract_used_glossary_terms(interface_dir: Path) -> set[str]:
    """Collect glossary terms referenced by term()/render_term_help() and PAGE_GUIDES."""
    used: set[str] = set()
    for py_file in sorted(interface_dir.glob("*.py")):
        text = py_file.read_text(encoding="utf-8")
        for m in _TERM_CALL_RE.finditer(text):
            used.add(m.group(1).strip())
    for guide in PAGE_GUIDES.values():
        for t in guide.get("related_terms") or []:
            used.add(str(t).strip())
    return {u for u in used if u}


def extract_user_guide_controls(user_guide_text: str) -> list[str]:
    """Extract button and control labels named in docs/USER_GUIDE.md."""
    labels: list[str] = []
    seen: set[str] = set()
    for pat in _CONTROL_PATTERNS:
        for m in pat.finditer(user_guide_text):
            raw = next((g for g in m.groups() if g), "").strip()
            if not raw:
                continue
            if raw.startswith(("pip ", "python ", "python3 ")):
                continue
            if raw not in seen:
                seen.add(raw)
                labels.append(raw)
    return labels


def _get_app_version(root: Path) -> str:
    pyproject = root / "pyproject.toml"
    if pyproject.exists():
        m = re.search(
            r'^version\s*=\s*["\']([^"\']+)["\']',
            pyproject.read_text(encoding="utf-8"),
            re.MULTILINE,
        )
        if m:
            return m.group(1)
    return "0.2.0"


def _discover_cli_commands_and_flags(root: Path) -> dict[str, set[str]]:
    """Inspect main.py --help and each subcommand --help for valid commands and flags."""
    main_py = root / "main.py"
    if not main_py.exists():
        return {}
    res = subprocess.run(
        [sys.executable, str(main_py), "--help"],
        cwd=str(root),
        capture_output=True,
        text=True,
    )
    m = re.search(r"\{([a-z0-9_,-]+)\}", res.stdout)
    if not m:
        return {}
    cmds = [c.strip() for c in m.group(1).split(",") if c.strip()]
    flag_map: dict[str, set[str]] = {}
    for cmd in cmds:
        sub = subprocess.run(
            [sys.executable, str(main_py), cmd, "--help"],
            cwd=str(root),
            capture_output=True,
            text=True,
        )
        flags = set(re.findall(r"--[a-z0-9_-]+", sub.stdout))
        flag_map[cmd] = flags
    return flag_map


def _check_markdown_links(
    doc_path: Path,
    rel_label: str,
    root: Path,
    errors: list[str],
    broken_links: list[dict[str, str]],
) -> None:
    text = doc_path.read_text(encoding="utf-8")
    self_anchors = {h["anchor"] for h in extract_toc(text)}
    for m in _MD_LINK_RE.finditer(text):
        target = m.group(1).strip()
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        if target.startswith("#"):
            anchor = target[1:]
            if anchor not in self_anchors:
                broken_links.append({"source": rel_label, "target": target})
                errors.append(f"Broken anchor link {target!r} in {rel_label}")
            continue
        rel_part, _, anchor_part = target.partition("#")
        resolved = (doc_path.parent / rel_part).resolve()
        if not resolved.exists():
            resolved_root = (root / rel_part).resolve()
            if not resolved_root.exists():
                broken_links.append({"source": rel_label, "target": target})
                errors.append(f"Broken file link {target!r} in {rel_label}")
                continue
            resolved = resolved_root
        if anchor_part and resolved.suffix.lower() == ".md":
            target_anchors = {
                h["anchor"] for h in extract_toc(resolved.read_text(encoding="utf-8"))
            }
            if anchor_part not in target_anchors:
                broken_links.append({"source": rel_label, "target": target})
                errors.append(f"Broken anchor {target!r} in {rel_label}")


def run_docs_check(project_root: Optional[Path] = None) -> dict[str, Any]:
    """Run all documentation checks and return a structured report."""
    root = Path(project_root or PROJECT_ROOT)
    errors: list[str] = []
    warnings: list[str] = []
    missing_front_matter: list[dict[str, Any]] = []
    app_version = _get_app_version(root)

    interface_dir = root / "interface"
    interface_texts = {
        p.name: p.read_text(encoding="utf-8")
        for p in sorted(interface_dir.glob("*.py"))
    }
    combined_interface = "\n".join(interface_texts.values())

    docs_map = discover_help_documents(root)
    doc_infos: dict[str, dict[str, Any]] = {}
    broken_links: list[dict[str, str]] = []
    cli_map = _discover_cli_commands_and_flags(root)

    # 1. Check all docs exist, are not stubs, have front matter, are not older than app minor version, and have valid links/CLI refs
    for key, meta in docs_map.items():
        doc_path = root / meta["rel_path"]
        info = load_doc_content(doc_path)
        doc_infos[key] = info
        if not info["exists"]:
            errors.append(f"Missing required document: {meta['rel_path']}")
            continue
        if info["is_stub"]:
            errors.append(
                f"Stub document (<30 non-empty lines, {info['non_empty_lines']} lines): {meta['rel_path']}"
            )

        txt = doc_path.read_text(encoding="utf-8")
        fm = parse_front_matter(txt)
        missing_fields = [k for k in ("version", "reviewed") if not fm.get(k)]
        if missing_fields:
            missing_front_matter.append(
                {"path": meta["rel_path"], "missing": missing_fields}
            )
            errors.append(
                f"Missing front-matter {', '.join(missing_fields)} in {meta['rel_path']}"
            )
        elif is_doc_older_than_app(fm.get("version"), app_version):
            errors.append(
                f"Document version {fm.get('version')!r} is older than app version {app_version!r} in {meta['rel_path']}"
            )

        _check_markdown_links(doc_path, meta["rel_path"], root, errors, broken_links)

        if cli_map:
            for m in _CLI_INVOCATION_RE.finditer(txt):
                cmd = m.group(1)
                if cmd not in cli_map:
                    errors.append(
                        f"Nonexistent CLI command {cmd!r} referenced in {meta['rel_path']}"
                    )
                    continue
                valid_flags = cli_map[cmd]
                for fl in re.findall(r"--[a-z0-9_-]+", m.group(2) or ""):
                    if valid_flags and fl not in valid_flags:
                        errors.append(
                            f"Nonexistent CLI flag {fl!r} for command {cmd!r} in {meta['rel_path']}"
                        )

    # 2. Check glossary terms used in interface/ and PAGE_GUIDES exist in docs/GLOSSARY.md
    glossary_path = root / "docs" / "GLOSSARY.md"
    glossary_entries = parse_glossary(glossary_path=glossary_path)
    used_terms = extract_used_glossary_terms(interface_dir)
    missing_terms = sorted(t for t in used_terms if t.lower() not in glossary_entries)
    for t in missing_terms:
        errors.append(f"Glossary term missing from docs/GLOSSARY.md: {t!r}")

    # 3. Check every button, control, or page name named in docs/USER_GUIDE.md exists in interface/
    ug_path = root / "docs" / "USER_GUIDE.md"
    missing_controls: list[str] = []
    if ug_path.exists():
        ug_text = ug_path.read_text(encoding="utf-8")
        for label in extract_user_guide_controls(ug_text):
            if label not in combined_interface:
                missing_controls.append(label)
                errors.append(
                    f"Control/button label {label!r} in docs/USER_GUIDE.md not found in interface/."
                )

    return {
        "ok": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "missing_terms": missing_terms,
        "missing_controls": missing_controls,
        "broken_links": broken_links,
        "missing_front_matter": missing_front_matter,
    }


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify OASIOS in-app docs, glossary terms, control labels, links, and front-matter."
    )
    parser.add_argument(
        "--project-root",
        default=str(PROJECT_ROOT),
        help="Path to OASIOS project root.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output machine-readable JSON.",
    )
    args = parser.parse_args(argv)
    report = run_docs_check(project_root=Path(args.project_root))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(
            f"Docs check: {'PASS' if report['ok'] else 'FAIL'} "
            f"({report['error_count']} error(s), {report['warning_count']} warning(s))"
        )
        for err in report["errors"]:
            print(f"  ERROR: {err}")
        for warn in report["warnings"]:
            print(f"  WARN:  {warn}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
