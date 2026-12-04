"""
OASIOS — Signal Classifier
============================================================
Classifies normalized weak signals into ASI trajectory and domain categories
using deterministic keyword/rule scoring.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Iterable, Optional

from core.config_manager import ConfigManager


_WORD_RE = re.compile(r"[a-z0-9_]+")


@dataclass(frozen=True)
class ClassificationResult:
    """Result of classifying a signal record."""

    classification: str
    confidence: float
    matched_terms: tuple[str, ...]
    scores: dict[str, float]


class SignalClassifier:
    """Deterministic domain classifier for weak signals in ASI research."""

    DEFAULT_CATEGORIES: dict[str, tuple[str, ...]] = {
        "ai_capability": (
            "capability",
            "reasoning",
            "generalist",
            "benchmark",
            "self_improvement",
            "recursive",
            "agentic",
            "planning",
            "generalization",
        ),
        "compute_and_hardware": (
            "compute",
            "cluster",
            "chip",
            "gpu",
            "tpu",
            "wafer",
            "photonics",
            "interconnect",
            "datacenter",
            "data_center",
            "power",
            "energy",
            "grid",
        ),
        "alignment_and_safety": (
            "alignment",
            "safety",
            "interpretability",
            "corrigibility",
            "deception",
            "oversight",
            "red_teaming",
            "verification",
            "robustness",
        ),
        "governance_and_policy": (
            "governance",
            "regulation",
            "treaty",
            "compliance",
            "audit",
            "liability",
            "export_control",
            "policy",
            "oversight_board",
        ),
        "geopolitics_and_security": (
            "geopolitical",
            "sovereign",
            "arms_race",
            "defense",
            "national_security",
            "sanctions",
            "supply_chain",
            "hegemony",
            "coalition",
        ),
        "economic_and_labor": (
            "economic",
            "labor",
            "productivity",
            "automation",
            "market",
            "capital",
            "monopoly",
            "concentration",
            "wages",
        ),
    }

    FALLBACK_CATEGORY = "general_weak_signal"

    def __init__(
        self,
        config: Optional[ConfigManager] = None,
        categories: Optional[dict[str, Iterable[str]]] = None,
    ) -> None:
        self.config = config if config is not None else ConfigManager()
        configured = self.config.get("signals.categories", None)
        raw_cats: dict[str, list[str]] = {
            k: [t.lower().strip() for t in v if str(t).strip()]
            for k, v in self.DEFAULT_CATEGORIES.items()
        }
        if isinstance(configured, dict):
            for k, v in configured.items():
                if isinstance(v, (list, tuple, set)):
                    raw_cats[str(k).strip()] = [
                        str(t).lower().strip() for t in v if str(t).strip()
                    ]
        if categories:
            for k, v in categories.items():
                raw_cats[str(k).strip()] = [
                    str(t).lower().strip() for t in v if str(t).strip()
                ]
        self.categories: dict[str, tuple[str, ...]] = {
            k: tuple(dict.fromkeys(v)) for k, v in raw_cats.items()
        }

    @staticmethod
    def _tokenize(text: str) -> set[str]:
        return set(_WORD_RE.findall(text.lower()))

    def classify_signal(self, signal: dict[str, Any]) -> ClassificationResult:
        """Classify a single signal dictionary into a domain category."""
        title = str(signal.get("title") or "")
        content = str(signal.get("content") or "")
        signal_type = str(signal.get("signal_type") or "")
        combined = f"{title} {content} {signal_type}".lower()
        tokens = self._tokenize(combined)

        scores: dict[str, float] = {}
        matched_by_cat: dict[str, list[str]] = {}

        for cat, terms in self.categories.items():
            hits: list[str] = []
            weight = 0.0
            for term in terms:
                if "_" in term:
                    spaced = term.replace("_", " ")
                    if term in combined or spaced in combined:
                        hits.append(term)
                        weight += 1.25
                elif term in tokens:
                    hits.append(term)
                    weight += 1.0
            scores[cat] = round(weight, 4)
            matched_by_cat[cat] = hits

        best_cat = (
            max(scores, key=lambda c: scores[c]) if scores else self.FALLBACK_CATEGORY
        )
        best_score = scores.get(best_cat, 0.0)

        if best_score <= 0.0:
            return ClassificationResult(
                classification=self.FALLBACK_CATEGORY,
                confidence=0.25,
                matched_terms=(),
                scores=scores,
            )

        total_score = sum(scores.values())
        share = (best_score / total_score) if total_score > 0 else 0.0
        strength = min(1.0, best_score / 4.0)
        confidence = round(min(0.99, max(0.30, 0.45 * share + 0.55 * strength)), 4)

        return ClassificationResult(
            classification=best_cat,
            confidence=confidence,
            matched_terms=tuple(matched_by_cat.get(best_cat, ())),
            scores=scores,
        )

    def classify_batch(
        self,
        signals: Iterable[dict[str, Any]],
        apply_to_records: bool = True,
    ) -> list[dict[str, Any]]:
        """Classify a batch of signals and optionally attach classification metadata."""
        output: list[dict[str, Any]] = []
        for sig in signals:
            record = dict(sig)
            res = self.classify_signal(record)
            if apply_to_records:
                record["classification"] = res.classification
                meta = dict(record.get("metadata") or {})
                meta["classification_confidence"] = res.confidence
                meta["classification_terms"] = list(res.matched_terms)
                record["metadata"] = meta
            output.append(record)
        return output
