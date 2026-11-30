"""
OASIOS — Information Extractor
============================================================
Extracts key entities, thematic keywords, and risk vectors from generated narratives.
"""

from __future__ import annotations

from typing import Any


class InformationExtractor:
    """Extracts structured insights from scenario payloads."""

    @staticmethod
    def extract_keywords(scenario: dict[str, Any]) -> list[str]:
        """Extract key thematic tokens from scenario text fields."""
        text_corpus = " ".join([
            scenario.get("title", ""),
            scenario.get("executive_summary", ""),
            " ".join(scenario.get("wildcards", [])),
        ])
        words = [w.strip(".,;:!?()[]{}") for w in text_corpus.split()]
        stopwords = {"the", "and", "to", "of", "in", "a", "is", "that", "for", "on", "with"}
        filtered = {w.lower() for w in words if len(w) > 4 and w.lower() not in stopwords}
        return sorted(list(filtered))[:15]