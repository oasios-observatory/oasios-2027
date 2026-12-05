"""Source credibility, 15-category ASI taxonomy, corroboration, and fact/assessment separation."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from typing import Any, Optional, Sequence
from urllib.parse import urlparse

from signal_intelligence.connectors.source_registry import SourceRegistry, SourceRegistryEntry

ASI_TAXONOMY_CATEGORIES: tuple[str, ...] = (
    "capability_scaling",
    "algorithmic_efficiency",
    "compute_and_hardware",
    "ai_autonomy_and_agency",
    "alignment_and_safety",
    "interpretability_and_control",
    "deception_and_oversight",
    "governance_and_policy",
    "geopolitics_and_security",
    "economic_and_labor",
    "open_source_and_proliferation",
    "energy_and_infrastructure",
    "bio_and_cyber_risk",
    "public_attention_and_trust",
    "forecasting_and_timelines",
)

_TAXONOMY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "capability_scaling": ("frontier", "scaling", "reasoning", "general intelligence", "agi", "superintelligence"),
    "algorithmic_efficiency": ("algorithm", "efficiency", "sample", "distillation", "architecture"),
    "compute_and_hardware": ("compute", "flop", "gpu", "tpu", "chip", "semiconductor", "cluster"),
    "ai_autonomy_and_agency": ("autonomy", "autonomous", "agent", "agentic", "tool use", "self-improvement"),
    "alignment_and_safety": ("alignment", "safety", "corrigible", "value", "rlhf"),
    "interpretability_and_control": ("interpretability", "mechanistic", "control", "probe", "circuit"),
    "deception_and_oversight": ("deception", "oversight", "scheming", "sandbagging", "evaluation", "eval"),
    "governance_and_policy": ("governance", "policy", "regulation", "treaty", "nist", "federal register", "eur-lex", "congress"),
    "geopolitics_and_security": ("geopolitic", "security", "aisi", "defense", "export control", "national"),
    "economic_and_labor": ("economic", "labor", "sec ", "edgar", "10-k", "productivity", "automation", "market"),
    "open_source_and_proliferation": ("open source", "open-weight", "weights", "proliferation", "github"),
    "energy_and_infrastructure": ("energy", "power", "grid", "electricity", "eia", "iea", "datacenter", "mineral", "usgs"),
    "bio_and_cyber_risk": ("bio", "cyber", "vulnerability", "cbrn", "exploit"),
    "public_attention_and_trust": ("wikipedia", "pageviews", "attention", "trust", "public", "gdelt", "media"),
    "forecasting_and_timelines": ("forecast", "timeline", "prediction", "horizon", "epoch", "ai index"),
}

_SOURCE_CREDIBILITY: dict[str, float] = {
    "openalex": 0.92,
    "arxiv": 0.90,
    "federal_register": 0.95,
    "sec_edgar": 0.94,
    "epoch_ai": 0.92,
    "wikipedia_pageviews": 0.72,
    "metr": 0.93,
    "nist": 0.96,
    "uk_aisi": 0.95,
    "caisi": 0.95,
    "eia": 0.93,
    "eur_lex": 0.95,
    "oecd_ai": 0.91,
    "patentsview": 0.92,
    "uspto": 0.93,
    "congress_gov": 0.94,
    "gdelt": 0.74,
    "openreview": 0.89,
    "crossref": 0.91,
    "stanford_ai_index": 0.93,
    "usgs": 0.94,
    "iea": 0.92,
    "semantic_scholar": 0.88,
    "github": 0.78,
    "huggingface": 0.80,
    "tech_feed": 0.76,
    "policy_feed": 0.85,
}

_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]+")
_WS_RE = re.compile(r"\s+")


def compute_story_fingerprint(title: str, url: str = "") -> str:
    """Compute a normalized story fingerprint so reposts map to one independence group."""
    norm_title = _WS_RE.sub(" ", _NON_ALNUM_RE.sub(" ", (title or "").lower())).strip()
    tokens = [t for t in norm_title.split() if len(t) > 2][:10]
    canonical = " ".join(tokens)
    if not canonical and url:
        canonical = urlparse(url).path.lower()
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def classify_asi_taxonomy(title: str, content: str = "", source_name: str = "") -> str:
    """Classify a signal against the 15-category ASI taxonomy."""
    blob = f"{title} {content} {source_name}".lower()
    best_cat = "capability_scaling"
    best_hits = 0
    for cat in ASI_TAXONOMY_CATEGORIES:
        hits = sum(1 for kw in _TAXONOMY_KEYWORDS.get(cat, ()) if kw in blob)
        if hits > best_hits:
            best_hits = hits
            best_cat = cat
    return best_cat


def tag_signal_credibility(
    item: dict[str, Any],
    source_name: Optional[str] = None,
    *,
    registry_entry: Optional[SourceRegistryEntry] = None,
) -> dict[str, Any]:
    """Attach credibility, independence group, evidence type, attribution, taxonomy, and separated facts/assessments."""
    enriched = dict(item)
    src = str(source_name or enriched.get("source") or enriched.get("source_name") or "unknown").lower()
    entry = registry_entry or SourceRegistry().get(src)

    credibility = entry.credibility_score if entry is not None else _SOURCE_CREDIBILITY.get(src, 0.70)
    evidence_type = str(enriched.get("evidence_type") or (entry.evidence_type if entry is not None else "commentary"))
    attribution = str(enriched.get("attribution") or (entry.attribution if entry is not None else src))
    metadata_only = bool(entry is not None and not entry.full_text_allowed)

    title = str(enriched.get("title") or "")
    raw_summary = str(enriched.get("summary") or enriched.get("content") or "")
    if metadata_only and len(raw_summary) > 320:
        raw_summary = raw_summary[:317].rstrip() + "..."
        enriched["summary"] = raw_summary

    url = str(enriched.get("url") or enriched.get("source_url") or "")
    fingerprint = compute_story_fingerprint(title, url=url)
    # Reposts of the same story share the exact same independence_group so they count once
    independence_group = f"story:{fingerprint}"
    taxonomy_category = str(
        enriched.get("taxonomy_category")
        or classify_asi_taxonomy(title, raw_summary, src)
    )
    if taxonomy_category not in ASI_TAXONOMY_CATEGORIES:
        taxonomy_category = classify_asi_taxonomy(title, raw_summary, src)

    source_facts = {
        "title": title,
        "url": url,
        "published_at": enriched.get("published_at"),
        "source": src,
        "attribution": attribution,
        "evidence_type": evidence_type,
        "metadata_only": metadata_only,
    }
    model_assessed = dict(enriched.get("model_assessed") or {}) if isinstance(enriched.get("model_assessed"), dict) else {}
    model_assessed.setdefault("why_it_matters", None)
    model_assessed.setdefault("novelty", None)
    model_assessed.setdefault("impact", None)
    model_assessed.setdefault("time_horizon", None)

    enriched["source_credibility"] = round(float(credibility), 4)
    enriched["independence_group"] = independence_group
    enriched["story_fingerprint"] = fingerprint
    enriched["evidence_type"] = evidence_type
    enriched["attribution"] = attribution
    enriched["taxonomy_category"] = taxonomy_category
    enriched["source_facts"] = source_facts
    enriched["model_assessed"] = model_assessed

    meta = dict(enriched.get("metadata") or {}) if isinstance(enriched.get("metadata"), dict) else {}
    meta.update({
        "source_credibility": enriched["source_credibility"],
        "independence_group": independence_group,
        "story_fingerprint": fingerprint,
        "evidence_type": evidence_type,
        "attribution": attribution,
        "metadata_only": metadata_only,
        "taxonomy_category": taxonomy_category,
        "source_facts": source_facts,
        "model_assessed": model_assessed,
    })
    enriched["metadata"] = meta
    return enriched


def to_raw_item(tagged: dict[str, Any]):
    """Convert a credibility-tagged signal dict into a RawCollectedItem."""
    from signal_intelligence.scraper import RawCollectedItem

    meta = dict(tagged.get("metadata") or {})
    if tagged.get("signal_type"):
        meta.setdefault("signal_type", tagged["signal_type"])
    return RawCollectedItem(
        source=str(tagged.get("source") or "external_source"),
        uri=str(tagged.get("url") or tagged.get("uri") or ""),
        title=str(tagged.get("title") or ""),
        content=str(tagged.get("summary") or tagged.get("content") or ""),
        published_at=tagged.get("published_at"),
        metadata=meta,
    )


def count_corroboration_by_group(signals: Sequence[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Count independent corroborating sources per story independence_group (reposts count once)."""
    groups: dict[str, dict[str, Any]] = {}
    for sig in signals:
        meta = sig.get("metadata") if isinstance(sig.get("metadata"), dict) else {}
        group_id = str(
            sig.get("independence_group")
            or meta.get("independence_group")
            or f"story:{compute_story_fingerprint(str(sig.get('title') or ''))}"
        )
        src = str(sig.get("source_name") or sig.get("source") or "unknown").lower()
        ev_type = str(sig.get("evidence_type") or meta.get("evidence_type") or "commentary")
        entry = groups.setdefault(
            group_id,
            {"independence_group": group_id, "sources": set(), "raw_mentions": 0, "has_non_repost": False},
        )
        entry["raw_mentions"] += 1
        if ev_type != "repost":
            entry["sources"].add(src)
            entry["has_non_repost"] = True

    out: dict[str, dict[str, Any]] = {}
    for gid, info in groups.items():
        ind_count = len(info["sources"]) if info["has_non_repost"] else 1
        out[gid] = {
            "independence_group": gid,
            "independent_source_count": ind_count,
            "raw_mentions": info["raw_mentions"],
            "corroborated": ind_count >= 2,
            "sources": sorted(info["sources"]),
        }
    return out


def coverage_report_by_source(signals: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Produce a per-source coverage report with attribution, unique stories, and corroboration."""
    corrob = count_corroboration_by_group(signals)
    by_src: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for sig in signals:
        src = str(sig.get("source_name") or sig.get("source") or "unknown").lower()
        by_src[src].append(sig)

    registry = SourceRegistry()
    rows: list[dict[str, Any]] = []
    for src, items in sorted(by_src.items()):
        groups = set()
        corroborated_groups = set()
        for it in items:
            meta = it.get("metadata") if isinstance(it.get("metadata"), dict) else {}
            gid = str(
                it.get("independence_group")
                or meta.get("independence_group")
                or f"story:{compute_story_fingerprint(str(it.get('title') or ''))}"
            )
            groups.add(gid)
            if corrob.get(gid, {}).get("corroborated"):
                corroborated_groups.add(gid)
        reg = registry.get(src)
        rows.append({
            "source": src,
            "access_class": reg.access_class if reg else "LEGACY",
            "attribution": reg.attribution if reg else src,
            "total_signals": len(items),
            "unique_groups": len(groups),
            "corroborated_groups": len(corroborated_groups),
        })
    return rows
