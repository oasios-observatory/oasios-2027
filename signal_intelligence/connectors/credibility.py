"""Source credibility, 15-category ASI taxonomy, corroboration, and fact/assessment separation."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from typing import Any, Optional, Sequence
from urllib.parse import urlparse

from signal_intelligence.connectors.source_registry import (
    SourceRegistry,
    SourceRegistryEntry,
)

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
    "capability_scaling": (
        "frontier",
        "scaling",
        "reasoning",
        "general intelligence",
        "agi",
        "superintelligence",
    ),
    "algorithmic_efficiency": (
        "algorithm",
        "efficiency",
        "sample",
        "distillation",
        "architecture",
    ),
    "compute_and_hardware": (
        "compute",
        "flop",
        "gpu",
        "tpu",
        "chip",
        "semiconductor",
        "cluster",
    ),
    "ai_autonomy_and_agency": (
        "autonomy",
        "autonomous",
        "agent",
        "agentic",
        "tool use",
        "self-improvement",
    ),
    "alignment_and_safety": ("alignment", "safety", "corrigible", "value", "rlhf"),
    "interpretability_and_control": (
        "interpretability",
        "mechanistic",
        "control",
        "probe",
        "circuit",
    ),
    "deception_and_oversight": (
        "deception",
        "oversight",
        "scheming",
        "sandbagging",
        "evaluation",
        "eval",
    ),
    "governance_and_policy": (
        "governance",
        "policy",
        "regulation",
        "treaty",
        "nist",
        "federal register",
        "eur-lex",
        "congress",
    ),
    "geopolitics_and_security": (
        "geopolitic",
        "security",
        "aisi",
        "defense",
        "export control",
        "national",
    ),
    "economic_and_labor": (
        "economic",
        "labor",
        "sec ",
        "edgar",
        "10-k",
        "productivity",
        "automation",
        "market",
    ),
    "open_source_and_proliferation": (
        "open source",
        "open-weight",
        "weights",
        "proliferation",
        "github",
    ),
    "energy_and_infrastructure": (
        "energy",
        "power",
        "grid",
        "electricity",
        "eia",
        "iea",
        "datacenter",
        "mineral",
        "usgs",
    ),
    "bio_and_cyber_risk": ("bio", "cyber", "vulnerability", "cbrn", "exploit"),
    "public_attention_and_trust": (
        "wikipedia",
        "pageviews",
        "attention",
        "trust",
        "public",
        "gdelt",
        "media",
    ),
    "forecasting_and_timelines": (
        "forecast",
        "timeline",
        "prediction",
        "horizon",
        "epoch",
        "ai index",
    ),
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
    """Classify a signal against the 15-category ASI taxonomy, returning 'unclassified' when no keywords match."""
    blob = f"{title} {content} {source_name}".lower()
    best_cat = "unclassified"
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
    src = str(
        source_name
        or enriched.get("source")
        or enriched.get("source_name")
        or "unknown"
    ).lower()
    entry = registry_entry or SourceRegistry().get(src)

    credibility = (
        entry.credibility_score
        if entry is not None
        else _SOURCE_CREDIBILITY.get(src, 0.70)
    )
    evidence_type = str(
        enriched.get("evidence_type")
        or (entry.evidence_type if entry is not None else "commentary")
    )
    attribution = str(
        enriched.get("attribution") or (entry.attribution if entry is not None else src)
    )
    metadata_only = bool(entry is not None and not entry.full_text_allowed)

    title = str(enriched.get("title") or "")
    raw_summary = str(enriched.get("summary") or enriched.get("content") or "")
    if metadata_only and len(raw_summary) > 320:
        raw_summary = raw_summary[:317].rstrip() + "..."
        enriched["summary"] = raw_summary

    url = str(enriched.get("url") or enriched.get("source_url") or "")
    fingerprint = compute_story_fingerprint(title, url=url)
    # Distinct sources get distinct independence_groups unless explicitly tagged as repost
    independence_group = (
        f"story:{fingerprint}" if evidence_type == "repost" else f"{src}:{fingerprint}"
    )
    valid_taxonomy = set(ASI_TAXONOMY_CATEGORIES) | {"unclassified"}
    taxonomy_category = str(
        enriched.get("taxonomy_category")
        or classify_asi_taxonomy(title, raw_summary, src)
    )
    if taxonomy_category not in valid_taxonomy:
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
    model_assessed = (
        dict(enriched.get("model_assessed") or {})
        if isinstance(enriched.get("model_assessed"), dict)
        else {}
    )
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

    meta = (
        dict(enriched.get("metadata") or {})
        if isinstance(enriched.get("metadata"), dict)
        else {}
    )
    meta.update(
        {
            "source_credibility": enriched["source_credibility"],
            "independence_group": independence_group,
            "story_fingerprint": fingerprint,
            "evidence_type": evidence_type,
            "attribution": attribution,
            "metadata_only": metadata_only,
            "taxonomy_category": taxonomy_category,
            "source_facts": source_facts,
            "model_assessed": model_assessed,
        }
    )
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


_DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:a-z0-9]+", re.IGNORECASE)
_ARXIV_RE = re.compile(r"(?:arxiv[:\s/]+)?(\d{4}\.\d{4,5}(?:v\d+)?)", re.IGNORECASE)
_TITLE_STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "from",
        "this",
        "into",
        "about",
        "new",
        "repo",
        "github",
        "paper",
        "arxiv",
        "news",
        "blog",
        "post",
        "update",
        "implementation",
        "official",
        "introducing",
        "announcing",
        "on",
        "of",
        "in",
        "to",
        "a",
        "an",
    }
)


def _normalize_url(raw_url: str) -> str:
    if not raw_url:
        return ""
    parsed = urlparse(str(raw_url).strip())
    host = parsed.netloc.lower().lstrip("www.")
    path = parsed.path.rstrip("/").lower()
    if not host and not path:
        return ""
    return f"{host}{path}"


def _extract_identifiers(sig: dict[str, Any]) -> set[str]:
    ids: set[str] = set()
    meta = sig.get("metadata") if isinstance(sig.get("metadata"), dict) else {}
    blob = " ".join(
        str(x or "")
        for x in (
            sig.get("title"),
            sig.get("content"),
            sig.get("summary"),
            sig.get("source_url"),
            sig.get("url"),
            sig.get("uri"),
            meta.get("source_uri"),
            meta.get("doi"),
            meta.get("arxiv_id"),
        )
    )
    for m in _DOI_RE.findall(blob):
        ids.add(f"doi:{m.lower().rstrip('.')}")
    for m in _ARXIV_RE.findall(blob):
        base_id = re.sub(r"v\d+$", "", m.lower())
        ids.add(f"arxiv:{base_id}")
    norm_u = _normalize_url(
        str(sig.get("source_url") or sig.get("url") or sig.get("uri") or "")
    )
    if norm_u:
        ids.add(f"url:{norm_u}")
    return ids


def _title_tokens(title: str) -> set[str]:
    cleaned = _NON_ALNUM_RE.sub(" ", (title or "").lower())
    return {t for t in cleaned.split() if len(t) > 2 and t not in _TITLE_STOPWORDS}


def _trigram_cosine(a: str, b: str) -> float:
    sa = " " + _WS_RE.sub(" ", _NON_ALNUM_RE.sub(" ", (a or "").lower())).strip() + " "
    sb = " " + _WS_RE.sub(" ", _NON_ALNUM_RE.sub(" ", (b or "").lower())).strip() + " "
    if len(sa) < 4 or len(sb) < 4:
        return 0.0
    ga = {sa[i : i + 3] for i in range(len(sa) - 2)}
    gb = {sb[i : i + 3] for i in range(len(sb) - 2)}
    if not ga or not gb:
        return 0.0
    return len(ga & gb) / ((len(ga) * len(gb)) ** 0.5)


def _stories_match_reason_and_score(
    sig_a: dict[str, Any],
    sig_b: dict[str, Any],
    *,
    sim_threshold: float = 0.55,
) -> Optional[tuple[str, float]]:
    ids_a = _extract_identifiers(sig_a)
    ids_b = _extract_identifiers(sig_b)
    shared = sorted(ids_a & ids_b)
    if shared:
        kind = shared[0].split(":", 1)[0]
        return f"shared_{kind} ({shared[0]})", 1.0
    ta = _title_tokens(str(sig_a.get("title") or ""))
    tb = _title_tokens(str(sig_b.get("title") or ""))
    if ta and tb:
        jacc = len(ta & tb) / len(ta | tb)
        if jacc >= sim_threshold:
            return f"title_jaccard ({jacc:.2f})", round(float(jacc), 4)
    cos = _trigram_cosine(str(sig_a.get("title") or ""), str(sig_b.get("title") or ""))
    if cos >= max(0.68, sim_threshold):
        return f"trigram_cosine ({cos:.2f})", round(float(cos), 4)
    return None


def _stories_match_reason(
    sig_a: dict[str, Any], sig_b: dict[str, Any], *, sim_threshold: float = 0.55
) -> Optional[str]:
    res = _stories_match_reason_and_score(sig_a, sig_b, sim_threshold=sim_threshold)
    return res[0] if res is not None else None


def _stories_match(
    sig_a: dict[str, Any], sig_b: dict[str, Any], *, sim_threshold: float = 0.55
) -> bool:
    return (
        _stories_match_reason_and_score(sig_a, sig_b, sim_threshold=sim_threshold)
        is not None
    )


def count_corroboration_by_group(
    signals: Sequence[dict[str, Any]],
    *,
    similarity_threshold: float = 0.55,
) -> dict[str, dict[str, Any]]:
    """Group near-duplicate stories via pairwise complete-linkage (no transitive chaining) with partner reasons & scores."""
    items = [dict(s) for s in signals]
    n = len(items)
    pair_matches: dict[tuple[int, int], tuple[str, float]] = {}

    for i in range(n):
        for j in range(i + 1, n):
            matched = _stories_match_reason_and_score(
                items[i], items[j], sim_threshold=similarity_threshold
            )
            if matched is not None:
                pair_matches[(i, j)] = matched
                pair_matches[(j, i)] = matched

    # Anchor grouping (no transitive chaining): j joins group g iff j matches g's anchor (members[0]).
    groups: list[list[int]] = []
    for j in range(n):
        best_g_idx: Optional[int] = None
        best_score = -1.0
        for g_idx, members in enumerate(groups):
            anchor = members[0]
            if (anchor, j) in pair_matches:
                score = pair_matches[(anchor, j)][1]
                if score > best_score:
                    best_score = score
                    best_g_idx = g_idx
        if best_g_idx is not None:
            groups[best_g_idx].append(j)
        else:
            groups.append([j])

    out: dict[str, dict[str, Any]] = {}
    for idxs in groups:
        cluster = [items[i] for i in idxs]
        rep = cluster[0]
        rep_meta = rep.get("metadata") if isinstance(rep.get("metadata"), dict) else {}
        group_id = str(
            rep.get("independence_group")
            or rep_meta.get("independence_group")
            or f"story:{compute_story_fingerprint(str(rep.get('title') or ''))}"
        )
        ind_groups: set[str] = set()
        sources: set[str] = set()
        raw_mentions = 0
        has_non_repost = False
        members_info: list[dict[str, Any]] = []
        for idx in idxs:
            sig = items[idx]
            raw_mentions += 1
            meta = sig.get("metadata") if isinstance(sig.get("metadata"), dict) else {}
            src = str(sig.get("source_name") or sig.get("source") or "unknown").lower()
            ev_type = str(
                sig.get("evidence_type") or meta.get("evidence_type") or "commentary"
            ).lower()
            sig_ind = str(
                sig.get("independence_group")
                or meta.get("independence_group")
                or f"src:{src}"
            )
            if ev_type != "repost":
                ind_groups.add(sig_ind)
                sources.add(src)
                has_non_repost = True
            matched_with = [
                {
                    "id": str(items[other].get("id") or ""),
                    "source": str(
                        items[other].get("source_name")
                        or items[other].get("source")
                        or "unknown"
                    ).lower(),
                    "title": str(items[other].get("title") or ""),
                    "match_reason": pair_matches[(idx, other)][0],
                    "score": pair_matches[(idx, other)][1],
                }
                for other in idxs
                if other != idx and (idx, other) in pair_matches
            ]
            members_info.append(
                {
                    "id": str(sig.get("id") or ""),
                    "source": src,
                    "title": str(sig.get("title") or ""),
                    "evidence_type": ev_type,
                    "partners": matched_with,
                }
            )

        ind_count = len(ind_groups) if has_non_repost else 1
        distinct_src_count = len(sources) if has_non_repost else 0
        is_corroborated = ind_count >= 2 and distinct_src_count >= 2
        is_same_source_dup = raw_mentions >= 2 and distinct_src_count < 2
        out[group_id] = {
            "independence_group": group_id,
            "independent_source_count": ind_count,
            "distinct_source_count": distinct_src_count,
            "raw_mentions": raw_mentions,
            "corroborated": is_corroborated,
            "is_same_source_duplicate": is_same_source_dup,
            "sources": sorted(sources),
            "titles": [str(s.get("title") or "") for s in cluster],
            "members": members_info,
        }
    return out


def coverage_report_by_source(
    signals: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Produce a per-source coverage report with attribution, unique stories, and corroboration."""
    corrob = count_corroboration_by_group(signals)
    title_to_corrob: dict[str, bool] = {}
    for info in corrob.values():
        for t in info.get("titles", []):
            title_to_corrob[t] = bool(info.get("corroborated"))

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
            if title_to_corrob.get(str(it.get("title") or ""), False):
                corroborated_groups.add(gid)
        reg = registry.get(src)
        rows.append(
            {
                "source": src,
                "access_class": reg.access_class if reg else "CONDITIONAL",
                "attribution": reg.attribution if reg else src,
                "total_signals": len(items),
                "unique_groups": len(groups),
                "corroborated_groups": len(corroborated_groups),
            }
        )
    return rows
