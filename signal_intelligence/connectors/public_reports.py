"""OASIOS — Wave 2 Official Public Reports Connectors (METR, NIST, UK AISI, CAISI)."""

from __future__ import annotations

import logging
import re
from collections import Counter
from typing import Any, Optional

from signal_intelligence.connectors.credibility import (
    classify_nav_chrome,
    load_source_independence_config,
    tag_signal_credibility,
    to_raw_item,
)
from signal_intelligence.connectors.safe_base import SafeRegistryConnector
from signal_intelligence.scraper import RawCollectedItem

_LOGGER = logging.getLogger(__name__)

_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_LINK_RE = re.compile(
    r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', re.IGNORECASE | re.DOTALL
)
_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_SCRIPT_STYLE_RE = re.compile(
    r"<(script|style|noscript)\b[^>]*>.*?</\1>",
    re.IGNORECASE | re.DOTALL,
)
_TAG_RE = re.compile(r"<[^>]+>")


def _strip_non_content_html(html: str) -> str:
    """Strip HTML comments, <script>, <style>, and <noscript> blocks before tag removal."""
    cleaned = _COMMENT_RE.sub(" ", str(html or ""))
    cleaned = _SCRIPT_STYLE_RE.sub(" ", cleaned)
    return cleaned


class _PublicReportBaseConnector(SafeRegistryConnector):
    """Shared HTML/RSS report extractor for official AI evaluation institutions."""

    report_index_url: str = ""
    default_query: str = "AI"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.last_run_stats: dict[str, Any] = {
            "links_seen": 0,
            "rejected_by_reason": {},
            "kept": 0,
        }

    def fetch_items(
        self,
        query: Optional[str] = None,
        max_items: Optional[int] = None,
    ) -> list[RawCollectedItem]:
        limit = max(1, min(30, int(max_items or self.max_items)))
        html = self.fetch_text(self.report_index_url)
        q = (query or "").strip().lower()
        filter_cfg = (
            load_source_independence_config().get("public_reports_filter") or {}
        )
        index_urls = (self.report_index_url,) if self.report_index_url else ()

        items: list[RawCollectedItem] = []
        seen_urls: set[str] = set()
        raw_links = _LINK_RE.findall(_strip_non_content_html(html))
        links_seen = 0
        rejected_by_reason: Counter[str] = Counter()

        for href, raw_anchor in raw_links:
            links_seen += 1
            href_clean = href.strip()
            anchor = self.clean_text(
                _TAG_RE.sub(" ", _strip_non_content_html(raw_anchor)), max_length=240
            )
            if not href_clean or href_clean.startswith("#"):
                rejected_by_reason["url_fragment"] += 1
                continue
            full_url = (
                href_clean
                if href_clean.startswith("http")
                else f"{self.report_index_url.rstrip('/')}/{href_clean.lstrip('/')}"
            )
            summary_text = f"{self.registry_entry.display_name} public report: {anchor}"
            is_nav, reason, _ = classify_nav_chrome(
                title=anchor,
                url=full_url,
                source_name=self.source_name,
                content=summary_text,
                filter_cfg=filter_cfg,
                index_urls=index_urls,
            )
            if is_nav:
                rejected_by_reason[reason] += 1
                continue
            if q and q != "ai" and q not in anchor.lower():
                rejected_by_reason["query_mismatch"] += 1
                continue
            if full_url in seen_urls:
                rejected_by_reason["duplicate_url"] += 1
                continue
            seen_urls.add(full_url)
            tagged = tag_signal_credibility(
                {
                    "title": anchor,
                    "summary": summary_text,
                    "url": full_url,
                    "source": self.source_name,
                    "signal_type": "official_evaluation",
                },
                source_name=self.source_name,
                registry_entry=self.registry_entry,
            )
            items.append(to_raw_item(tagged))
            if len(items) >= limit:
                break

        if not items:
            stripped_html = _strip_non_content_html(html)
            m = _TITLE_RE.search(stripped_html)
            page_title = self.clean_text(
                m.group(1) if m else self.registry_entry.display_name, max_length=200
            )
            page_summary = self.clean_text(
                _TAG_RE.sub(" ", stripped_html), max_length=600
            )
            is_nav, reason, _ = classify_nav_chrome(
                title=page_title,
                url=self.report_index_url,
                source_name=self.source_name,
                content=page_summary,
                filter_cfg=filter_cfg,
                index_urls=index_urls,
            )
            if not is_nav and (not q or q == "ai" or q in page_title.lower()):
                tagged = tag_signal_credibility(
                    {
                        "title": page_title,
                        "summary": page_summary,
                        "url": self.report_index_url,
                        "source": self.source_name,
                        "signal_type": "official_evaluation",
                    },
                    source_name=self.source_name,
                    registry_entry=self.registry_entry,
                )
                items.append(to_raw_item(tagged))
            elif is_nav and not raw_links:
                rejected_by_reason[reason] += 1

        self.last_run_stats = {
            "links_seen": links_seen,
            "rejected_by_reason": dict(sorted(rejected_by_reason.items())),
            "kept": len(items),
        }
        if links_seen > 0 and len(items) == 0:
            _LOGGER.warning(
                "Public report connector %s rejected all %d link(s) on %s: %s",
                self.source_name,
                links_seen,
                self.report_index_url,
                self.last_run_stats["rejected_by_reason"],
            )
        else:
            _LOGGER.info(
                "Public report connector %s stats: links_seen=%d kept=%d rejected=%s",
                self.source_name,
                links_seen,
                len(items),
                self.last_run_stats["rejected_by_reason"],
            )
        return items

    fetch_signals = fetch_items


class METRConnector(_PublicReportBaseConnector):
    source_name = "metr"
    report_index_url = "https://metr.org/research"


class NISTConnector(_PublicReportBaseConnector):
    source_name = "nist"
    report_index_url = "https://www.nist.gov/artificial-intelligence"


class UKAISIConnector(_PublicReportBaseConnector):
    source_name = "uk_aisi"
    report_index_url = "https://www.aisi.gov.uk/work"


class CAISIConnector(_PublicReportBaseConnector):
    source_name = "caisi"
    report_index_url = "https://www.nist.gov/aisi"
