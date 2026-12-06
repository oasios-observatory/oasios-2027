"""
OASIOS — Signal Analyzer
============================================================
Summarizes distributions, source coverage, relevance statistics,
and top recurring terms across weak signal collections.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Iterable, Optional, Sequence

from core.config_manager import ConfigManager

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
    }
)


@dataclass(frozen=True)
class SignalAnalysisSummary:
    """Aggregated analytical summary over a collection of signals."""

    total_signals: int
    by_classification: dict[str, int]
    by_source: dict[str, int]
    by_signal_type: dict[str, int]
    mean_relevance: float
    max_relevance: float
    top_terms: tuple[tuple[str, int], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_signals": self.total_signals,
            "by_classification": dict(self.by_classification),
            "by_source": dict(self.by_source),
            "by_signal_type": dict(self.by_signal_type),
            "mean_relevance": self.mean_relevance,
            "max_relevance": self.max_relevance,
            "top_terms": [[term, count] for term, count in self.top_terms],
        }


class SignalAnalyzer:
    """Computes deterministic statistical summaries over signal records."""

    def __init__(self, config: Optional[ConfigManager] = None) -> None:
        self.config = config if config is not None else ConfigManager()

    def analyze(
        self,
        signals: Iterable[dict[str, Any]],
        top_k_terms: int = 10,
    ) -> SignalAnalysisSummary:
        """Analyze a sequence or iterable of signal dictionaries."""
        items: Sequence[dict[str, Any]] = list(signals)
        total = len(items)
        if total == 0:
            return SignalAnalysisSummary(
                total_signals=0,
                by_classification={},
                by_source={},
                by_signal_type={},
                mean_relevance=0.0,
                max_relevance=0.0,
                top_terms=(),
            )

        by_class: Counter[str] = Counter()
        by_source: Counter[str] = Counter()
        by_type: Counter[str] = Counter()
        term_counts: Counter[str] = Counter()
        scores: list[float] = []

        for sig in items:
            cls_label = str(sig.get("classification") or "unclassified").strip()
            src_label = str(sig.get("source") or "unknown").strip()
            type_label = str(sig.get("signal_type") or "weak_signal").strip()

            by_class[cls_label] += 1
            by_source[src_label] += 1
            by_type[type_label] += 1

            raw_score = sig.get("relevance_score")
            if raw_score is not None:
                try:
                    scores.append(float(raw_score))
                except (TypeError, ValueError):
                    pass

            text = f"{sig.get('title') or ''} {sig.get('content') or ''}".lower()
            for tok in _TERM_RE.findall(text):
                if tok not in _STOPWORDS:
                    term_counts[tok] += 1

        mean_rel = round(sum(scores) / len(scores), 4) if scores else 0.0
        max_rel = round(max(scores), 4) if scores else 0.0
        top_terms = tuple(term_counts.most_common(max(0, top_k_terms)))

        return SignalAnalysisSummary(
            total_signals=total,
            by_classification=dict(sorted(by_class.items())),
            by_source=dict(sorted(by_source.items())),
            by_signal_type=dict(sorted(by_type.items())),
            mean_relevance=mean_rel,
            max_relevance=max_rel,
            top_terms=top_terms,
        )
