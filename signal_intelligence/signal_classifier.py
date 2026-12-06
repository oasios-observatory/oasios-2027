"""
OASIOS — Signal Classifier
============================================================
Classifies normalized weak signals into ASI trajectory and domain categories
using deterministic keyword/rule scoring.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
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
    evidence_direction: str = "unclear"


class SignalClassifier:
    """Deterministic domain classifier for weak signals in ASI research."""

    DEFAULT_CATEGORIES: dict[str, tuple[str, ...]] = {
        "capability_scaling": (
            "capability",
            "capabilities",
            "frontier",
            "scaling",
            "reasoning",
            "generalist",
            "benchmark",
            "agi",
            "superintelligence",
            "foundation",
            "multimodal",
            "llm",
            "breakthrough",
            "planning",
        ),
        "algorithmic_efficiency": (
            "algorithm",
            "algorithmic",
            "efficiency",
            "distillation",
            "quantization",
            "sparse",
            "attention",
            "architecture",
            "optimizer",
            "pruning",
        ),
        "compute_and_hardware": (
            "compute",
            "cluster",
            "chip",
            "gpu",
            "tpu",
            "wafer",
            "hardware",
            "semiconductor",
            "interconnect",
            "flop",
            "flops",
            "nvidia",
            "asic",
        ),
        "ai_autonomy_and_agency": (
            "autonomy",
            "autonomous",
            "agent",
            "agents",
            "agentic",
            "tool_use",
            "self_improvement",
            "recursive",
            "self-improving",
            "workflow",
        ),
        "alignment_and_safety": (
            "alignment",
            "safety",
            "corrigible",
            "corrigibility",
            "rlhf",
            "constitutional",
            "robustness",
            "safe",
            "harmless",
            "red_teaming",
        ),
        "interpretability_and_control": (
            "interpretability",
            "mechanistic",
            "control",
            "circuit",
            "circuits",
            "probe",
            "sae",
            "representation",
            "steering",
            "transparency",
        ),
        "deception_and_oversight": (
            "deception",
            "oversight",
            "scheming",
            "sandbagging",
            "evaluation",
            "evaluations",
            "evals",
            "eval",
            "auditing",
            "monitoring",
            "verification",
        ),
        "governance_and_policy": (
            "governance",
            "regulation",
            "regulatory",
            "treaty",
            "compliance",
            "audit",
            "liability",
            "policy",
            "oversight",
            "nist",
            "federal_register",
            "congress",
            "act",
            "legislation",
            "standards",
        ),
        "geopolitics_and_security": (
            "geopolitical",
            "geopolitics",
            "sovereign",
            "arms_race",
            "defense",
            "national_security",
            "security",
            "sanctions",
            "export_control",
            "supply_chain",
            "coalition",
            "aisi",
        ),
        "economic_and_labor": (
            "economic",
            "economy",
            "labor",
            "labour",
            "productivity",
            "automation",
            "market",
            "capital",
            "investment",
            "sec",
            "edgar",
            "10_k",
            "wages",
            "jobs",
            "employment",
            "startup",
        ),
        "open_source_and_proliferation": (
            "open_source",
            "open_weights",
            "weights",
            "proliferation",
            "github",
            "huggingface",
            "repository",
            "open_model",
            "release",
            "license",
        ),
        "energy_and_infrastructure": (
            "energy",
            "power",
            "grid",
            "electricity",
            "datacenter",
            "data_center",
            "nuclear",
            "cooling",
            "eia",
            "iea",
            "usgs",
            "minerals",
        ),
        "bio_and_cyber_risk": (
            "bio",
            "biological",
            "cyber",
            "cybersecurity",
            "vulnerability",
            "exploit",
            "cbrn",
            "pathogen",
            "malware",
        ),
        "public_attention_and_trust": (
            "wikipedia",
            "pageviews",
            "attention",
            "trust",
            "public",
            "media",
            "sentiment",
            "societal",
            "gdelt",
            "adoption",
        ),
        "forecasting_and_timelines": (
            "forecast",
            "forecasting",
            "timeline",
            "timelines",
            "prediction",
            "horizon",
            "epoch",
            "ai_index",
            "survey",
            "metaculus",
            "manifold",
        ),
    }

    FALLBACK_CATEGORY = "unclassified"

    AGAINST_TERMS: tuple[str, ...] = (
        "diminishing returns",
        "scaling limit",
        "scaling limits",
        "scaling plateau",
        "plateau",
        "plateaus",
        "data wall",
        "data constraint",
        "data constraints",
        "energy constraint",
        "energy constraints",
        "power bottleneck",
        "compute bottleneck",
        "failed replication",
        "replication failure",
        "fails to replicate",
        "benchmark saturation",
        "saturation",
        "bottleneck",
        "bottlenecks",
        "slowdown",
        "stalling",
        "stagnation",
        "counter_evidence",
        "no improvement",
        "falls short",
    )

    SUPPORTS_TERMS: tuple[str, ...] = (
        "breakthrough",
        "outperforms",
        "state-of-the-art",
        "sota",
        "surpasses",
        "accelerates",
        "acceleration",
        "scaling law",
        "gains",
        "milestone",
        "self-improvement",
        "exceeds",
    )

    @classmethod
    def classify_direction(cls, text: str) -> str:
        """Classify evidence_direction ('supports', 'against', 'unclear') from signal text."""
        lowered = (text or "").lower()
        tokens = set(_WORD_RE.findall(lowered))

        def _count_hits(terms: tuple[str, ...]) -> int:
            hits = 0
            for term in terms:
                if " " in term or "-" in term or "_" in term:
                    if term in lowered:
                        hits += 1
                elif term in tokens:
                    hits += 1
            return hits

        against_hits = _count_hits(cls.AGAINST_TERMS)
        supports_hits = _count_hits(cls.SUPPORTS_TERMS)
        if against_hits > 0 and against_hits >= supports_hits:
            return "against"
        if supports_hits > 0:
            return "supports"
        return "unclear"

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

        direction = self.classify_direction(combined)

        if best_score <= 0.0:
            return ClassificationResult(
                classification=self.FALLBACK_CATEGORY,
                confidence=0.25,
                matched_terms=(),
                scores=scores,
                evidence_direction=direction,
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
            evidence_direction=direction,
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
                record["evidence_direction"] = res.evidence_direction
                meta = dict(record.get("metadata") or {})
                meta["classification_confidence"] = res.confidence
                meta["classification_terms"] = list(res.matched_terms)
                meta["evidence_direction"] = res.evidence_direction
                record["metadata"] = meta
            output.append(record)
        return output
