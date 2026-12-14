"""Centralized display label mapping for OASIOS report identifiers."""

from __future__ import annotations

DISPLAY_LABELS: dict[str, str] = {
    "multi_asi_exploration": "Multi-ASI Exploration",
    "stress_test": "Stress Test",
    "well_formed": "Well-Formed",
    "complete_parameters": "Complete Parameters",
    "unique_parameters": "Unique Parameters",
    "evidence_based": "Evidence-Based",
    "speculative": "Speculative",
    "genetic": "Genetic",
    "reviewed_only": "Reviewed Only",
    "full_corpus": "Full Corpus",
}


def format_label(identifier: str) -> str:
    """Resolve an internal snake_case identifier to a human-readable label."""
    key = str(identifier or "").strip()
    if key in DISPLAY_LABELS:
        return DISPLAY_LABELS[key]
    return key.replace("_", " ").title().replace("Multi Asi", "Multi-ASI")
