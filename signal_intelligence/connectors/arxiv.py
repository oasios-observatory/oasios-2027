"""
OASIOS — arXiv Source Connector
============================================================
Queries the public arXiv Atom API and parses Atom 1.0 feeds into
RawCollectedItem records.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any, Optional

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager
from signal_intelligence.connectors.base import BaseConnector, ConnectorError
from signal_intelligence.scraper import RawCollectedItem

_WS_RE = re.compile(r"\s+")
_ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}


class ArXivConnector(BaseConnector):
    """Connector for arXiv Atom search responses."""

    source_name: str = "arxiv"
    default_min_interval: float = 3.0
    api_url: str = "https://export.arxiv.org/api/query"

    def __init__(
        self,
        default_query: str = "all:artificial superintelligence OR all:AGI alignment",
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
            respect_robots=respect_robots if respect_robots is not None else False,
        )
        if respect_robots is None:
            self.respect_robots = bool(
                self.config.get("signals.arxiv_respect_robots", False)
            )
        self.default_query = str(
            self.config.get("signals.arxiv_default_query", default_query)
        )

    @staticmethod
    def _clean(text: Optional[str]) -> str:
        return _WS_RE.sub(" ", text or "").strip()

    @staticmethod
    def _local_name(tag: str) -> str:
        return tag.rsplit("}", 1)[-1].lower()

    def parse_atom_xml(
        self,
        xml_text: str,
        max_items: Optional[int] = None,
    ) -> list[RawCollectedItem]:
        """Parse arXiv Atom XML into RawCollectedItem instances."""
        limit = self.max_items if max_items is None else int(max_items)
        if limit <= 0:
            return []

        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as exc:
            raise ConnectorError(f"[arxiv] Malformed Atom XML: {exc}") from exc

        entries = root.findall("atom:entry", _ATOM_NS)
        if not entries:
            entries = [el for el in root.iter() if self._local_name(el.tag) == "entry"]

        items: list[RawCollectedItem] = []
        for entry in entries:
            if len(items) >= limit:
                break

            entry_id = ""
            title = ""
            summary = ""
            published: Optional[str] = None
            authors: list[str] = []
            categories: list[str] = []
            pdf_url: Optional[str] = None

            for child in entry:
                tag = self._local_name(child.tag)
                if tag == "id" and not entry_id:
                    entry_id = self._clean(child.text)
                elif tag == "title" and not title:
                    title = self._clean(child.text)
                elif tag == "summary" and not summary:
                    summary = self._clean(child.text)
                elif tag in {"published", "updated"} and not published:
                    val = self._clean(child.text)
                    if val:
                        published = val
                elif tag == "author":
                    for sub in child:
                        if self._local_name(sub.tag) == "name":
                            name = self._clean(sub.text)
                            if name:
                                authors.append(name)
                elif tag == "category":
                    term = self._clean(child.attrib.get("term"))
                    if term:
                        categories.append(term)
                elif tag == "link":
                    href = self._clean(child.attrib.get("href"))
                    link_title = self._clean(child.attrib.get("title")).lower()
                    rel = self._clean(child.attrib.get("rel")).lower()
                    if href and (
                        link_title == "pdf"
                        or rel == "related"
                        and href.endswith(".pdf")
                    ):
                        pdf_url = href

            if entry_id.endswith("/api/errors") or title.lower().startswith("error"):
                raise ConnectorError(
                    f"[arxiv] API error entry returned: {title or summary or entry_id}"
                )

            if not title and not summary:
                continue

            items.append(
                RawCollectedItem(
                    source=self.source_name,
                    uri=entry_id or "https://arxiv.org/",
                    title=title or entry_id,
                    content=summary or title,
                    published_at=published,
                    metadata={
                        "source_kind": "preprint",
                        "authors": authors,
                        "categories": categories,
                        "pdf_url": pdf_url,
                        "collected_at": self.utc_now_iso(),
                    },
                )
            )

        return items

    def fetch_items(
        self,
        query: Optional[str] = None,
        max_items: Optional[int] = None,
        params: Optional[dict[str, Any]] = None,
    ) -> list[RawCollectedItem]:
        """Fetch and parse items from the arXiv API."""
        limit = self.max_items if max_items is None else int(max_items)
        if limit <= 0:
            return []

        search_query = (query or self.default_query).strip()
        query_params: dict[str, Any] = {
            "search_query": search_query,
            "start": 0,
            "max_results": min(limit, 2000),
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        }
        if params:
            query_params.update(params)

        xml_text = self.fetch_text(self.api_url, params=query_params)
        return self.parse_atom_xml(xml_text, max_items=limit)
