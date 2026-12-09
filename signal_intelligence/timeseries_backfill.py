"""Registry-gated, rate-limited historical aggregate backfill connectors for Time-Series Workbench."""

from __future__ import annotations

import calendar
import json
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any, Callable, Optional

from signal_intelligence.connectors.shared_runtime import (
    GLOBAL_RATE_LIMITER,
    GLOBAL_RESPONSE_CACHE,
)
from signal_intelligence.connectors.source_registry import SourceRegistry

HttpGetFn = Callable[[str], str]


def _default_http_get(url: str) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "OASIOS-Observatory/1.0 (mailto:research@oasios.org)"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _month_range(start_ym: str, end_ym: str) -> list[tuple[str, str, str]]:
    """Return list of (YYYY-MM, YYYY-MM-01, YYYY-MM-DD_last) inclusive."""
    sy, sm = map(int, start_ym.split("-")[:2])
    ey, em = map(int, end_ym.split("-")[:2])
    out: list[tuple[str, str, str]] = []
    y, m = sy, sm
    while (y, m) <= (ey, em):
        last_d = calendar.monthrange(y, m)[1]
        ym = f"{y:04d}-{m:02d}"
        out.append((ym, f"{ym}-01", f"{ym}-{last_d:02d}"))
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


def _fetch_arxiv_month_count(
    query: str, p_start: str, p_end: str, http_get: HttpGetFn
) -> tuple[float, str]:
    s_compact = p_start.replace("-", "") + "0000"
    e_compact = p_end.replace("-", "") + "2359"
    full_q = f"({query}) AND submittedDate:[{s_compact} TO {e_compact}]"
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(
        {"search_query": full_q, "start": 0, "max_results": 0}
    )
    xml_text = http_get(url)
    root = ET.fromstring(xml_text)
    ns = {"opensearch": "http://a9.com/-/spec/opensearch/1.1/"}
    el = root.find("opensearch:totalResults", ns)
    val = float(el.text.strip()) if el is not None and el.text else 0.0
    return val, url


def _fetch_openalex_month_count(
    query: str, p_start: str, p_end: str, http_get: HttpGetFn
) -> tuple[float, str]:
    filt = f"from_publication_date:{p_start},to_publication_date:{p_end}"
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(
        {"search": query, "filter": filt, "per-page": 1}
    )
    data = json.loads(http_get(url))
    count = float((data.get("meta") or {}).get("count") or 0)
    return count, url


def _fetch_federal_register_month_count(
    query: str, p_start: str, p_end: str, http_get: HttpGetFn
) -> tuple[float, str]:
    url = (
        "https://www.federalregister.gov/api/v1/documents.json?"
        + urllib.parse.urlencode(
            {
                "conditions[term]": query,
                "conditions[publication_date][gte]": p_start,
                "conditions[publication_date][lte]": p_end,
                "per_page": 1,
            }
        )
    )
    data = json.loads(http_get(url))
    count = float(data.get("count") or 0)
    return count, url


def _fetch_epoch_month_count(
    query: str, p_start: str, p_end: str, http_get: HttpGetFn
) -> tuple[float, str]:
    url = "https://epoch.ai/data/notable_ai_models.csv"
    raw = http_get(url)
    import csv
    import io

    reader = csv.DictReader(io.StringIO(raw))
    cnt = 0
    q_low = query.strip().lower()
    for row in reader:
        pub = str(row.get("Publication date") or row.get("publication_date") or "")[:10]
        if not pub or pub < p_start or pub > p_end:
            continue
        if q_low and q_low not in json.dumps(row).lower():
            continue
        cnt += 1
    return float(cnt), url


BACKFILL_SOURCE_FETCHERS: dict[
    str, Callable[[str, str, str, HttpGetFn], tuple[float, str]]
] = {
    "arxiv": _fetch_arxiv_month_count,
    "openalex": _fetch_openalex_month_count,
    "federal_register": _fetch_federal_register_month_count,
    "epoch_ai": _fetch_epoch_month_count,
}


def backfill_historical_series(
    *,
    source_id: str,
    query: str,
    start_month: str,
    end_month: str,
    registry: Optional[SourceRegistry] = None,
    http_get: Optional[HttpGetFn] = None,
    rate_limiter: Any = None,
) -> list[dict[str, Any]]:
    """
    Retrieve monthly aggregate counts from a reviewed public-history source.
    Enforces SourceRegistry gate and rate limits; tags all rows mode='retrospective', backfilled=1.
    """
    src = source_id.strip().lower()
    reg = registry or SourceRegistry()
    entry = reg.assert_allowed(
        src, allow_conditional_if_reviewed=False, allow_unreviewed=False
    )
    fetcher = BACKFILL_SOURCE_FETCHERS.get(src)
    if fetcher is None:
        raise ValueError(
            f"Unsupported historical backfill source: {src!r}. "
            f"Supported: {sorted(BACKFILL_SOURCE_FETCHERS)}"
        )

    get_fn = http_get or _default_http_get
    limiter = rate_limiter or GLOBAL_RATE_LIMITER
    months = _month_range(start_month, end_month)
    observations: list[dict[str, Any]] = []

    for ym, p_start, p_end in months:
        cache_key = f"ts_backfill:{src}:{query}:{ym}"
        cached = GLOBAL_RESPONSE_CACHE.get(cache_key)
        if isinstance(cached, dict) and "value" in cached:
            val = float(cached["value"])
            src_url = str(cached["source_url"])
        else:
            limiter.wait(src, entry.rate_limit_seconds)
            val, src_url = fetcher(query, p_start, p_end, get_fn)
            GLOBAL_RESPONSE_CACHE.set(cache_key, {"value": val, "source_url": src_url})

        observations.append(
            {
                "period_start": p_start,
                "period_end": p_end,
                "observed_at": p_end,
                "value": val,
                "mode": "retrospective",
                "backfilled": 1,
                "source_url": src_url,
            }
        )
    return observations
