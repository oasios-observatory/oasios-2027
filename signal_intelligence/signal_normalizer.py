"""
OASIOS — Signal Normalizer
============================================================
Normalizes text whitespace, Unicode representations, source identifiers,
signal types, and metadata fields for candidate signals.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable, Optional

from core.config_manager import ConfigManager


class SignalNormalizationError(Exception):
    """Raised when a signal record cannot be normalized."""


_WHITESPACE_RE = re.compile(r"\s+")
_SLUG_RE = re.compile(r"[^a-z0-9]+")


class SignalNormalizer:
    """Standardizes candidate signal fields deterministically."""

    DEFAULT_TYPE_ALIASES: dict[str, str] = {
        "weak-signal": "weak_signal",
        "weak signal": "weak_signal",
        "trend": "trend_signal",
        "breakthrough": "capability_signal",
        "policy": "governance_signal",
        "regulation": "governance_signal",
        "compute": "compute_signal",
        "safety": "alignment_signal",
        "alignment": "alignment_signal",
    }

    def __init__(
        self,
        config: Optional[ConfigManager] = None,
        type_aliases: Optional[dict[str, str]] = None,
    ) -> None:
        self.config = config if config is not None else ConfigManager()
        aliases = dict(self.DEFAULT_TYPE_ALIASES)
        if type_aliases:
            aliases.update(
                {k.lower().strip(): v.strip() for k, v in type_aliases.items()}
            )
        self.type_aliases = aliases

    @staticmethod
    def clean_text(text: str, lowercase: bool = False) -> str:
        """Normalize Unicode (NFKC), collapse whitespace, and trim."""
        if not isinstance(text, str):
            return ""
        normalized = unicodedata.normalize("NFKC", text)
        collapsed = _WHITESPACE_RE.sub(" ", normalized).strip()
        return collapsed.lower() if lowercase else collapsed

    @staticmethod
    def normalize_source(source: str) -> str:
        """Normalize source labels into clean lowercase identifiers."""
        cleaned = (
            unicodedata.normalize("NFKC", str(source or "unknown")).strip().lower()
        )
        cleaned = _SLUG_RE.sub("_", cleaned).strip("_")
        return cleaned or "unknown"

    def normalize_signal_type(self, signal_type: Optional[str]) -> str:
        """Normalize signal type strings to canonical snake_case tokens."""
        raw = (
            unicodedata.normalize("NFKC", str(signal_type or "weak_signal"))
            .strip()
            .lower()
        )
        if raw in self.type_aliases:
            return self.type_aliases[raw]
        slugged = _SLUG_RE.sub("_", raw).strip("_")
        return slugged or "weak_signal"

    def normalize(self, signal: dict[str, Any]) -> dict[str, Any]:
        """Return a normalized copy of a candidate signal dictionary."""
        if not isinstance(signal, dict):
            raise SignalNormalizationError("Signal payload must be a dictionary.")

        title = self.clean_text(str(signal.get("title") or ""))
        content = self.clean_text(str(signal.get("content") or ""))

        if not title and not content:
            raise SignalNormalizationError(
                "Signal must contain non-empty title or content."
            )

        if not title:
            title = (content[:117] + "...") if len(content) > 120 else content
        if not content:
            content = title

        source = self.normalize_source(str(signal.get("source") or "unknown"))
        signal_type = self.normalize_signal_type(signal.get("signal_type"))

        classification = signal.get("classification")
        if classification is not None:
            classification = self.clean_text(str(classification)).lower() or None

        relevance_score = signal.get("relevance_score")
        if relevance_score is not None:
            try:
                relevance_score = max(0.0, min(1.0, float(relevance_score)))
            except (TypeError, ValueError):
                relevance_score = None

        metadata = dict(signal.get("metadata") or {})
        metadata["normalized"] = True

        normalized_record: dict[str, Any] = {
            "title": title,
            "content": content,
            "source": source,
            "signal_type": signal_type,
            "classification": classification,
            "relevance_score": relevance_score,
            "metadata": metadata,
        }
        for passthrough_key in ("id", "experiment_id", "signal_hash", "created_at"):
            if passthrough_key in signal and signal[passthrough_key] is not None:
                normalized_record[passthrough_key] = signal[passthrough_key]

        return normalized_record

    def normalize_batch(
        self, signals: Iterable[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Normalize a collection of signal dictionaries."""
        return [self.normalize(sig) for sig in signals]
