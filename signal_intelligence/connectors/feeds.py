"""
OASIOS — RSS / Atom / Public Web Feed Connector
============================================================
Fetches entries from research labs, policy bodies, or tech industry blogs
via RSS 2.0 / Atom XML feeds (with a lightweight HTML fallback for article
pages) and maps them into RawCollectedItem records.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from typing import Iterable, Optional, Sequence

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager
from signal_intelligence.connectors.base import (
    BaseConnector,
    ConnectorError,
    normalize_publication_date,
)
from signal_intelligence.scraper import RawCollectedItem

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


class _ArticleHTMLParser(HTMLParser):
    """Lightweight stdlib parser for extracting title, meta description, and prose."""

    def __init__(self) -> None:
        super().__init__()
        self._in_title = False
        self._in_ignored = 0
        self._in_paragraph = False
        self.title_parts: list[str] = []
        self.meta_description: str = ""
        self.paragraphs: list[str] = []
        self._current_p: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if t in {"script", "style", "noscript", "nav", "footer", "header", "aside"}:
            self._in_ignored += 1
            return
        if self._in_ignored > 0:
            return
        if t == "title":
            self._in_title = True
        elif t == "meta":
            name = attr_map.get("name", "").lower()
            prop = attr_map.get("property", "").lower()
            if name in {"description", "dc.description"} or prop == "og:description":
                desc = _WS_RE.sub(" ", attr_map.get("content", "")).strip()
                if desc and not self.meta_description:
                    self.meta_description = desc
        elif t == "p":
            self._in_paragraph = True
            self._current_p = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in {"script", "style", "noscript", "nav", "footer", "header", "aside"}:
            if self._in_ignored > 0:
                self._in_ignored -= 1
            return
        if t == "title":
            self._in_title = False
        elif t == "p" and self._in_paragraph:
            text = _WS_RE.sub(" ", "".join(self._current_p)).strip()
            if len(text.split()) >= 4:
                self.paragraphs.append(text)
            self._current_p = []
            self._in_paragraph = False

    def handle_data(self, data: str) -> None:
        if self._in_ignored > 0:
            return
        if self._in_title:
            self.title_parts.append(data)
        if self._in_paragraph:
            self._current_p.append(data)


class FeedConnector(BaseConnector):
    """Connector for RSS 2.0 / Atom feeds and public article HTML pages."""

    source_name: str = "tech_feed"

    def __init__(
        self,
        feed_urls: Optional[Sequence[str]] = None,
        source_label: Optional[str] = None,
        allow_html_fallback: bool = True,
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

        if source_label:
            self.source_name = source_label
        self.allow_html_fallback = bool(
            self.config.get("signals.feed_allow_html_fallback", allow_html_fallback)
        )
        configured_feeds = self.config.get("signals.feed_urls", [])
        if feed_urls is not None:
            self.feed_urls: list[str] = [
                str(u).strip() for u in feed_urls if str(u).strip()
            ]
        elif isinstance(configured_feeds, (list, tuple)):
            self.feed_urls = [
                str(u).strip() for u in configured_feeds if str(u).strip()
            ]
        else:
            self.feed_urls = []

    @staticmethod
    def _strip_html_and_collapse(raw: Optional[str]) -> str:
        no_tags = _TAG_RE.sub(" ", raw or "")
        return _WS_RE.sub(" ", no_tags).strip()

    @staticmethod
    def _local_name(tag: str) -> str:
        return tag.rsplit("}", 1)[-1].lower()

    def parse_html_page(
        self,
        html_text: str,
        page_url: str = "https://example.invalid/article",
    ) -> list[RawCollectedItem]:
        """Extract a RawCollectedItem from an HTML article page if content is present."""
        parser = _ArticleHTMLParser()
        try:
            parser.feed(html_text)
            parser.close()
        except Exception as exc:
            raise ConnectorError(
                f"[{self.source_name}] Failed parsing HTML from {page_url}: {exc}"
            ) from exc

        title = _WS_RE.sub(" ", "".join(parser.title_parts)).strip() or page_url
        body = " ".join(parser.paragraphs[:6]).strip()
        content = body or parser.meta_description
        if not content:
            return []

        return [
            RawCollectedItem(
                source=self.source_name,
                uri=page_url,
                title=title,
                content=content,
                published_at=None,
                metadata={
                    "source_kind": "web_article",
                    "feed_url": page_url,
                    "collected_at": self.utc_now_iso(),
                },
            )
        ]

    def parse_feed_xml(
        self,
        xml_text: str,
        feed_url: str = "feed://local",
        max_items: Optional[int] = None,
    ) -> list[RawCollectedItem]:
        """Parse an RSS 2.0 or Atom XML string into RawCollectedItem records."""
        limit = self.max_items if max_items is None else int(max_items)
        if limit <= 0:
            return []

        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as exc:
            raise ConnectorError(
                f"[{self.source_name}] Malformed feed XML from {feed_url}: {exc}"
            ) from exc

        entry_nodes: list[ET.Element] = []
        for elem in root.iter():
            if self._local_name(elem.tag) in {"item", "entry"}:
                entry_nodes.append(elem)

        items: list[RawCollectedItem] = []
        for idx, node in enumerate(entry_nodes):
            if len(items) >= limit:
                break

            title = ""
            content = ""
            link = ""
            published: Optional[str] = None

            for child in node:
                cname = self._local_name(child.tag)
                if cname == "title" and not title:
                    title = self._strip_html_and_collapse(child.text)
                elif (
                    cname in {"description", "summary", "encoded", "content"}
                    and not content
                ):
                    extracted_text = "".join(child.itertext())
                    content = self._strip_html_and_collapse(extracted_text)
                elif cname == "link":
                    href = (child.attrib.get("href") or "").strip()
                    txt = (child.text or "").strip()
                    if not link:
                        link = href or txt
                elif cname in {"pubdate", "published", "updated"} and not published:
                    val = (child.text or "").strip()
                    if val:
                        published = val

            if not title and not content:
                continue

            uri = link or f"{feed_url}#item-{idx}"
            norm_published = normalize_publication_date(
                published,
                logger=getattr(self, "logger", None),
                source=self.source_name,
            )
            items.append(
                RawCollectedItem(
                    source=self.source_name,
                    uri=uri,
                    title=title or uri,
                    content=content or title,
                    published_at=norm_published,
                    metadata={
                        "source_kind": "blog_or_feed",
                        "feed_url": feed_url,
                        "collected_at": self.utc_now_iso(),
                    },
                )
            )

        return items

    def fetch_feed(
        self,
        feed_url: str,
        max_items: Optional[int] = None,
    ) -> list[RawCollectedItem]:
        """Fetch and parse an RSS/Atom feed (or HTML page if fallback is enabled)."""
        payload = self.fetch_text(feed_url)
        try:
            return self.parse_feed_xml(payload, feed_url=feed_url, max_items=max_items)
        except ConnectorError:
            stripped = payload.lstrip().lower()
            if self.allow_html_fallback and (
                stripped.startswith("<!doctype html") or stripped.startswith("<html")
            ):
                return self.parse_html_page(payload, page_url=feed_url)
            raise

    def fetch_items(
        self,
        query: Optional[str] = None,
        max_items: Optional[int] = None,
        feed_urls: Optional[Iterable[str]] = None,
    ) -> list[RawCollectedItem]:
        """Fetch items across configured or explicit feed URLs, optionally filtering by query."""
        urls = list(feed_urls) if feed_urls is not None else list(self.feed_urls)
        if not urls:
            return []

        limit = self.max_items if max_items is None else int(max_items)
        if limit <= 0:
            return []

        needle = (query or "").strip().lower()
        collected: list[RawCollectedItem] = []

        for url in urls:
            if len(collected) >= limit:
                break
            entries = self.fetch_feed(url, max_items=limit)
            for entry in entries:
                if len(collected) >= limit:
                    break
                if needle:
                    haystack = f"{entry.title} {entry.content}".lower()
                    if needle not in haystack:
                        continue
                collected.append(entry)

        return collected
