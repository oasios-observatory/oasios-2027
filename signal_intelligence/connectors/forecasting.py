"""OASIOS — Forecasting Platforms Connector (Metaculus & Manifold)."""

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


class ForecastingConnector(SafeRegistryConnector):
    """Collects AGI/ASI timeline and capability forecasts from Metaculus or Manifold."""

    source_name: str = "metaculus"
    METACULUS_URL: str = "https://www.metaculus.com/api2/questions/"
    MANIFOLD_URL: str = "https://api.manifold.markets/v0/search-markets"

    def __init__(
        self,
        platform: str = "metaculus",
        default_query: str = "AGI",
        config: Optional[ConfigManager] = None,
        logger_manager: Optional[LoggingManager] = None,
        **kwargs: Any,
    ) -> None:
        self.platform = platform.strip().lower()
        if self.platform not in ("metaculus", "manifold"):
            raise ValueError(f"Unsupported forecasting platform: {platform!r}")
        self.source_name = self.platform
        super().__init__(config=config, logger_manager=logger_manager, **kwargs)
        self.default_query = default_query

    def fetch_items(
        self,
        query: Optional[str] = None,
        max_items: Optional[int] = None,
    ) -> list[RawCollectedItem]:
        q = (query or self.default_query).strip()
        limit = max(1, min(50, int(max_items or self.max_items)))
        items: list[RawCollectedItem] = []

        if self.platform == "metaculus":
            url = self._build_url(self.METACULUS_URL, {"search": q, "limit": limit})
            payload = self.fetch_json(url)
            results = payload.get("results") or [] if isinstance(payload, dict) else []
            for row in results[:limit]:
                if not isinstance(row, dict):
                    continue
                title = str(row.get("title") or "").strip()
                if not title:
                    continue
                prob = (row.get("community_prediction") or {}).get("full", {}).get("q2")
                summary = (
                    f"Metaculus forecast question: {title} (median prediction={prob})."
                )
                tagged = tag_signal_credibility(
                    {
                        "title": title,
                        "summary": summary,
                        "url": str(
                            row.get("page_url")
                            or f"https://www.metaculus.com/questions/{row.get('id', '')}/"
                        ),
                        "source": "metaculus",
                        "signal_type": "forecast",
                        "published_at": row.get("created_time"),
                        "metadata": {
                            "question_id": row.get("id"),
                            "community_median": prob,
                        },
                    },
                    source_name="metaculus",
                    registry_entry=self.registry_entry,
                )
                items.append(to_raw_item(tagged))
        else:
            url = self._build_url(self.MANIFOLD_URL, {"term": q, "limit": limit})
            results = self.fetch_json(url)
            if not isinstance(results, list):
                results = []
            for row in results[:limit]:
                if not isinstance(row, dict):
                    continue
                title = str(row.get("question") or "").strip()
                if not title:
                    continue
                prob = row.get("probability")
                summary = f"Manifold market: {title} (probability={prob})."
                tagged = tag_signal_credibility(
                    {
                        "title": title,
                        "summary": summary,
                        "url": str(row.get("url") or ""),
                        "source": "manifold",
                        "signal_type": "forecast",
                        "published_at": None,
                        "metadata": {"market_id": row.get("id"), "probability": prob},
                    },
                    source_name="manifold",
                    registry_entry=self.registry_entry,
                )
                items.append(to_raw_item(tagged))

        return items

    fetch_signals = fetch_items
