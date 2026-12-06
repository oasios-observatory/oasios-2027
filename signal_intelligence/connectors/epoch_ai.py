"""OASIOS — Epoch AI Datasets Connector."""

from __future__ import annotations

import csv
import io
from typing import Any, Optional

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager
from signal_intelligence.connectors.credibility import (
    tag_signal_credibility,
    to_raw_item,
)
from signal_intelligence.connectors.safe_base import SafeRegistryConnector
from signal_intelligence.scraper import RawCollectedItem


class EpochAIConnector(SafeRegistryConnector):
    """Collects notable AI model scaling and compute signals from Epoch AI datasets."""

    source_name: str = "epoch_ai"
    DATASET_URL: str = "https://epoch.ai/data/notable_ai_models.csv"

    def __init__(
        self,
        default_query: str = "AI",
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
        q = (query or self.default_query).strip().lower()
        limit = max(1, min(50, int(max_items or self.max_items)))
        csv_text = self.fetch_text(self.DATASET_URL)
        reader = csv.DictReader(io.StringIO(csv_text))

        items: list[RawCollectedItem] = []
        for row in reader:
            name = str(row.get("Model") or row.get("System") or "").strip()
            if not name:
                continue
            domain = str(row.get("Domain") or "")
            org = str(row.get("Organization") or "")
            flops = str(row.get("Training compute (FLOP)") or "")
            pub_date = str(row.get("Publication date") or "")
            blob = f"{name} {domain} {org}".lower()
            if q and q != "ai" and q not in blob:
                continue

            summary = f"Epoch AI dataset record: {name} by {org or 'unknown'} (domain={domain or 'general'}, compute_FLOP={flops or 'n/a'})."
            tagged = tag_signal_credibility(
                {
                    "title": f"Epoch AI Model: {name}",
                    "summary": summary,
                    "url": str(
                        row.get("Link") or "https://epoch.ai/data/notable-ai-models"
                    ),
                    "source": self.source_name,
                    "signal_type": "compute_benchmark",
                    "published_at": pub_date or None,
                    "metadata": {
                        "organization": org,
                        "training_compute_flop": flops,
                        "domain": domain,
                    },
                },
                source_name=self.source_name,
                registry_entry=self.registry_entry,
            )
            items.append(to_raw_item(tagged))
            if len(items) >= limit:
                break
        return items

    fetch_signals = fetch_items
