"""OASIOS — OpenAlex Research Works Connector."""

from __future__ import annotations

from typing import Any, Optional

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager
from signal_intelligence.connectors.credibility import (
    tag_signal_credibility,
    to_raw_item,
)
from signal_intelligence.connectors.safe_base import SafeRegistryConnector
from signal_intelligence.scraper import RawCollectedItem


class OpenAlexConnector(SafeRegistryConnector):
    """Collects scholarly AI/AGI/alignment works from the OpenAlex REST API."""

    source_name: str = "openalex"
    API_URL: str = "https://api.openalex.org/works"

    def __init__(
        self,
        default_query: str = "artificial superintelligence alignment",
        config: Optional[ConfigManager] = None,
        logger_manager: Optional[LoggingManager] = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(config=config, logger_manager=logger_manager, **kwargs)
        self.default_query = default_query

    @staticmethod
    def _reconstruct_abstract(inverted_idx: Any) -> str:
        if not isinstance(inverted_idx, dict):
            return ""
        positions: list[tuple[int, str]] = []
        for word, idxs in inverted_idx.items():
            if isinstance(idxs, list):
                for pos in idxs:
                    if isinstance(pos, int):
                        positions.append((pos, str(word)))
        positions.sort(key=lambda x: x[0])
        return " ".join(w for _, w in positions)

    def fetch_items(
        self,
        query: Optional[str] = None,
        max_items: Optional[int] = None,
    ) -> list[RawCollectedItem]:
        q = (query or self.default_query).strip()
        limit = max(1, min(50, int(max_items or self.max_items)))
        url = self._build_url(
            self.API_URL,
            {"search": q, "per-page": limit, "sort": "publication_date:desc"},
        )
        payload = self.fetch_json(url)
        results = payload.get("results") or [] if isinstance(payload, dict) else []

        items: list[RawCollectedItem] = []
        for work in results[:limit]:
            if not isinstance(work, dict):
                continue
            title = str(work.get("title") or work.get("display_name") or "").strip()
            if not title:
                continue
            abstract = self._reconstruct_abstract(work.get("abstract_inverted_index"))
            doc_url = str(work.get("doi") or work.get("id") or "")
            tagged = tag_signal_credibility(
                {
                    "title": title,
                    "summary": abstract or title,
                    "url": doc_url,
                    "source": self.source_name,
                    "signal_type": "research",
                    "published_at": work.get("publication_date"),
                    "metadata": {
                        "cited_by_count": work.get("cited_by_count", 0),
                        "openalex_id": work.get("id"),
                    },
                },
                source_name=self.source_name,
                registry_entry=self.registry_entry,
            )
            items.append(to_raw_item(tagged))
        return items

    fetch_signals = fetch_items
