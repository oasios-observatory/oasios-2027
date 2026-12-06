"""
OASIOS — Signal Scraper
============================================================
Collects raw external items (structured records, local/fetched files,
or feed entries) with source provenance and collection metadata.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager, logging_manager


class ScraperError(Exception):
    """Raised when raw signal collection fails."""


@dataclass
class RawCollectedItem:
    """Represents a single unnormalized item collected from an external source."""

    source: str
    uri: str
    title: str
    content: str
    published_at: Optional[str] = None
    collected_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "uri": self.uri,
            "title": self.title,
            "content": self.content,
            "published_at": self.published_at,
            "collected_at": self.collected_at,
            "metadata": dict(self.metadata),
        }


class SignalScraper:
    """Collects raw items from in-memory payloads or JSON/JSONL files."""

    def __init__(
        self,
        config: Optional[ConfigManager] = None,
        logger_manager: Optional[LoggingManager] = None,
    ) -> None:
        self.config = config if config is not None else ConfigManager()
        self.logger_manager = (
            logger_manager if logger_manager is not None else logging_manager
        )
        self.logger = self.logger_manager.get_logger("application")
        self.max_items = int(self.config.get("signals.scraper_max_items", 200))

    def collect_from_records(
        self,
        records: Iterable[dict[str, Any]],
        default_source: str = "manual_feed",
        max_items: Optional[int] = None,
    ) -> list[RawCollectedItem]:
        """Collect raw items from an iterable of dictionary records."""
        limit = self.max_items if max_items is None else max_items
        if limit < 0:
            raise ValueError("max_items must be non-negative.")

        collected: list[RawCollectedItem] = []
        for idx, rec in enumerate(records):
            if len(collected) >= limit:
                break
            if not isinstance(rec, dict):
                raise ScraperError(f"Record at index {idx} must be a dict.")

            source = str(rec.get("source") or default_source).strip()
            uri = str(
                rec.get("uri") or rec.get("url") or f"{source}://item/{idx}"
            ).strip()
            title = str(rec.get("title") or "").strip()
            content = str(
                rec.get("content") or rec.get("summary") or rec.get("text") or ""
            ).strip()

            if not title and not content:
                continue

            extra_meta = {
                k: v
                for k, v in rec.items()
                if k
                not in {
                    "source",
                    "uri",
                    "url",
                    "title",
                    "content",
                    "summary",
                    "text",
                    "published_at",
                    "collected_at",
                    "metadata",
                }
            }
            if isinstance(rec.get("metadata"), dict):
                extra_meta.update(rec["metadata"])
            extra_meta.setdefault("collector", self.__class__.__name__)
            extra_meta.setdefault("item_index", idx)

            collected.append(
                RawCollectedItem(
                    source=source,
                    uri=uri,
                    title=title,
                    content=content,
                    published_at=rec.get("published_at"),
                    collected_at=str(
                        rec.get("collected_at")
                        or datetime.now(timezone.utc).isoformat()
                    ),
                    metadata=extra_meta,
                )
            )

        self.logger.debug(
            "Collected %d raw signal items from source=%s",
            len(collected),
            default_source,
        )
        return collected

    def collect_from_file(
        self,
        file_path: str | Path,
        default_source: Optional[str] = None,
        max_items: Optional[int] = None,
    ) -> list[RawCollectedItem]:
        """Load raw items from a JSON array file or JSON Lines (.jsonl) file."""
        path = Path(file_path)
        if not path.exists() or not path.is_file():
            raise ScraperError(f"Signal source file not found: {path}")

        source_label = default_source or f"file:{path.name}"
        raw_text = path.read_text(encoding="utf-8").strip()
        if not raw_text:
            return []

        try:
            if path.suffix.lower() == ".jsonl":
                records = [
                    json.loads(line) for line in raw_text.splitlines() if line.strip()
                ]
            else:
                parsed = json.loads(raw_text)
                if isinstance(parsed, list):
                    records = parsed
                elif isinstance(parsed, dict) and isinstance(parsed.get("items"), list):
                    records = parsed["items"]
                else:
                    raise ScraperError(
                        f"Unsupported JSON structure in {path}: expected list or {{'items': [...]}}."
                    )
        except json.JSONDecodeError as exc:
            raise ScraperError(f"Invalid JSON in signal file {path}: {exc}") from exc

        return self.collect_from_records(
            records=records,
            default_source=source_label,
            max_items=max_items,
        )

    def collect_from_connectors(
        self,
        connectors: Iterable[Any],
        query: Optional[str] = None,
        max_items_per_connector: Optional[int] = None,
        continue_on_error: bool = True,
    ) -> list[RawCollectedItem]:
        """Collect RawCollectedItem records across one or more source connectors."""
        collected: list[RawCollectedItem] = []
        for connector in connectors:
            if len(collected) >= self.max_items:
                break
            remaining_global = self.max_items - len(collected)
            per_conn_limit = (
                remaining_global
                if max_items_per_connector is None
                else min(int(max_items_per_connector), remaining_global)
            )
            if per_conn_limit <= 0:
                break

            try:
                items = connector.fetch_items(query=query, max_items=per_conn_limit)
            except Exception as exc:
                if continue_on_error:
                    self.logger.warning(
                        "Connector %s failed and was skipped: %s",
                        getattr(connector, "source_name", connector.__class__.__name__),
                        exc,
                    )
                    continue
                raise ScraperError(
                    f"Connector {connector.__class__.__name__} failed: {exc}"
                ) from exc

            for item in items:
                if len(collected) >= self.max_items:
                    break
                if isinstance(item, RawCollectedItem):
                    collected.append(item)

        return collected
