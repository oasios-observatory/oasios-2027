"""OASIOS — SEC EDGAR AI Risk & Compute Investment Connector."""

from __future__ import annotations

from typing import Any, Optional

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager
from signal_intelligence.connectors.credibility import (
    tag_signal_credibility,
    to_raw_item,
)
from signal_intelligence.connectors.safe_base import SafeRegistryConnector
from signal_intelligence.scraper import RawCollectedItem


class SECEdgarConnector(SafeRegistryConnector):
    """Collects corporate AI capability, compute capex, and risk disclosures from SEC EDGAR."""

    source_name: str = "sec_edgar"
    API_URL: str = "https://efts.sec.gov/LATEST/search-index"

    def __init__(
        self,
        default_query: str = "artificial intelligence superintelligence",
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
        q = (query or self.default_query).strip()
        limit = max(1, min(50, int(max_items or self.max_items)))
        url = self._build_url(self.API_URL, {"q": f'"{q}"', "from": 0, "size": limit})
        payload = self.fetch_json(url)
        hits = (
            ((payload.get("hits") or {}).get("hits") or [])
            if isinstance(payload, dict)
            else []
        )

        items: list[RawCollectedItem] = []
        for hit in hits[:limit]:
            if not isinstance(hit, dict):
                continue
            src = hit.get("_source") or {}
            display_names = src.get("display_names") or []
            company = (
                str(display_names[0])
                if display_names
                else str(src.get("entity_name") or "SEC Registrant")
            )
            form = str(src.get("form") or "10-K")
            file_date = src.get("file_date")
            adsh = str(src.get("adsh") or hit.get("_id") or "")
            title = f"{company} ({form}) AI Filing"
            summary = f"SEC EDGAR {form} disclosure by {company} matching '{q}' (filed {file_date or 'unknown'})."
            filing_url = (
                f"https://www.sec.gov/Archives/edgar/data/{adsh.replace('-', '')}"
                if adsh
                else "https://www.sec.gov/edgar/searchedgar/companysearch"
            )

            tagged = tag_signal_credibility(
                {
                    "title": title,
                    "summary": summary,
                    "url": filing_url,
                    "source": self.source_name,
                    "signal_type": "economic_filing",
                    "published_at": file_date,
                    "metadata": {"form": form, "adsh": adsh, "company": company},
                },
                source_name=self.source_name,
                registry_entry=self.registry_entry,
            )
            items.append(to_raw_item(tagged))
        return items

    fetch_signals = fetch_items
