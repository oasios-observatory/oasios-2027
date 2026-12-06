"""OASIOS — Wikipedia Pageviews Attention-Spike Connector."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional, Sequence
from urllib.parse import quote

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager
from signal_intelligence.connectors.credibility import (
    tag_signal_credibility,
    to_raw_item,
)
from signal_intelligence.connectors.safe_base import SafeRegistryConnector
from signal_intelligence.scraper import RawCollectedItem


class WikipediaPageviewsConnector(SafeRegistryConnector):
    """Collects public attention and topic-burst signals from Wikimedia Pageviews API."""

    source_name: str = "wikipedia_pageviews"
    BASE_URL: str = (
        "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user"
    )
    DEFAULT_ARTICLES: tuple[str, ...] = (
        "Artificial_general_intelligence",
        "Superintelligence",
        "AI_alignment",
        "Technological_singularity",
    )

    def __init__(
        self,
        articles: Optional[Sequence[str]] = None,
        config: Optional[ConfigManager] = None,
        logger_manager: Optional[LoggingManager] = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(config=config, logger_manager=logger_manager, **kwargs)
        self.articles = tuple(articles) if articles else self.DEFAULT_ARTICLES

    def fetch_items(
        self,
        query: Optional[str] = None,
        max_items: Optional[int] = None,
    ) -> list[RawCollectedItem]:
        limit = max(1, min(20, int(max_items or self.max_items)))
        end_dt = datetime.now(timezone.utc).date() - timedelta(days=1)
        start_dt = end_dt - timedelta(days=14)
        start_str = start_dt.strftime("%Y%m%d")
        end_str = end_dt.strftime("%Y%m%d")

        targets = (
            [query.strip().replace(" ", "_")]
            if query and query.strip()
            else list(self.articles)
        )
        items: list[RawCollectedItem] = []

        for article in targets[:limit]:
            encoded = quote(article, safe="")
            url = f"{self.BASE_URL}/{encoded}/daily/{start_str}/{end_str}"
            payload = self.fetch_json(url)
            rows = payload.get("items") or [] if isinstance(payload, dict) else []
            views = [int(r.get("views", 0)) for r in rows if isinstance(r, dict)]
            total_views = sum(views)
            latest_views = views[-1] if views else 0
            mean_views = (total_views / len(views)) if views else 0.0
            spike_ratio = round(latest_views / mean_views, 3) if mean_views > 0 else 1.0

            readable = article.replace("_", " ")
            tagged = tag_signal_credibility(
                {
                    "title": f"Wikipedia Attention: {readable}",
                    "summary": (
                        f"Wikipedia 14-day pageviews for '{readable}': total={total_views}, "
                        f"latest={latest_views}, spike_ratio={spike_ratio}."
                    ),
                    "url": f"https://en.wikipedia.org/wiki/{encoded}",
                    "source": self.source_name,
                    "signal_type": "attention_metric",
                    "published_at": end_dt.isoformat(),
                    "metadata": {
                        "article": article,
                        "total_views": total_views,
                        "latest_views": latest_views,
                        "spike_ratio": spike_ratio,
                    },
                },
                source_name=self.source_name,
                registry_entry=self.registry_entry,
            )
            items.append(to_raw_item(tagged))
        return items

    fetch_signals = fetch_items
