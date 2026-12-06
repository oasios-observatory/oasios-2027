"""
OASIOS — Information Extractor
============================================================
Extracts key entities, thematic keywords, and risk vectors from generated narratives.
"""

from __future__ import annotations

from typing import Any

_RISK_TERMS: tuple[str, ...] = (
    "alignment",
    "deception",
    "compute",
    "treaty",
    "proliferation",
    "automation",
    "autonomous",
    "oversight",
    "governance",
    "monopoly",
    "interpretability",
    "corrigibility",
)


class InformationExtractor:
    """Extracts structured insights from scenario payloads."""

    @staticmethod
    def extract_keywords(scenario: dict[str, Any]) -> list[str]:
        """Extract key thematic tokens from scenario text fields."""
        arcs = scenario.get("narrative_arcs")
        arc_text = (
            " ".join(str(v) for v in arcs.values()) if isinstance(arcs, dict) else ""
        )
        implications = scenario.get("implications")
        imp_text = (
            " ".join(str(v) for v in implications.values())
            if isinstance(implications, dict)
            else ""
        )
        text_corpus = " ".join(
            [
                str(scenario.get("title", "")),
                str(scenario.get("executive_summary", "")),
                arc_text,
                imp_text,
                " ".join(str(w) for w in (scenario.get("wildcards") or [])),
            ]
        )
        words = [w.strip(".,;:!?()[]{}\"'") for w in text_corpus.split()]
        stopwords = {
            "the",
            "and",
            "to",
            "of",
            "in",
            "a",
            "is",
            "that",
            "for",
            "on",
            "with",
            "their",
            "these",
            "those",
            "across",
            "within",
            "through",
        }
        filtered = {
            w.lower()
            for w in words
            if len(w) > 4 and w.lower() not in stopwords and w.isalpha()
        }
        return sorted(filtered)[:15]

    @classmethod
    def extract_structured_insights(cls, scenario: dict[str, Any]) -> dict[str, Any]:
        """Extract keywords, section word counts, arc completeness, and risk themes."""
        if not isinstance(scenario, dict):
            return {
                "keywords": [],
                "word_counts": {
                    "executive_summary": 0,
                    "narrative_arcs": 0,
                    "implications": 0,
                    "total_words": 0,
                },
                "risk_themes": [],
                "arc_completeness": {},
            }

        summary_words = len(str(scenario.get("executive_summary") or "").split())
        arcs = (
            scenario.get("narrative_arcs")
            if isinstance(scenario.get("narrative_arcs"), dict)
            else {}
        )
        implications = (
            scenario.get("implications")
            if isinstance(scenario.get("implications"), dict)
            else {}
        )

        arc_words = sum(len(str(v or "").split()) for v in arcs.values())
        imp_words = sum(len(str(v or "").split()) for v in implications.values())
        total_words = summary_words + arc_words + imp_words

        full_text = " ".join(
            [
                str(scenario.get("title") or ""),
                str(scenario.get("executive_summary") or ""),
                " ".join(str(v or "") for v in arcs.values()),
                " ".join(str(v or "") for v in implications.values()),
            ]
        ).lower()
        risk_themes = [term for term in _RISK_TERMS if term in full_text]
        arc_completeness = {
            stage: bool(str(arcs.get(stage) or "").strip())
            for stage in (
                "catalyst",
                "acceleration",
                "inflection_point",
                "stabilization",
            )
        }

        return {
            "keywords": cls.extract_keywords(scenario),
            "word_counts": {
                "executive_summary": summary_words,
                "narrative_arcs": arc_words,
                "implications": imp_words,
                "total_words": total_words,
            },
            "risk_themes": risk_themes,
            "arc_completeness": arc_completeness,
        }
