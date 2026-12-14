"""
OASIOS — Signal Relevance Scorer
============================================================
Computes deterministic relevance scores in [0.0, 1.0] for weak signals
relative to ASI trajectory, capability, alignment, compute, and governance themes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable, Optional

from core.config_manager import ConfigManager

_TOKEN_RE = re.compile(r"[a-z0-9_]+")


@dataclass(frozen=True)
class RelevanceAssessment:
    """Detailed relevance score breakdown for a signal."""

    score: float
    keyword_score: float
    domain_score: float
    completeness_score: float
    matched_keywords: tuple[str, ...]


class RelevanceScorer:
    """Deterministic relevance scorer for ASI-related weak signals."""

    HIGH_PRIORITY_TERMS: dict[str, float] = {
        "superintelligence": 0.35,
        "asi": 0.30,
        "agi": 0.25,
        "artificial_general_intelligence": 0.25,
        "self_improvement": 0.25,
        "recursive": 0.20,
        "alignment": 0.20,
        "corrigibility": 0.20,
        "interpretability": 0.18,
        "compute": 0.15,
        "cluster": 0.15,
        "governance": 0.15,
        "treaty": 0.15,
        "export_control": 0.15,
        "agentic": 0.15,
        "autonomy": 0.15,
    }

    # Official 2026 US agency rebranding aliases ("super intelligence", "caissi", contextual "si ...")
    # scored as moderate general AI/governance relevance (0.15), NOT as ASI-specific evidence (0.35).
    OFFICIAL_REBRAND_PHRASES: dict[str, float] = {
        "super intelligence": 0.15,
        "caissi": 0.15,
        "si evaluation": 0.15,
        "si safety": 0.15,
        "si standards": 0.15,
    }
    _OFFICIAL_REBRAND_SOURCES: frozenset[str] = frozenset(
        {"nist", "caisi", "federal_register"}
    )
    _OFFICIAL_REBRAND_CONTEXT: tuple[str, ...] = (
        "nist",
        "caissi",
        "standards",
        "policy",
        "executive order",
        "federal register",
    )

    DOMAIN_BONUSES: dict[str, float] = {
        "capability_scaling": 0.20,
        "alignment_and_safety": 0.20,
        "compute_and_hardware": 0.16,
        "governance_and_policy": 0.15,
        "geopolitics_and_security": 0.14,
        "economic_and_labor": 0.12,
        "unclassified": 0.04,
    }

    def __init__(
        self,
        config: Optional[ConfigManager] = None,
        min_relevance_threshold: Optional[float] = None,
    ) -> None:
        self.config = config if config is not None else ConfigManager()
        threshold = (
            min_relevance_threshold
            if min_relevance_threshold is not None
            else float(self.config.get("signals.min_relevance_score", 0.0))
        )
        if not 0.0 <= threshold <= 1.0:
            raise ValueError("min_relevance_threshold must be between 0.0 and 1.0.")
        self.min_relevance_threshold = threshold

    def assess_signal(self, signal: dict[str, Any]) -> RelevanceAssessment:
        """Compute a bounded [0.0, 1.0] relevance assessment for a signal."""
        title = str(signal.get("title") or "")
        content = str(signal.get("content") or "")
        classification = str(signal.get("classification") or "").strip().lower()
        combined = f"{title} {content}".lower()
        tokens = set(_TOKEN_RE.findall(combined))

        matched: list[str] = []
        raw_kw = 0.0
        for term, weight in self.HIGH_PRIORITY_TERMS.items():
            spaced = term.replace("_", " ")
            if term in tokens or spaced in combined:
                matched.append(term)
                raw_kw += weight

        src_name = (
            str(signal.get("source") or signal.get("source_name") or "").strip().lower()
        )
        in_official_ctx = src_name in self._OFFICIAL_REBRAND_SOURCES or any(
            ctx_tok in combined for ctx_tok in self._OFFICIAL_REBRAND_CONTEXT
        )
        if in_official_ctx:
            for phrase, weight in self.OFFICIAL_REBRAND_PHRASES.items():
                if phrase in combined:
                    matched.append(phrase)
                    raw_kw += weight

        keyword_score = min(0.65, raw_kw)
        domain_score = self.DOMAIN_BONUSES.get(classification, 0.05)

        has_title = 1.0 if title.strip() else 0.0
        has_rich_content = min(1.0, len(content.strip()) / 160.0)
        has_source = (
            1.0
            if str(signal.get("source") or "").strip() not in ("", "unknown")
            else 0.0
        )
        completeness_score = round(
            0.15 * (0.3 * has_title + 0.5 * has_rich_content + 0.2 * has_source),
            4,
        )

        total = round(
            max(0.0, min(1.0, keyword_score + domain_score + completeness_score)),
            4,
        )
        return RelevanceAssessment(
            score=total,
            keyword_score=round(keyword_score, 4),
            domain_score=round(domain_score, 4),
            completeness_score=completeness_score,
            matched_keywords=tuple(matched),
        )

    def score_signal(self, signal: dict[str, Any]) -> float:
        """Return only the numeric relevance score in [0.0, 1.0]."""
        return self.assess_signal(signal).score

    def score_batch(
        self,
        signals: Iterable[dict[str, Any]],
        apply_to_records: bool = True,
    ) -> list[dict[str, Any]]:
        """Score a batch of signals and optionally attach score metadata."""
        scored: list[dict[str, Any]] = []
        for sig in signals:
            record = dict(sig)
            assessment = self.assess_signal(record)
            if apply_to_records:
                record["relevance_score"] = assessment.score
                meta = dict(record.get("metadata") or {})
                meta["relevance_breakdown"] = {
                    "keyword_score": assessment.keyword_score,
                    "domain_score": assessment.domain_score,
                    "completeness_score": assessment.completeness_score,
                    "matched_keywords": list(assessment.matched_keywords),
                }
                record["metadata"] = meta
            scored.append(record)
        return scored
