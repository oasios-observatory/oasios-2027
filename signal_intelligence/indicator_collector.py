"""Shared governance-gated collector for OASIOS world indicators."""

from __future__ import annotations

from typing import Any, Callable, Optional, Sequence

from database.repositories.indicator_repository import IndicatorRepository
from signal_intelligence.connectors.shared_runtime import (
    GLOBAL_RATE_LIMITER,
    GLOBAL_RESPONSE_CACHE,
)
from signal_intelligence.connectors.source_registry import (
    SourceAccessError,
    SourceRegistry,
)

IndicatorFetcher = Callable[[dict[str, Any], SourceRegistry], list[dict[str, Any]]]

# Connectors for indicators are only registered once their source is human-reviewed in source_registry.
DEFAULT_INDICATOR_FETCHERS: dict[str, IndicatorFetcher] = {}


def collect_indicators(
    *,
    indicator_repository: IndicatorRepository,
    registry: Optional[SourceRegistry] = None,
    indicator_ids: Optional[Sequence[str]] = None,
    fetchers: Optional[dict[str, IndicatorFetcher]] = None,
    snapshot_id: Optional[str] = None,
) -> dict[str, Any]:
    """Collect observations for active, reviewed-only indicators using shared rate limiter and cache."""
    reg = registry or SourceRegistry()
    active_fetchers = fetchers if fetchers is not None else DEFAULT_INDICATOR_FETCHERS

    all_inds = indicator_repository.list_indicators(active_only=True)
    by_id = {str(i["id"]): i for i in all_inds}

    if indicator_ids:
        targets = []
        for iid in indicator_ids:
            if iid not in by_id:
                raise ValueError(f"Unknown or inactive indicator: {iid!r}")
            targets.append(by_id[iid])
    else:
        targets = all_inds

    collected: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []

    for ind in targets:
        iid = str(ind["id"])
        src = str(ind["source_id"]).strip().lower()

        try:
            entry = reg.assert_allowed(
                src, allow_conditional_if_reviewed=False, allow_unreviewed=False
            )
        except SourceAccessError as exc:
            if indicator_ids:
                raise
            blocked.append(
                {
                    "indicator_id": iid,
                    "source_id": src,
                    "status": "blocked_until_reviewed",
                    "reason": str(exc),
                }
            )
            continue

        fetcher = active_fetchers.get(iid)
        if fetcher is None:
            blocked.append(
                {
                    "indicator_id": iid,
                    "source_id": src,
                    "status": "connector_unimplemented",
                    "reason": f"No indicator connector implemented for '{iid}'.",
                }
            )
            continue

        cache_key = f"indicator:{iid}:{src}"
        cached = GLOBAL_RESPONSE_CACHE.get(cache_key)
        if isinstance(cached, list):
            obs_batch = cached
        else:
            GLOBAL_RATE_LIMITER.wait(src, entry.rate_limit_seconds)
            obs_batch = fetcher(ind, reg)
            GLOBAL_RESPONSE_CACHE.set(cache_key, obs_batch)

        created_cnt = 0
        dedup_cnt = 0
        for obs in obs_batch:
            res = indicator_repository.append_observation(
                indicator_id=iid,
                observed_at=str(obs["observed_at"]),
                period_start=str(obs["period_start"]),
                period_end=str(obs["period_end"]),
                value=float(obs["value"]),
                source_url=str(obs["source_url"]),
                snapshot_id=snapshot_id,
            )
            if res.get("created"):
                created_cnt += 1
            else:
                dedup_cnt += 1

        collected.append(
            {
                "indicator_id": iid,
                "source_id": src,
                "fetched": len(obs_batch),
                "appended": created_cnt,
                "deduplicated": dedup_cnt,
            }
        )

    return {
        "collected_count": len(collected),
        "blocked_count": len(blocked),
        "collected": collected,
        "blocked": blocked,
    }


def backfill_indicator(
    *,
    indicator_repository: IndicatorRepository,
    indicator_id: str,
    registry: Optional[SourceRegistry] = None,
    fetchers: Optional[dict[str, IndicatorFetcher]] = None,
    snapshot_id: Optional[str] = None,
) -> dict[str, Any]:
    """Backfill historical observations for one reviewed indicator (sets backfilled=1)."""
    ind = indicator_repository.get_indicator(indicator_id)
    if ind is None:
        raise ValueError(f"Unknown indicator: {indicator_id!r}")

    if str(ind.get("status") or "") == "blocked_until_reviewed":
        raise SourceAccessError(
            f"Indicator {indicator_id!r} is blocked_until_reviewed."
        )
    reg = registry or SourceRegistry()
    src = str(ind["source_id"]).strip().lower()
    entry = reg.assert_allowed(
        src, allow_conditional_if_reviewed=False, allow_unreviewed=False
    )

    active_fetchers = fetchers if fetchers is not None else DEFAULT_INDICATOR_FETCHERS
    fetcher = active_fetchers.get(indicator_id)
    if fetcher is None:
        raise ValueError(
            f"No indicator backfill connector implemented for '{indicator_id}'."
        )

    cache_key = f"indicator_backfill:{indicator_id}:{src}"
    cached = GLOBAL_RESPONSE_CACHE.get(cache_key)
    if isinstance(cached, list):
        obs_batch = cached
    else:
        GLOBAL_RATE_LIMITER.wait(src, entry.rate_limit_seconds)
        obs_batch = fetcher(ind, reg)
        GLOBAL_RESPONSE_CACHE.set(cache_key, obs_batch)

    appended = 0
    dedup = 0
    for obs in obs_batch:
        res = indicator_repository.append_observation(
            indicator_id=indicator_id,
            observed_at=str(obs["observed_at"]),
            period_start=str(obs["period_start"]),
            period_end=str(obs["period_end"]),
            value=float(obs["value"]),
            source_url=str(obs["source_url"]),
            snapshot_id=snapshot_id,
            backfilled=1,
            source_published_at=obs.get("source_published_at"),
        )
        if res.get("created"):
            appended += 1
        else:
            dedup += 1

    return {
        "indicator_id": indicator_id,
        "source_id": src,
        "backfilled": True,
        "fetched": len(obs_batch),
        "appended": appended,
        "deduplicated": dedup,
    }
