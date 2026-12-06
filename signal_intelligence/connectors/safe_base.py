"""Base class for governance-gated safe connectors sharing rate limiter, cache, and sanitizer."""

from __future__ import annotations

from typing import Any, Optional

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager
from signal_intelligence.connectors.base import BaseConnector
from signal_intelligence.connectors.shared_runtime import (
    GLOBAL_RATE_LIMITER,
    GLOBAL_RESPONSE_CACHE,
    sanitize_connector_text,
)
from signal_intelligence.connectors.source_registry import (
    SourceRegistry,
    SourceRegistryEntry,
)


class SafeRegistryConnector(BaseConnector):
    """Base connector that enforces SourceRegistry governance and shares limiter/cache/sanitizer."""

    allow_conditional: bool = False

    default_query: str = "artificial intelligence"

    def __init__(
        self,
        default_query: Optional[str] = None,
        config: Optional[ConfigManager] = None,
        logger_manager: Optional[LoggingManager] = None,
        registry: Optional[SourceRegistry] = None,
        **kwargs: Any,
    ) -> None:
        if default_query is not None:
            self.default_query = str(default_query)
        self.registry = registry if registry is not None else SourceRegistry()
        allow_unreviewed = bool(kwargs.pop("allow_unreviewed", False))
        self.registry_entry: SourceRegistryEntry = self.registry.assert_allowed(
            self.source_name,
            allow_conditional_if_reviewed=self.allow_conditional,
            allow_unreviewed=allow_unreviewed,
        )
        kwargs.setdefault(
            "min_request_interval", self.registry_entry.rate_limit_seconds
        )
        super().__init__(config=config, logger_manager=logger_manager, **kwargs)
        self.rate_limiter = GLOBAL_RATE_LIMITER
        self.response_cache = GLOBAL_RESPONSE_CACHE

    def fetch_text(self, url: str, headers: Optional[dict[str, str]] = None) -> str:
        cache_key = f"text:{self.source_name}:{url}"
        cached = self.response_cache.get(cache_key)
        if isinstance(cached, str):
            return cached
        self.rate_limiter.wait(self.source_name, self.registry_entry.rate_limit_seconds)
        raw = super().fetch_text(url, headers=headers)
        self.response_cache.set(cache_key, raw)
        return raw

    def fetch_json(self, url: str, headers: Optional[dict[str, str]] = None) -> Any:
        cache_key = f"json:{self.source_name}:{url}"
        cached = self.response_cache.get(cache_key)
        if cached is not None:
            return cached
        self.rate_limiter.wait(self.source_name, self.registry_entry.rate_limit_seconds)
        data = super().fetch_json(url, headers=headers)
        self.response_cache.set(cache_key, data)
        return data

    @staticmethod
    def clean_text(text: str, *, max_length: int = 4000) -> str:
        return sanitize_connector_text(text, max_length=max_length)
