"""
OASIOS — Near-Duplicate Signal Detector
============================================================
Detects near-duplicate signals using token/n-gram similarity metrics.
Distinct from SignalRepository's exact SHA-256 content-hash deduplication.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable, Optional, Sequence

from core.config_manager import ConfigManager

_TOKEN_RE = re.compile(r"[a-z0-9_]+")

_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "has",
        "he",
        "in",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "that",
        "the",
        "to",
        "was",
        "were",
        "will",
        "with",
    }
)


@dataclass(frozen=True)
class DuplicateMatch:
    """Represents a near-duplicate match against an existing or prior signal."""

    candidate_index: int
    matched_index: int
    similarity: float
    matched_title: str
    matched_id: Optional[str] = None


class NearDuplicateDetector:
    """Detects near-duplicate signals via normalized token Jaccard and bigram overlap."""

    def __init__(
        self,
        similarity_threshold: Optional[float] = None,
        config: Optional[ConfigManager] = None,
    ) -> None:
        self.config = config if config is not None else ConfigManager()
        if similarity_threshold is not None:
            threshold = float(similarity_threshold)
        else:
            threshold = float(self.config.get("signals.near_duplicate_threshold", 0.80))
        if not 0.0 <= threshold <= 1.0:
            raise ValueError("similarity_threshold must be between 0.0 and 1.0.")
        self.similarity_threshold = threshold

    @staticmethod
    def tokenize(text: str) -> list[str]:
        """Extract normalized content tokens excluding common stopwords."""
        if not isinstance(text, str) or not text.strip():
            return []
        tokens = _TOKEN_RE.findall(text.lower())
        filtered = [tok for tok in tokens if tok not in _STOPWORDS]
        return filtered if filtered else tokens

    @staticmethod
    def _bigrams(tokens: Sequence[str]) -> set[tuple[str, str]]:
        if len(tokens) < 2:
            return set()
        return {(tokens[i], tokens[i + 1]) for i in range(len(tokens) - 1)}

    @classmethod
    def _signal_text(cls, signal: dict[str, Any]) -> str:
        title = str(signal.get("title") or "").strip()
        content = str(signal.get("content") or "").strip()
        return f"{title}. {content}".strip(". ")

    @classmethod
    def compute_similarity(
        cls,
        signal_a: dict[str, Any],
        signal_b: dict[str, Any],
    ) -> float:
        """Compute bounded [0.0, 1.0] similarity between two signal records."""
        tokens_a = cls.tokenize(cls._signal_text(signal_a))
        tokens_b = cls.tokenize(cls._signal_text(signal_b))
        if not tokens_a or not tokens_b:
            return 0.0

        set_a = set(tokens_a)
        set_b = set(tokens_b)
        union = set_a | set_b
        token_jaccard = (len(set_a & set_b) / len(union)) if union else 0.0

        bg_a = cls._bigrams(tokens_a)
        bg_b = cls._bigrams(tokens_b)
        if bg_a and bg_b:
            bg_union = bg_a | bg_b
            bigram_jaccard = (len(bg_a & bg_b) / len(bg_union)) if bg_union else 0.0
            score = 0.65 * token_jaccard + 0.35 * bigram_jaccard
        else:
            score = token_jaccard

        return round(max(0.0, min(1.0, score)), 6)

    def find_match(
        self,
        candidate: dict[str, Any],
        existing_signals: Sequence[dict[str, Any]],
        candidate_index: int = 0,
        threshold: Optional[float] = None,
    ) -> Optional[DuplicateMatch]:
        """Return the highest-scoring near-duplicate match above threshold, if any."""
        active_threshold = (
            self.similarity_threshold if threshold is None else float(threshold)
        )
        best_match: Optional[DuplicateMatch] = None
        best_sim = -1.0

        for idx, existing in enumerate(existing_signals):
            sim = self.compute_similarity(candidate, existing)
            if sim >= active_threshold and sim > best_sim:
                best_sim = sim
                best_match = DuplicateMatch(
                    candidate_index=candidate_index,
                    matched_index=idx,
                    similarity=sim,
                    matched_title=str(existing.get("title") or ""),
                    matched_id=existing.get("id"),
                )

        return best_match

    def filter_duplicates(
        self,
        candidates: Iterable[dict[str, Any]],
        reference_signals: Optional[Sequence[dict[str, Any]]] = None,
        threshold: Optional[float] = None,
    ) -> tuple[list[dict[str, Any]], list[DuplicateMatch]]:
        """Partition candidates into unique signals and detected near-duplicates."""
        corpus: list[dict[str, Any]] = list(reference_signals or [])
        unique: list[dict[str, Any]] = []
        matches: list[DuplicateMatch] = []

        for idx, cand in enumerate(candidates):
            match = self.find_match(
                candidate=cand,
                existing_signals=corpus,
                candidate_index=idx,
                threshold=threshold,
            )
            if match is not None:
                matches.append(match)
            else:
                unique.append(cand)
                corpus.append(cand)

        return unique, matches
