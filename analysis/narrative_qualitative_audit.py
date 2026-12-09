"""Read-only narrative diagnostic audit (7 detectors, per-method & per-cell summaries) and system-name extraction."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Optional, Sequence

from tools.audit_multi_asi import classify_narrative_multi_asi

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_AUDIT_WORDS_PATH = PROJECT_ROOT / "config" / "narrative_audit_words.yaml"

_NON_SYSTEM_STOPWORDS = frozenset(
    {
        "the",
        "a",
        "an",
        "in",
        "on",
        "at",
        "by",
        "for",
        "to",
        "of",
        "as",
        "over",
        "within",
        "despite",
        "ultimately",
        "however",
        "catalyst",
        "acceleration",
        "inflection",
        "point",
        "stabilization",
        "implications",
        "economic",
        "geopolitical",
        "societal",
        "alignment",
        "wildcards",
        "narrative",
        "arcs",
        "asi",
        "asis",
        "ai",
        "phoenix",
        "event",
        "phoenix event",
        "universal",
        "basic",
        "income",
    }
)


def _parse_audit_config_stdlib(text: str) -> dict[str, Any]:
    """Minimal stdlib YAML parser for config/narrative_audit_words.yaml when PyYAML is absent."""
    cfg: dict[str, Any] = {
        "checklist_max_fields_per_paragraph": 3,
        "parameter_field_terms": [],
        "snake_case_ignore": [],
        "raw_number_patterns": [],
        "real_entities": [],
        "rules": [],
    }
    top_list_key: Optional[str] = None
    cur_rule: Optional[dict[str, Any]] = None
    rule_list_key: Optional[str] = None

    for raw in text.splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        stripped = line.lstrip()
        indent = len(line) - len(stripped)

        if indent == 0 and ":" in stripped:
            k, v = stripped.split(":", 1)
            key = k.strip()
            val = v.strip().strip("'\"")
            if key == "checklist_max_fields_per_paragraph":
                cfg[key] = int(val)
                top_list_key = None
            elif key in {
                "parameter_field_terms",
                "snake_case_ignore",
                "raw_number_patterns",
                "real_entities",
                "rules",
            }:
                top_list_key = key
            continue

        if top_list_key == "rules":
            if stripped.startswith("- id:"):
                if cur_rule is not None:
                    cfg["rules"].append(cur_rule)
                cur_rule = {
                    "id": stripped.split(":", 1)[1].strip().strip("'\""),
                    "parameter_paths": [],
                    "contradictory_words": [],
                }
                rule_list_key = None
                continue
            if cur_rule is None:
                continue
            if stripped.startswith("- ") and rule_list_key is not None:
                cur_rule[rule_list_key].append(stripped[2:].strip().strip("'\""))
                continue
            if ":" in stripped:
                k, v = stripped.split(":", 1)
                key = k.strip()
                val = v.strip().strip("'\"")
                if key in {"parameter_paths", "contradictory_words"} and not val:
                    rule_list_key = key
                elif key in {"threshold", "min_val", "max_val"}:
                    rule_list_key = None
                    cur_rule[key] = float(val)
                else:
                    rule_list_key = None
                    cur_rule[key] = val
        elif top_list_key is not None and stripped.startswith("- "):
            cfg[top_list_key].append(stripped[2:].strip().strip("'\""))

    if cur_rule is not None:
        cfg["rules"].append(cur_rule)
    return cfg


def load_audit_config(
    config_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Load the full narrative audit config dict from YAML."""
    path = Path(config_path or DEFAULT_AUDIT_WORDS_PATH)
    if not path.exists():
        return {"rules": []}
    text = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        loaded = yaml.safe_load(text) or {}
        return dict(loaded) if isinstance(loaded, dict) else {"rules": []}
    except ImportError:
        return _parse_audit_config_stdlib(text)


def load_audit_word_rules(
    config_path: Optional[Path | str] = None,
) -> list[dict[str, Any]]:
    """Load qualitative-word audit rules from YAML."""
    cfg = load_audit_config(config_path=config_path)
    return [dict(r) for r in (cfg.get("rules") or []) if isinstance(r, dict)]


def _lookup_numeric_param(
    params: dict[str, Any], paths: Sequence[str]
) -> Optional[float]:
    for path in paths:
        cur: Any = params
        for part in str(path).split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                cur = None
                break
        if isinstance(cur, (int, float)) and not isinstance(cur, bool):
            return float(cur)
    return None


def _full_narrative_text(sc: dict[str, Any]) -> str:
    parts: list[str] = []
    for k in ("title", "summary", "narrative"):
        v = sc.get(k)
        if isinstance(v, str) and v.strip():
            parts.append(v.strip())
    assembled = sc.get("assembled_data")
    if isinstance(assembled, str):
        try:
            assembled = json.loads(assembled)
        except Exception:
            assembled = None
    if isinstance(assembled, dict):
        inner = assembled.get("scenario") or assembled
        if isinstance(inner, dict):
            v = inner.get("executive_summary")
            if isinstance(v, str) and v.strip():
                parts.append(v.strip())
            for sec in ("narrative_arcs", "implications"):
                d = inner.get(sec)
                if isinstance(d, dict):
                    parts.extend(str(val) for val in d.values() if isinstance(val, str))
    return "\n".join(parts)


def extract_named_asi_systems(narrative_text: str) -> list[str]:
    """Extract candidate named ASI systems from scenario narrative text (deterministic heuristic)."""
    text = str(narrative_text or "")
    if not text.strip():
        return []
    candidates: list[str] = []
    seen: set[str] = set()

    for m in re.finditer(r"['‘’]([A-Z][A-Za-z0-9_-]{2,24})['‘’]", text):
        cand = m.group(1).strip()
        if cand.lower() not in _NON_SYSTEM_STOPWORDS and cand not in seen:
            seen.add(cand)
            candidates.append(cand)

    for m in re.finditer(
        r"\b([A-Z][a-zA-Z0-9_-]{2,20})\b(?=\s+(?:and\s+[A-Z][a-zA-Z0-9_-]{2,20}\b|is\s+an?\s+ASI|emerges|surpasses|initiates|operates|demonstrated))",
        text,
    ):
        cand = m.group(1).strip()
        if cand.lower() not in _NON_SYSTEM_STOPWORDS and cand not in seen:
            seen.add(cand)
            candidates.append(cand)

    for m in re.finditer(
        r"\b([A-Z][a-zA-Z0-9_-]{2,20})\s+and\s+([A-Z][a-zA-Z0-9_-]{2,20})\b", text
    ):
        a, b = m.group(1).strip(), m.group(2).strip()
        if a in seen and b.lower() not in _NON_SYSTEM_STOPWORDS and b not in seen:
            seen.add(b)
            candidates.append(b)

    return candidates


def _rule_matches(rule: dict[str, Any], num_val: float) -> tuple[bool, str]:
    if "min_val" in rule or "max_val" in rule:
        lo = float(rule.get("min_val", float("-inf")))
        hi = float(rule.get("max_val", float("inf")))
        return (lo <= num_val <= hi), f"[{lo:.2f}, {hi:.2f}]"
    op = str(rule.get("operator") or ">")
    thresh = float(rule.get("threshold", 0.5))
    hit = (
        (num_val > thresh)
        if op == ">"
        else (
            (num_val >= thresh)
            if op == ">="
            else (num_val < thresh) if op == "<" else (num_val <= thresh)
        )
    )
    return hit, f"{op} {thresh}"


def audit_narrative_against_parameters(
    scenarios: Sequence[dict[str, Any]],
    pset_by_id: dict[str, dict[str, Any]],
    *,
    word_rules: Optional[Sequence[dict[str, Any]]] = None,
    config_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Run all 7 read-only narrative diagnostic detectors and summarize per method and per cell."""
    cfg = load_audit_config(config_path=config_path)
    rules = (
        list(word_rules)
        if word_rules is not None
        else [dict(r) for r in (cfg.get("rules") or []) if isinstance(r, dict)]
    )
    max_fields_para = int(cfg.get("checklist_max_fields_per_paragraph") or 3)
    field_terms = [
        str(t).strip()
        for t in (cfg.get("parameter_field_terms") or [])
        if str(t).strip()
    ]
    snake_ignore = {
        str(s).strip().lower() for s in (cfg.get("snake_case_ignore") or [])
    }
    raw_num_pats = [
        re.compile(str(p), re.IGNORECASE)
        for p in (cfg.get("raw_number_patterns") or [r"\b\d+\.\d{2,3}\b"])
    ]
    real_entities = [
        str(e).strip() for e in (cfg.get("real_entities") or []) if str(e).strip()
    ]

    findings: list[dict[str, Any]] = []
    counts_by_rule: dict[str, int] = {str(r.get("id") or "rule"): 0 for r in rules}
    detector_counts: Counter[str] = Counter()
    by_method: dict[str, Counter[str]] = {}
    by_cell: dict[str, Counter[str]] = {}
    examples_by_detector: dict[str, list[dict[str, Any]]] = {}
    system_name_to_scenarios: dict[str, list[str]] = {}

    checked = 0
    flagged_scenarios: set[str] = set()

    def _record(
        *,
        sid: str,
        title: str,
        method: str,
        cell: str,
        detector: str,
        rule_id: str,
        detail: str,
        matched_word: str = "",
        parameter: str = "",
        numeric_value: Optional[float] = None,
        condition: str = "",
        excerpt: str = "",
    ) -> None:
        flagged_scenarios.add(sid)
        detector_counts[detector] += 1
        by_method.setdefault(method, Counter())[detector] += 1
        by_cell.setdefault(cell, Counter())[detector] += 1
        item = {
            "scenario_id": sid[:8],
            "title": title,
            "method": method,
            "cell": cell,
            "detector": detector,
            "rule_id": rule_id,
            "parameter": parameter,
            "numeric_value": numeric_value,
            "condition": condition,
            "matched_word": matched_word,
            "detail": detail,
            "excerpt": excerpt,
        }
        findings.append(item)
        ex_list = examples_by_detector.setdefault(detector, [])
        if len(ex_list) < 3:
            ex_list.append(item)

    for sc in scenarios:
        if not isinstance(sc, dict) or sc.get("excluded"):
            continue
        checked += 1
        sid = str(sc.get("id") or "")
        title = str(sc.get("title") or "(untitled)")
        method = str(sc.get("generation_method") or "unknown")

        pset = pset_by_id.get(str(sc.get("parameter_set_id") or "")) or {}
        params = pset.get("parameters")
        if not isinstance(params, dict):
            params = sc.get("structured_data")
        if not isinstance(params, dict):
            params = {}

        m_block = (
            params.get("multi_asi") if isinstance(params.get("multi_asi"), dict) else {}
        )
        cell = str(m_block.get("number_of_asis") or "not_specified")
        text = _full_narrative_text(sc)
        if not text:
            continue

        # 1. Qualitative-word vs numeric-parameter band mismatch
        for rule in rules:
            rid = str(rule.get("id") or "rule")
            paths = rule.get("parameter_paths") or []
            words = [
                str(w).strip()
                for w in (rule.get("contradictory_words") or [])
                if str(w).strip()
            ]
            num_val = _lookup_numeric_param(params, paths)
            if num_val is None:
                continue
            triggered, cond_str = _rule_matches(rule, num_val)
            if not triggered:
                continue
            for word in words:
                m = re.search(rf"\b{re.escape(word)}\b", text, re.IGNORECASE)
                if m:
                    start = max(0, m.start() - 45)
                    end = min(len(text), m.end() + 45)
                    excerpt = text[start:end].replace("\n", " ").strip()
                    counts_by_rule[rid] = counts_by_rule.get(rid, 0) + 1
                    _record(
                        sid=sid,
                        title=title,
                        method=method,
                        cell=cell,
                        detector="numeric_vs_qualitative",
                        rule_id=rid,
                        parameter=paths[0] if paths else rid,
                        numeric_value=round(num_val, 4),
                        condition=cond_str,
                        matched_word=m.group(0),
                        detail=f"{paths[0] if paths else rid}={round(num_val, 4)} ({cond_str}) vs '{m.group(0)}'",
                        excerpt=excerpt,
                    )

        # 2. snake_case identifiers in narrative
        snake_hits = [
            m.group(0)
            for m in re.finditer(r"\b[a-z]+(?:_[a-z0-9]+)+\b", text)
            if m.group(0).lower() not in snake_ignore
        ]
        if snake_hits:
            _record(
                sid=sid,
                title=title,
                method=method,
                cell=cell,
                detector="snake_case_identifiers",
                rule_id="snake_case_in_narrative",
                matched_word=", ".join(dict.fromkeys(snake_hits)),
                detail=f"{len(snake_hits)} snake_case token(s): {', '.join(dict.fromkeys(snake_hits))}",
                excerpt=snake_hits[0],
            )

        # 3. Raw parameter values quoted as numbers (counted per narrative)
        raw_num_hits: list[str] = []
        for pat in raw_num_pats:
            for m in pat.finditer(text):
                raw_num_hits.append(m.group(0))
        if raw_num_hits:
            _record(
                sid=sid,
                title=title,
                method=method,
                cell=cell,
                detector="raw_parameter_numbers",
                rule_id="raw_numbers_in_narrative",
                numeric_value=float(len(raw_num_hits)),
                matched_word=", ".join(raw_num_hits[:5]),
                detail=f"{len(raw_num_hits)} raw parameter number quote(s)",
                excerpt=", ".join(raw_num_hits[:5]),
            )

        # 4. Parameter checklist paragraphs (> N parameter-field names in one paragraph)
        for p_idx, para in enumerate(re.split(r"\n\s*\n|\n", text), start=1):
            if not para.strip():
                continue
            matched_terms = [
                ft
                for ft in field_terms
                if re.search(rf"\b{re.escape(ft)}\b", para, re.IGNORECASE)
            ]
            if len(matched_terms) > max_fields_para:
                _record(
                    sid=sid,
                    title=title,
                    method=method,
                    cell=cell,
                    detector="parameter_checklist_paragraph",
                    rule_id="checklist_paragraph",
                    numeric_value=float(len(matched_terms)),
                    condition=f"> {max_fields_para}",
                    matched_word=", ".join(matched_terms),
                    detail=f"Paragraph {p_idx} mentions {len(matched_terms)} parameter fields (> {max_fields_para})",
                    excerpt=para[:100].strip(),
                )

        # 5. Real countries and organizations not in parameter set
        params_dump = json.dumps(params, ensure_ascii=False).lower()
        for ent in real_entities:
            if (
                re.search(rf"\b{re.escape(ent)}\b", text)
                and ent.lower() not in params_dump
            ):
                _record(
                    sid=sid,
                    title=title,
                    method=method,
                    cell=cell,
                    detector="ungrounded_real_entity",
                    rule_id="real_entity_not_in_params",
                    matched_word=ent,
                    detail=f"Real entity '{ent}' in narrative not present in parameter set",
                    excerpt=ent,
                )

        # 6. Collect invented system names for cross-scenario reuse check
        sys_names = extract_named_asi_systems(text)
        for sname in sys_names:
            system_name_to_scenarios.setdefault(sname, []).append(title)

        # 7. Entity-count mismatch (declared number_of_asis vs narrative names/rules)
        num_asis = str(m_block.get("number_of_asis") or "")
        if num_asis in ("one", "two_to_three", "many"):
            ent_cls = classify_narrative_multi_asi(text)
            expected = "single" if num_asis == "one" else "multiple"
            if ent_cls["label"] not in (expected, "unclear"):
                _record(
                    sid=sid,
                    title=title,
                    method=method,
                    cell=cell,
                    detector="entity_count_mismatch",
                    rule_id="cardinality_mismatch",
                    matched_word=ent_cls["label"],
                    detail=f"Declared '{num_asis}' (expected {expected}), narrative classified as '{ent_cls['label']}'",
                    excerpt=", ".join(sys_names) or ent_cls["label"],
                )

    reused_system_names = [
        {
            "system_name": sname,
            "count": len(sc_titles),
            "scenarios": sc_titles,
        }
        for sname, sc_titles in sorted(system_name_to_scenarios.items())
        if len(sc_titles) >= 2
    ]

    return {
        "tool_diagnostic_label": "Tool diagnostics only (kept separate from world signals/indicators).",
        "total_scenarios_checked": checked,
        "flagged_scenario_count": len(flagged_scenarios),
        "consistent_scenario_count": max(0, checked - len(flagged_scenarios)),
        "findings_count": len(findings),
        "counts_by_rule": counts_by_rule,
        "counts_by_detector": dict(detector_counts),
        "counts_by_method": {m: dict(c) for m, c in sorted(by_method.items())},
        "counts_by_cell": {cell: dict(c) for cell, c in sorted(by_cell.items())},
        "reused_system_names": reused_system_names,
        "examples_by_detector": examples_by_detector,
        "findings": findings,
    }
