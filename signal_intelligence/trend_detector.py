"""
OASIOS — Signal Trend Detector
============================================================
Identifies recurring topics, emerging themes, and classification/source
concentration trends across signal batches.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Iterable, Optional, Sequence

from core.config_manager import ConfigManager

_WORD_RE = re.compile(r"[a-z][a-z0-9_]{2,}")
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
    }
)


@dataclass(frozen=True)
class DetectedTrend:
    """Represents a recurring topic or category trend across signals."""

    topic: str
    signal_count: int
    share: float
    mean_relevance: float
    classifications: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic": self.topic,
            "signal_count": self.signal_count,
            "share": self.share,
            "mean_relevance": self.mean_relevance,
            "classifications": list(self.classifications),
        }


class TrendDetector:
    """Detects recurring thematic trends across weak signal collections."""

    def __init__(
        self,
        config: Optional[ConfigManager] = None,
        min_occurrences: Optional[int] = None,
    ) -> None:
        self.config = config if config is not None else ConfigManager()
        configured_min = (
            min_occurrences
            if min_occurrences is not None
            else int(self.config.get("signals.trend_min_occurrences", 2))
        )
        if configured_min < 1:
            raise ValueError("min_occurrences must be at least 1.")
        self.min_occurrences = configured_min

    def detect_trends(
        self,
        signals: Iterable[dict[str, Any]],
        max_trends: int = 10,
        min_occurrences: Optional[int] = None,
    ) -> list[DetectedTrend]:
        """Identify recurring terms/topics across signals ranked by count and relevance."""
        items: Sequence[dict[str, Any]] = list(signals)
        total = len(items)
        if total == 0:
            return []

        threshold = (
            self.min_occurrences
            if min_occurrences is None
            else max(1, int(min_occurrences))
        )

        # Count unique signals containing each term
        term_signal_indices: dict[str, list[int]] = {}
        for idx, sig in enumerate(items):
            text = f"{sig.get('title') or ''} {sig.get('content') or ''}".lower()
            unique_terms = {
                tok for tok in _WORD_RE.findall(text) if tok not in _STOPWORDS
            }
            for term in unique_terms:
                term_signal_indices.setdefault(term, []).append(idx)

        trends: list[DetectedTrend] = []
        for term, indices in term_signal_indices.items():
            count = len(indices)
            if count < threshold:
                continue

            rel_values: list[float] = []
            cats: Counter[str] = Counter()
            for i in indices:
                sig = items[i]
                cls_label = str(sig.get("classification") or "unclassified").strip()
                cats[cls_label] += 1
                raw_score = sig.get("relevance_score")
                if raw_score is not None:
                    try:
                        rel_values.append(float(raw_score))
                    except (TypeError, ValueError):
                        pass

            mean_rel = (
                round(sum(rel_values) / len(rel_values), 4) if rel_values else 0.0
            )
            share = round(count / total, 4)
            trends.append(
                DetectedTrend(
                    topic=term,
                    signal_count=count,
                    share=share,
                    mean_relevance=mean_rel,
                    classifications=tuple(k for k, _ in cats.most_common()),
                )
            )

        trends.sort(key=lambda t: (-t.signal_count, -t.mean_relevance, t.topic))
        return trends[: max(0, max_trends)]
