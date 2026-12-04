"""
OASIOS — Hugging Face Hub Connector
============================================================
Queries the public Hugging Face Hub models endpoint or maps model
metadata records into RawCollectedItem instances.
"""

from __future__ import annotations

import re
from typing import Any, Iterable, Optional

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager
from signal_intelligence.connectors.base import BaseConnector, ConnectorError
from signal_intelligence.scraper import RawCollectedItem


_WS_RE = re.compile(r"\s+")


class HuggingFaceConnector(BaseConnector):
    """Connector for Hugging Face Hub model metadata."""

    source_name: str = "huggingface"
    default_min_interval: float = 1.5
    models_url: str = "https://huggingface.co/api/models"

    def __init__(
        self,
        default_query: str = "reasoning alignment",
        config: Optional[ConfigManager] = None,
        logger_manager: Optional[LoggingManager] = None,
        timeout: Optional[float] = None,
        max_items: Optional[int] = None,
        min_request_interval: Optional[float] = None,
        respect_robots: Optional[bool] = None,
    ) -> None:
        super().__init__(
            config=config,
            logger_manager=logger_manager,
            timeout=timeout,
            max_items=max_items,
            min_request_interval=min_request_interval,
            respect_robots=respect_robots,
        )
        self.default_query = str(
            self.config.get("signals.huggingface_default_query", default_query)
        )

    @staticmethod
    def _clean(text: Optional[str]) -> str:
        return _WS_RE.sub(" ", text or "").strip()

    def from_records(
        self,
        records: Iterable[dict[str, Any]],
        max_items: Optional[int] = None,
    ) -> list[RawCollectedItem]:
        """Convert Hugging Face model metadata records into RawCollectedItem objects."""
        limit = self.max_items if max_items is None else int(max_items)
        if limit <= 0:
            return []

        items: list[RawCollectedItem] = []
        for rec in records:
            if len(items) >= limit:
                break
            if not isinstance(rec, dict):
                continue

            model_id = self._clean(str(rec.get("id") or rec.get("modelId") or ""))
            if not model_id:
                continue

            pipeline_tag = self._clean(str(rec.get("pipeline_tag") or ""))
            raw_tags = rec.get("tags") if isinstance(rec.get("tags"), list) else []
            tags = [self._clean(str(t)) for t in raw_tags if self._clean(str(t))]

            desc_parts = []
            if pipeline_tag:
                desc_parts.append(f"pipeline={pipeline_tag}")
            if tags:
                desc_parts.append(f"tags={', '.join(tags[:12])}")
            content = " ; ".join(desc_parts) if desc_parts else model_id

            modified = rec.get("lastModified") or rec.get("createdAt")
            items.append(
                RawCollectedItem(
                    source=self.source_name,
                    uri=f"https://huggingface.co/{model_id}",
                    title=model_id,
                    content=content,
                    published_at=str(modified) if modified else None,
                    metadata={
                        "source_kind": "model_hub",
                        "pipeline_tag": pipeline_tag or None,
                        "likes": rec.get("likes"),
                        "downloads": rec.get("downloads"),
                        "tags": tags,
                        "collected_at": self.utc_now_iso(),
                    },
                )
            )

        return items

    def fetch_items(
        self,
        query: Optional[str] = None,
        max_items: Optional[int] = None,
    ) -> list[RawCollectedItem]:
        """Fetch public models from Hugging Face Hub."""
        limit = self.max_items if max_items is None else int(max_items)
        if limit <= 0:
            return []

        q = (query or self.default_query).strip()
        payload = self.fetch_json(
            self.models_url,
            params={
                "search": q,
                "limit": max(1, min(limit, 100)),
                "sort": "lastModified",
                "direction": -1,
            },
        )
        if not isinstance(payload, list):
            raise ConnectorError("[huggingface] Unexpected Hub response payload.")

        return self.from_records(payload, max_items=limit)
