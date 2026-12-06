"""OASIOS — Weak-Signal Analytics (Bursts, Emergence Scoring, Topics, S-Curve)."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from typing import Any, Iterable, Sequence

from signal_intelligence.connectors.credibility import (
    compute_story_fingerprint,
    tag_signal_credibility,
)

_TERM_RE = re.compile(r"[a-z][a-z0-9_]{2,}")
_STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "from",
        "this",
        "into",
        "over",
        "under",
        "are",
        "were",
        "has",
        "have",
        "been",
        "will",
        "its",
        "their",
        "about",
        "more",
        "than",
        "between",
        "through",
        "model",
        "models",
        "system",
        "systems",
        "new",
        "report",
        "using",
    }
)


def _extract_tokens(sig: dict[str, Any]) -> list[str]:
    text = f"{sig.get('title') or ''} {sig.get('content') or sig.get('summary') or ''}".lower()
    return [t for t in _TERM_RE.findall(text) if t not in _STOPWORDS]


def detect_bursts(
    signals: Sequence[dict[str, Any]], *, top_k: int = 10
) -> list[dict[str, Any]]:
    """Detect bursty terms by comparing recent half-corpus frequency vs earlier half-corpus."""
    n = len(signals)
    if n == 0:
        return []
    ordered = sorted(
        signals,
        key=lambda s: str(s.get("collected_at") or s.get("published_at") or ""),
    )
    split = max(1, n // 2)
    early = ordered[:split]
    recent = ordered[split:] if split < n else ordered

    c_early: Counter[str] = Counter()
    c_recent: Counter[str] = Counter()
    for sig in early:
        c_early.update(set(_extract_tokens(sig)))
    for sig in recent:
        c_recent.update(set(_extract_tokens(sig)))

    bursts: list[dict[str, Any]] = []
    for term in set(c_recent.keys()):
        r_rate = c_recent[term] / max(1, len(recent))
        e_rate = c_early[term] / max(1, len(early))
        growth = round((r_rate + 0.05) / (e_rate + 0.05), 4)
        burst_score = round(min(1.0, math.log1p(max(0.0, growth - 1.0)) / 1.5), 4)
        bursts.append(
            {
                "term": term,
                "early_count": c_early[term],
                "recent_count": c_recent[term],
                "growth_ratio": growth,
                "burst_score": burst_score,
            }
        )
    bursts.sort(key=lambda b: (b["burst_score"], b["recent_count"]), reverse=True)
    return bursts[:top_k]


def fit_scurve(cumulative_counts: Sequence[float]) -> dict[str, Any]:
    """Fit a logistic S-curve L / (1 + exp(-k*(t - t0))) to cumulative counts."""
    y = [float(v) for v in cumulative_counts]
    n = len(y)
    if n < 3 or max(y) <= 0:
        return {
            "L": float(y[-1]) if y else 0.0,
            "k": 0.0,
            "t0": 0.0,
            "r2": 0.0,
            "stage": "embryonic",
        }

    y_max = max(y)
    best_sse = float("inf")
    best_params = (y_max, 0.5, n / 2.0)

    for l_mult in (1.05, 1.25, 1.6, 2.2):
        L = y_max * l_mult
        for k in (0.2, 0.4, 0.7, 1.0, 1.5):
            for t0_frac in (0.2, 0.4, 0.5, 0.6, 0.8, 1.0):
                t0 = t0_frac * (n - 1)
                sse = 0.0
                for t, actual in enumerate(y):
                    pred = L / (1.0 + math.exp(-k * (t - t0)))
                    sse += (actual - pred) ** 2
                if sse < best_sse:
                    best_sse = sse
                    best_params = (L, k, t0)

    L, k, t0 = best_params
    mean_y = sum(y) / n
    sst = sum((v - mean_y) ** 2 for v in y)
    r2 = round(max(0.0, 1.0 - (best_sse / sst)), 4) if sst > 1e-9 else 1.0
    rel_pos = (n - 1) - t0
    if y_max < 3:
        stage = "embryonic"
    elif rel_pos < -0.25 * n:
        stage = "emerging"
    elif rel_pos <= 0.25 * n:
        stage = "accelerating"
    else:
        stage = "saturating"

    return {
        "L": round(L, 3),
        "k": round(k, 3),
        "t0": round(t0, 3),
        "r2": r2,
        "stage": stage,
    }


def extract_topics(
    signals: Sequence[dict[str, Any]], *, max_topics: int = 8
) -> list[dict[str, Any]]:
    """Cluster signals into ranked emerging topics by dominant classification and keyword hubs."""
    if not signals:
        return []
    by_cls: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for sig in signals:
        cls_name = str(sig.get("classification") or "general").strip()
        by_cls[cls_name].append(sig)

    burst_map = {b["term"]: b["burst_score"] for b in detect_bursts(signals, top_k=50)}
    topics: list[dict[str, Any]] = []
    for cls_name, group in sorted(by_cls.items()):
        term_counts: Counter[str] = Counter()
        sources: set[str] = set()
        cred_vals: list[float] = []
        rel_vals: list[float] = []
        fingerprints: set[str] = set()

        for sig in group:
            term_counts.update(set(_extract_tokens(sig)))
            sources.add(str(sig.get("source_name") or sig.get("source") or "unknown"))
            enriched = tag_signal_credibility(sig)
            cred_vals.append(float(enriched["source_credibility"]))
            rel_vals.append(float(sig.get("relevance_score") or 0.5))
            fingerprints.add(compute_story_fingerprint(str(sig.get("title") or "")))

        top_terms = [t for t, _ in term_counts.most_common(5)]
        growth = round(
            sum(burst_map.get(t, 0.2) for t in top_terms) / max(1, len(top_terms)), 4
        )
        diversity = round(min(1.0, len(sources) / 4.0), 4)
        novelty = round(len(fingerprints) / max(1, len(group)), 4)
        credibility = round(sum(cred_vals) / max(1, len(cred_vals)), 4)
        mean_rel = round(sum(rel_vals) / max(1, len(rel_vals)), 4)
        emergence = round(
            0.30 * novelty + 0.25 * growth + 0.20 * diversity + 0.25 * credibility,
            4,
        )
        topics.append(
            {
                "topic": cls_name,
                "top_terms": top_terms,
                "signal_count": len(group),
                "unique_stories": len(fingerprints),
                "source_diversity": diversity,
                "novelty": novelty,
                "growth": growth,
                "credibility": credibility,
                "mean_relevance": mean_rel,
                "emergence_score": emergence,
            }
        )

    topics.sort(key=lambda t: (t["emergence_score"], t["signal_count"]), reverse=True)
    return topics[:max_topics]


def analyze_weak_signals(signals: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Compute bursts, ranked topics, S-curve stage, and auditable per-signal strength scores."""
    items = [dict(s) for s in signals]
    if not items:
        return {
            "total_signals": 0,
            "unique_stories": 0,
            "bursts": [],
            "ranked_topics": [],
            "scurve": fit_scurve([]),
            "audited_signals": [],
        }

    bursts = detect_bursts(items)
    burst_map = {b["term"]: b["burst_score"] for b in bursts}
    topics = extract_topics(items)
    topic_div = {t["topic"]: t["source_diversity"] for t in topics}

    # Cumulative counts by index/buckets for S-curve fitting
    bucket_size = max(1, len(items) // 6)
    cum_counts: list[float] = []
    running = 0
    for idx in range(0, len(items), bucket_size):
        running += len(items[idx : idx + bucket_size])
        cum_counts.append(float(running))
    scurve = fit_scurve(cum_counts)

    seen_fps: Counter[str] = Counter()
    for s in items:
        seen_fps[compute_story_fingerprint(str(s.get("title") or ""))] += 1

    audited: list[dict[str, Any]] = []
    for sig in items:
        enriched = tag_signal_credibility(sig)
        fp = enriched["story_fingerprint"]
        novelty = round(1.0 / max(1, seen_fps[fp]), 4)
        tokens = set(_extract_tokens(sig))
        growth = round(
            max((burst_map.get(t, 0.15) for t in tokens), default=0.15),
            4,
        )
        cls_name = str(sig.get("classification") or "general").strip()
        diversity = float(topic_div.get(cls_name, 0.25))
        credibility = float(enriched["source_credibility"])
        strength = round(
            0.30 * novelty + 0.25 * growth + 0.20 * diversity + 0.25 * credibility,
            4,
        )
        audited.append(
            {
                "id": str(sig.get("id") or ""),
                "title": sig.get("title"),
                "source_name": sig.get("source_name") or sig.get("source"),
                "classification": cls_name,
                "story_fingerprint": fp,
                "strength_score": strength,
                "novelty": novelty,
                "growth": growth,
                "source_diversity": diversity,
                "credibility": credibility,
            }
        )

    audited.sort(key=lambda a: a["strength_score"], reverse=True)
    timeline_counts: Counter[str] = Counter()
    for sig in items:
        meta = sig.get("metadata") if isinstance(sig.get("metadata"), dict) else {}
        raw_dt = (
            sig.get("collection_date")
            or sig.get("collected_at")
            or meta.get("collected_at")
            or sig.get("created_at")
            or sig.get("publication_date")
            or sig.get("published_at")
            or ""
        )
        day_str = str(raw_dt).strip()[:10]
        if len(day_str) == 10 and day_str[4] == "-" and day_str[7] == "-":
            timeline_counts[day_str] += 1

    ordered_dates = sorted(timeline_counts.keys())
    if ordered_dates:
        cum_by_date: list[float] = []
        run_sum = 0
        for d in ordered_dates:
            run_sum += timeline_counts[d]
            cum_by_date.append(float(run_sum))
        scurve = fit_scurve(cum_by_date)

    return {
        "total_signals": len(items),
        "unique_stories": len(seen_fps),
        "timeline_counts": dict(sorted(timeline_counts.items())),
        "bursts": bursts,
        "ranked_topics": topics,
        "scurve": scurve,
        "audited_signals": audited,
    }
