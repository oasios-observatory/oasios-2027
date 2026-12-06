"""OASIOS — Waves 3-5 Safe Bulk/API Signal Connectors."""

from __future__ import annotations

from typing import Optional

from signal_intelligence.connectors.credibility import (
    tag_signal_credibility,
    to_raw_item,
)
from signal_intelligence.connectors.safe_base import SafeRegistryConnector
from signal_intelligence.scraper import RawCollectedItem


class _JSONSearchConnector(SafeRegistryConnector):
    """Generic safe JSON API connector configured by endpoint and field mapping."""

    api_url: str = ""
    query_param: str = "q"
    default_query: str = "artificial intelligence"
    results_key: str = "results"

    def fetch_items(
        self,
        query: Optional[str] = None,
        max_items: Optional[int] = None,
    ) -> list[RawCollectedItem]:
        q = (query or self.default_query).strip()
        limit = max(1, min(50, int(max_items or self.max_items)))
        url = self._build_url(self.api_url, {self.query_param: q})
        payload = self.fetch_json(url)
        rows = (
            payload.get(self.results_key, [])
            if isinstance(payload, dict)
            else (payload if isinstance(payload, list) else [])
        )

        items: list[RawCollectedItem] = []
        for row in rows[:limit]:
            if not isinstance(row, dict):
                continue
            title = self.clean_text(
                str(row.get("title") or row.get("name") or row.get("id") or ""),
                max_length=300,
            )
            if not title:
                continue
            summary = self.clean_text(
                str(
                    row.get("summary")
                    or row.get("abstract")
                    or row.get("description")
                    or title
                ),
                max_length=1200,
            )
            doc_url = str(
                row.get("url") or row.get("html_url") or row.get("link") or self.api_url
            )
            tagged = tag_signal_credibility(
                {
                    "title": title,
                    "summary": summary,
                    "url": doc_url,
                    "source": self.source_name,
                    "published_at": row.get("published_at") or row.get("date"),
                    "metadata": {"wave": self.registry_entry.wave},
                },
                source_name=self.source_name,
                registry_entry=self.registry_entry,
            )
            items.append(to_raw_item(tagged))
        return items

    fetch_signals = fetch_items


# Wave 3
class EIAConnector(_JSONSearchConnector):
    source_name = "eia"
    api_url = "https://api.eia.gov/v2/electricity/retail-sales/data/"


class EurLexConnector(_JSONSearchConnector):
    source_name = "eur_lex"
    api_url = "https://eur-lex.europa.eu/search.html"


class OECDAIConnector(_JSONSearchConnector):
    source_name = "oecd_ai"
    api_url = "https://oecd.ai/api/v1/policies"


class PatentsViewConnector(_JSONSearchConnector):
    source_name = "patentsview"
    api_url = "https://search.patentsview.org/api/v1/patent/"
    results_key = "patents"


class USPTOConnector(_JSONSearchConnector):
    source_name = "uspto"
    api_url = "https://developer.uspto.gov/ibd-api/v1/application/publications"


class CongressGovConnector(_JSONSearchConnector):
    source_name = "congress_gov"
    api_url = "https://api.congress.gov/v3/bill"
    results_key = "bills"


# Wave 4
class GDELTConnector(_JSONSearchConnector):
    source_name = "gdelt"
    api_url = "https://api.gdeltproject.org/api/v2/doc/doc"
    query_param = "query"
    results_key = "articles"


class OpenReviewConnector(_JSONSearchConnector):
    source_name = "openreview"
    api_url = "https://api2.openreview.net/notes/search"
    query_param = "query"
    results_key = "notes"


# Wave 5
class CrossrefConnector(_JSONSearchConnector):
    source_name = "crossref"
    api_url = "https://api.crossref.org/works"
    query_param = "query"
    results_key = "items"


class StanfordAIIndexConnector(_JSONSearchConnector):
    source_name = "stanford_ai_index"
    api_url = "https://hai.stanford.edu/ai-index"


class USGSConnector(_JSONSearchConnector):
    source_name = "usgs"
    api_url = "https://mrdata.usgs.gov/"


class IEAConnector(_JSONSearchConnector):
    source_name = "iea"
    api_url = "https://www.iea.org/data-and-statistics"


class SemanticScholarConnector(_JSONSearchConnector):
    source_name = "semantic_scholar"
    api_url = "https://api.semanticscholar.org/graph/v1/paper/search"
    query_param = "query"
    results_key = "data"
