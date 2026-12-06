"""
OASIOS — GitHub Source Connector
============================================================
Queries GitHub's public repository search API or maps repository
records into RawCollectedItem instances.
"""

from __future__ import annotations

import os
import re
from typing import Any, Iterable, Optional

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager
from signal_intelligence.connectors.base import BaseConnector, ConnectorError
from signal_intelligence.scraper import RawCollectedItem

_WS_RE = re.compile(r"\s+")


class GitHubConnector(BaseConnector):
    """Connector for GitHub repository search and repository payloads."""

    source_name: str = "github"
    default_min_interval: float = 2.0
    search_url: str = "https://api.github.com/search/repositories"

    def __init__(
        self,
        default_query: str = "AI alignment safety evaluation",
        token: Optional[str] = None,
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
            self.config.get("signals.github_default_query", default_query)
        )
        self.token = (
            token
            if token is not None
            else (
                os.environ.get("GITHUB_TOKEN")
                or self.config.get("signals.github_token")
            )
        )

    @staticmethod
    def _clean(text: Optional[str]) -> str:
        return _WS_RE.sub(" ", text or "").strip()

    def from_records(
        self,
        records: Iterable[dict[str, Any]],
        max_items: Optional[int] = None,
    ) -> list[RawCollectedItem]:
        """Convert GitHub repository dictionaries into RawCollectedItem records."""
        limit = self.max_items if max_items is None else int(max_items)
        if limit <= 0:
            return []

        items: list[RawCollectedItem] = []
        for rec in records:
            if len(items) >= limit:
                break
            if not isinstance(rec, dict):
                continue

            full_name = self._clean(
                str(rec.get("full_name") or rec.get("name") or rec.get("id") or "")
            )
            html_url = self._clean(
                str(rec.get("html_url") or rec.get("url") or "https://github.com")
            )
            description = self._clean(str(rec.get("description") or ""))
            topics = rec.get("topics") if isinstance(rec.get("topics"), list) else []
            clean_topics = [self._clean(str(t)) for t in topics if self._clean(str(t))]

            parts = [p for p in (description, " ".join(clean_topics)) if p]
            content = " | ".join(parts) if parts else full_name
            if not full_name and not content:
                continue

            updated = (
                rec.get("updated_at") or rec.get("pushed_at") or rec.get("created_at")
            )
            items.append(
                RawCollectedItem(
                    source=self.source_name,
                    uri=html_url,
                    title=full_name or html_url,
                    content=content,
                    published_at=str(updated) if updated else None,
                    metadata={
                        "source_kind": "repository",
                        "stars": rec.get("stargazers_count"),
                        "language": rec.get("language"),
                        "topics": clean_topics,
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
        """Search public GitHub repositories and return RawCollectedItem records."""
        limit = self.max_items if max_items is None else int(max_items)
        if limit <= 0:
            return []

        per_page = max(1, min(limit, 100))
        q = (query or self.default_query).strip()
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        payload = self.fetch_json(
            self.search_url,
            params={"q": q, "per_page": per_page, "sort": "updated"},
            headers=headers,
        )
        if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
            raise ConnectorError(
                "[github] Unexpected repository search response payload."
            )

        return self.from_records(payload["items"], max_items=limit)
