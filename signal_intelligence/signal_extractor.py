"""
OASIOS — Signal Extractor
============================================================
Extracts candidate weak-signal dictionaries compatible with SignalRepository
from raw collected items.
"""

from __future__ import annotations

from typing import Any, Iterable, Optional

from core.logging_manager import LoggingManager, logging_manager
from signal_intelligence.scraper import RawCollectedItem


class SignalExtractionError(Exception):
    """Raised when signal extraction fails on malformed input."""


class SignalExtractor:
    """Transforms raw collected items into candidate signal records."""

    DEFAULT_SIGNAL_TYPE = "weak_signal"

    def __init__(
        self,
        logger_manager: Optional[LoggingManager] = None,
    ) -> None:
        self.logger_manager = (
            logger_manager if logger_manager is not None else logging_manager
        )
        self.logger = self.logger_manager.get_logger("application")

    def extract_from_item(
        self,
        item: RawCollectedItem | dict[str, Any],
        signal_type: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        """Extract a single candidate signal dictionary from a raw item."""
        if isinstance(item, RawCollectedItem):
            data = item.to_dict()
        elif isinstance(item, dict):
            data = dict(item)
        else:
            raise SignalExtractionError(
                f"Unsupported item type for extraction: {type(item).__name__}"
            )

        title = str(data.get("title") or "").strip()
        content = str(data.get("content") or data.get("summary") or "").strip()
        source = str(data.get("source") or "unknown").strip()

        if not title and content:
            # Derive a concise title from the first sentence or clause
            first_line = content.splitlines()[0].strip()
            title = (first_line[:117] + "...") if len(first_line) > 120 else first_line

        if not title and not content:
            return None

        resolved_type = str(
            signal_type
            or data.get("signal_type")
            or (data.get("metadata") or {}).get("signal_type")
            or self.DEFAULT_SIGNAL_TYPE
        ).strip()

        meta = dict(data.get("metadata") or {})
        if data.get("uri"):
            meta.setdefault("source_uri", data["uri"])
        if data.get("published_at"):
            meta.setdefault("published_at", data["published_at"])
        if data.get("collected_at"):
            meta.setdefault("collected_at", data["collected_at"])
        meta["extractor"] = self.__class__.__name__

        return {
            "title": title,
            "content": content or title,
            "source": source,
            "signal_type": resolved_type,
            "classification": data.get("classification"),
            "relevance_score": data.get("relevance_score"),
            "metadata": meta,
        }

    def extract_batch(
        self,
        items: Iterable[RawCollectedItem | dict[str, Any]],
        signal_type: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """Extract candidate signals from a batch of raw items."""
        extracted: list[dict[str, Any]] = []
        for item in items:
            candidate = self.extract_from_item(item=item, signal_type=signal_type)
            if candidate is not None:
                extracted.append(candidate)

        self.logger.debug("Extracted %d candidate signals", len(extracted))
        return extracted
