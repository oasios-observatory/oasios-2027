"""OASIOS — US Federal Register AI Policy & Governance Connector."""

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


class FederalRegisterConnector(SafeRegistryConnector):
    """Collects AI regulatory rules, notices, and executive actions from Federal Register."""

    source_name: str = "federal_register"
    API_URL: str = "https://www.federalregister.gov/api/v1/documents.json"

    def __init__(
        self,
        default_query: str = "artificial intelligence",
        config: Optional[ConfigManager] = None,
        logger_manager: Optional[LoggingManager] = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(config=config, logger_manager=logger_manager, **kwargs)
        self.default_query = default_query

    def fetch_items(
        self,
        query: Optional[str] = None,
        max_items: Optional[int] = None,
    ) -> list[RawCollectedItem]:
        q = (query or self.default_query).strip()
        limit = max(1, min(50, int(max_items or self.max_items)))
        url = self._build_url(self.API_URL, {"conditions[term]": q, "per_page": limit})
        payload = self.fetch_json(url)
        results = payload.get("results") or [] if isinstance(payload, dict) else []

        items: list[RawCollectedItem] = []
        for doc in results[:limit]:
            if not isinstance(doc, dict):
                continue
            title = str(doc.get("title") or "").strip()
            if not title:
                continue
            abstract = str(doc.get("abstract") or title).strip()
            tagged = tag_signal_credibility(
                {
                    "title": title,
                    "summary": abstract,
                    "url": str(doc.get("html_url") or ""),
                    "source": self.source_name,
                    "signal_type": "governance",
                    "published_at": doc.get("publication_date"),
                    "metadata": {
                        "document_number": doc.get("document_number"),
                        "doc_type": doc.get("type"),
                    },
                },
                source_name=self.source_name,
                registry_entry=self.registry_entry,
            )
            items.append(to_raw_item(tagged))
        return items

    fetch_signals = fetch_items
