"""
OASIOS — Base Source Connector
============================================================
Common contracts, fetch exceptions, ethical HTTP controls (robots.txt,
per-host request pacing, bounded retries with Retry-After), and
standard-library helpers for external weak-signal collection.
"""

from __future__ import annotations

import json
import logging
import time
from abc import ABC, abstractmethod
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager, logging_manager
from signal_intelligence.scraper import RawCollectedItem

_DATE_LOGGER = logging.getLogger(__name__)


def normalize_publication_date(
    raw: Optional[str],
    *,
    logger: Optional[Any] = None,
    source: Optional[str] = None,
) -> str:
    """Normalize a publication_date string to ISO 8601 UTC, or '' on empty/unparseable.

    Supports ISO 8601 (date-only, 'Z', timezone offsets, naive) and RFC-822/2822
    date strings. Unparseable non-empty values emit a warning and return ''
    without guessing.
    """
    if raw is None:
        return ""
    s = str(raw).strip()
    if not s:
        return ""

    dt: Optional[datetime] = None

    # 1. ISO 8601 date-only (Python 3.10 compatibility: date.fromisoformat)
    if len(s) == 10 and s[4:5] == "-" and s[7:8] == "-":
        try:
            d = date.fromisoformat(s)
            dt = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
        except ValueError:
            dt = None

    # 2. ISO 8601 datetime (normalize trailing Z/z for Python 3.10 compatibility)
    if dt is None:
        iso_candidate = s[:-1] + "+00:00" if s[-1] in ("Z", "z") else s
        try:
            dt = datetime.fromisoformat(iso_candidate)
        except ValueError:
            dt = None

    # 3. RFC-822 / RFC-2822 (e.g., "Wed, 21 Oct 2026 12:00:20 GMT")
    if dt is None:
        try:
            parsed = parsedate_to_datetime(s)
            if isinstance(parsed, datetime):
                dt = parsed
        except (TypeError, ValueError, IndexError, OverflowError):
            dt = None

    if dt is None:
        src_tag = f"[{source}] " if source else ""
        msg = f"{src_tag}Unparseable publication_date {s!r}; storing empty string."
        _DATE_LOGGER.warning(msg)
        if logger is not None and hasattr(logger, "warning"):
            try:
                logger.warning(msg)
            except Exception:
                pass
        return ""

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat()


class ConnectorError(Exception):
    """Raised when an external source connector fails to fetch or parse data."""


class BaseConnector(ABC):
    """Abstract base class for polite, deterministic external signal connectors."""

    source_name: str = "external_source"
    default_user_agent: str = "OASIOS-Observatory/0.1 (research@oasios.org)"
    default_min_interval: float = 1.0

    def __init__(
        self,
        config: Optional[ConfigManager] = None,
        logger_manager: Optional[LoggingManager] = None,
        timeout: Optional[float] = None,
        max_items: Optional[int] = None,
        user_agent: Optional[str] = None,
        respect_robots: Optional[bool] = None,
        min_request_interval: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> None:
        self.config = config if config is not None else ConfigManager()
        self.logger_manager = (
            logger_manager if logger_manager is not None else logging_manager
        )
        self.logger = self.logger_manager.get_logger("application")

        self.timeout = float(
            timeout
            if timeout is not None
            else self.config.get("signals.connector_timeout_seconds", 10.0)
        )
        self.max_items = int(
            max_items
            if max_items is not None
            else self.config.get("signals.connector_max_items", 25)
        )
        self.user_agent = (
            user_agent
            if user_agent is not None
            else str(
                self.config.get("signals.connector_user_agent", self.default_user_agent)
            )
        )
        self.respect_robots = bool(
            respect_robots
            if respect_robots is not None
            else self.config.get("signals.respect_robots", True)
        )
        self.min_request_interval = float(
            min_request_interval
            if min_request_interval is not None
            else self.config.get(
                f"signals.{self.source_name}_min_interval_seconds",
                self.config.get(
                    "signals.min_request_interval_seconds",
                    self.default_min_interval,
                ),
            )
        )
        self.max_retries = int(
            max_retries
            if max_retries is not None
            else self.config.get("signals.connector_max_retries", 2)
        )

        self._robots_cache: dict[str, Optional[RobotFileParser]] = {}
        self._last_request_at: dict[str, float] = {}

    @staticmethod
    def utc_now_iso() -> str:
        return datetime.now(timezone.utc).isoformat()

    def _build_url(self, base_url: str, params: Optional[dict[str, Any]] = None) -> str:
        if not params:
            return base_url
        filtered = {k: v for k, v in params.items() if v is not None}
        if not filtered:
            return base_url
        sep = "&" if "?" in base_url else "?"
        return f"{base_url}{sep}{urlencode(filtered)}"

    def _get_robots_parser(self, parsed_url: Any) -> Optional[RobotFileParser]:
        host_key = f"{parsed_url.scheme}://{parsed_url.netloc}"
        if host_key in self._robots_cache:
            return self._robots_cache[host_key]

        robots_url = f"{host_key}/robots.txt"
        parser = RobotFileParser()
        parser.set_url(robots_url)
        try:
            req = Request(
                robots_url,
                headers={"User-Agent": self.user_agent},
                method="GET",
            )
            with urlopen(req, timeout=self.timeout) as resp:
                charset = resp.headers.get_content_charset() or "utf-8"
                lines = resp.read().decode(charset, errors="replace").splitlines()
            parser.parse(lines)
            self._robots_cache[host_key] = parser
        except Exception as exc:
            self.logger.debug(
                "[%s] Unable to load robots.txt from %s (%s); defaulting to allow.",
                self.source_name,
                robots_url,
                exc,
            )
            self._robots_cache[host_key] = None
        return self._robots_cache[host_key]

    def _is_allowed_by_robots(self, target_url: str) -> bool:
        if not self.respect_robots:
            return True
        parsed = urlparse(target_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return True
        parser = self._get_robots_parser(parsed)
        if parser is None:
            return True
        return parser.can_fetch(self.user_agent, target_url)

    def _pace_host(self, target_url: str) -> None:
        if self.min_request_interval <= 0:
            return
        host = urlparse(target_url).netloc or "_default"
        now = time.monotonic()
        last = self._last_request_at.get(host)
        if last is not None:
            elapsed = now - last
            if elapsed < self.min_request_interval:
                time.sleep(self.min_request_interval - elapsed)
        self._last_request_at[host] = time.monotonic()

    @staticmethod
    def _retry_after_seconds(exc: HTTPError, attempt: int) -> float:
        retry_after = exc.headers.get("Retry-After") if exc.headers else None
        if retry_after:
            try:
                return max(0.0, min(float(retry_after.strip()), 30.0))
            except ValueError:
                pass
        return min(1.0 * (2**attempt), 10.0)

    def fetch_text(
        self,
        url: str,
        params: Optional[dict[str, Any]] = None,
        headers: Optional[dict[str, str]] = None,
    ) -> str:
        """Fetch UTF-8 text politely from an HTTP/HTTPS endpoint."""
        target_url = self._build_url(url, params=params)
        if not self._is_allowed_by_robots(target_url):
            raise ConnectorError(
                f"[{self.source_name}] Disallowed by robots.txt for {target_url}"
            )

        req_headers = {
            "User-Agent": self.user_agent,
            "Accept": "*/*",
        }
        if headers:
            req_headers.update(headers)

        request = Request(target_url, headers=req_headers, method="GET")
        attempts = max(0, self.max_retries) + 1

        for attempt in range(attempts):
            self._pace_host(target_url)
            try:
                with urlopen(request, timeout=self.timeout) as response:
                    charset = response.headers.get_content_charset() or "utf-8"
                    payload = response.read()
                    return payload.decode(charset, errors="replace")
            except HTTPError as exc:
                retryable = exc.code == 429 or 500 <= exc.code < 600
                if retryable and attempt < attempts - 1:
                    delay = self._retry_after_seconds(exc, attempt)
                    self.logger.warning(
                        "[%s] HTTP %s on %s; retrying in %.2fs.",
                        self.source_name,
                        exc.code,
                        target_url,
                        delay,
                    )
                    time.sleep(delay)
                    continue
                raise ConnectorError(
                    f"[{self.source_name}] HTTP {exc.code} fetching {target_url}: {exc.reason}"
                ) from exc
            except URLError as exc:
                if attempt < attempts - 1:
                    time.sleep(min(1.0 * (2**attempt), 10.0))
                    continue
                raise ConnectorError(
                    f"[{self.source_name}] Network error fetching {target_url}: {exc.reason}"
                ) from exc
            except TimeoutError as exc:
                if attempt < attempts - 1:
                    time.sleep(min(1.0 * (2**attempt), 10.0))
                    continue
                raise ConnectorError(
                    f"[{self.source_name}] Timeout fetching {target_url}"
                ) from exc
            except OSError as exc:
                raise ConnectorError(
                    f"[{self.source_name}] I/O error fetching {target_url}: {exc}"
                ) from exc

        raise ConnectorError(f"[{self.source_name}] Exhausted retries for {target_url}")

    def fetch_json(
        self,
        url: str,
        params: Optional[dict[str, Any]] = None,
        headers: Optional[dict[str, str]] = None,
    ) -> Any:
        """Fetch and decode JSON from an HTTP/HTTPS endpoint."""
        raw_text = self.fetch_text(url=url, params=params, headers=headers)
        try:
            return json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ConnectorError(
                f"[{self.source_name}] Invalid JSON response from {url}: {exc}"
            ) from exc

    @abstractmethod
    def fetch_items(
        self,
        query: Optional[str] = None,
        max_items: Optional[int] = None,
    ) -> list[RawCollectedItem]:
        """Collect raw items from the underlying source."""
