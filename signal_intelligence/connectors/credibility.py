"""Source credibility, independence grouping, and story-dedup tagging for weak signals."""

from __future__ import annotations

import hashlib
import re
from typing import Any
from urllib.parse import urlparse

_SOURCE_CREDIBILITY: dict[str, float] = {
    "openalex": 0.92,
    "arxiv": 0.90,
    "federal_register": 0.95,
    "sec_edgar": 0.94,
    "epoch_ai": 0.92,
    "metaculus": 0.82,
    "manifold": 0.74,
    "wikipedia_pageviews": 0.72,
    "github": 0.78,
    "huggingface": 0.80,
    "tech_feed": 0.76,
    "policy_feed": 0.85,
}

_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]+")
_WS_RE = re.compile(r"\s+")


def compute_story_fingerprint(title: str, url: str = "") -> str:
    """Compute a normalized story fingerprint to detect cross-source reposts."""
    norm_title = _WS_RE.sub(" ", _NON_ALNUM_RE.sub(" ", (title or "").lower())).strip()
    tokens = [t for t in norm_title.split() if len(t) > 2][:10]
    canonical = " ".join(tokens)
    if not canonical and url:
        canonical = urlparse(url).path.lower()
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def tag_signal_credibility(item: dict[str, Any], source_name: Optional[str] = None) -> dict[str, Any]:
    """Attach source_credibility, independence_group, and story_fingerprint to a signal dict."""
    enriched = dict(item)
    src = str(source_name or enriched.get("source") or enriched.get("source_name") or "unknown").lower()
    credibility = _SOURCE_CREDIBILITY.get(src, 0.70)
    url = str(enriched.get("url") or enriched.get("source_url") or "")
    host = urlparse(url).netloc.lower() if url else src
    fingerprint = compute_story_fingerprint(str(enriched.get("title") or ""), url=url)

    enriched["source_credibility"] = round(float(credibility), 4)
    enriched["independence_group"] = f"{host}:{fingerprint[:8]}"
    enriched["story_fingerprint"] = fingerprint

    meta = dict(enriched.get("metadata") or {}) if isinstance(enriched.get("metadata"), dict) else {}
    meta["source_credibility"] = enriched["source_credibility"]
    meta["independence_group"] = enriched["independence_group"]
    meta["story_fingerprint"] = fingerprint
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
