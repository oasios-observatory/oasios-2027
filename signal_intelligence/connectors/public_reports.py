"""OASIOS — Wave 2 Official Public Reports Connectors (METR, NIST, UK AISI, CAISI)."""

from __future__ import annotations

import re
from typing import Optional

from signal_intelligence.connectors.credibility import (
    tag_signal_credibility,
    to_raw_item,
)
from signal_intelligence.connectors.safe_base import SafeRegistryConnector
from signal_intelligence.scraper import RawCollectedItem

_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_LINK_RE = re.compile(
    r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', re.IGNORECASE | re.DOTALL
)
_TAG_RE = re.compile(r"<[^>]+>")


class _PublicReportBaseConnector(SafeRegistryConnector):
    """Shared HTML/RSS report extractor for official AI evaluation institutions."""

    report_index_url: str = ""
    default_query: str = "AI"

    def fetch_items(
        self,
        query: Optional[str] = None,
        max_items: Optional[int] = None,
    ) -> list[RawCollectedItem]:
        limit = max(1, min(30, int(max_items or self.max_items)))
        html = self.fetch_text(self.report_index_url)
        q = (query or "").strip().lower()

        items: list[RawCollectedItem] = []
        seen_urls: set[str] = set()
        for href, raw_anchor in _LINK_RE.findall(html):
            anchor = self.clean_text(_TAG_RE.sub(" ", raw_anchor), max_length=240)
            if len(anchor.split()) < 3:
                continue
            if q and q != "ai" and q not in anchor.lower():
                continue
            full_url = (
                href
                if href.startswith("http")
                else f"{self.report_index_url.rstrip('/')}/{href.lstrip('/')}"
            )
            if full_url in seen_urls:
                continue
            seen_urls.add(full_url)
            tagged = tag_signal_credibility(
                {
                    "title": anchor,
                    "summary": f"{self.registry_entry.display_name} public report: {anchor}",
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
            m = _TITLE_RE.search(html)
            page_title = self.clean_text(
                m.group(1) if m else self.registry_entry.display_name, max_length=200
            )
            tagged = tag_signal_credibility(
                {
                    "title": page_title,
                    "summary": self.clean_text(_TAG_RE.sub(" ", html), max_length=600),
                    "url": self.report_index_url,
                    "source": self.source_name,
                    "signal_type": "official_evaluation",
                },
                source_name=self.source_name,
                registry_entry=self.registry_entry,
            )
            items.append(to_raw_item(tagged))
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
