"""Scheduled signal collection strictly limited to human-reviewed OPEN sources."""

from __future__ import annotations

import logging
import sys
import time
from datetime import datetime, timezone
from typing import Any, Callable, Optional, Sequence

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager
from database.repositories.collection_repository import CollectionRepository
from database.repositories.signal_repository import SignalRepository
from signal_intelligence.connectors.arxiv import ArXivConnector
from signal_intelligence.connectors.epoch_ai import EpochAIConnector
from signal_intelligence.connectors.extended_sources import (
    CongressGovConnector,
    CrossrefConnector,
    EIAConnector,
    EurLexConnector,
    GDELTConnector,
    IEAConnector,
    OECDAIConnector,
    OpenReviewConnector,
    PatentsViewConnector,
    SemanticScholarConnector,
    StanfordAIIndexConnector,
    USGSConnector,
    USPTOConnector,
)
from signal_intelligence.connectors.federal_register import FederalRegisterConnector
from signal_intelligence.connectors.feeds import FeedConnector
from signal_intelligence.connectors.github import GitHubConnector
from signal_intelligence.connectors.huggingface import HuggingFaceConnector
from signal_intelligence.connectors.openalex import OpenAlexConnector
from signal_intelligence.connectors.public_reports import (
    CAISIConnector,
    METRConnector,
    NISTConnector,
    UKAISIConnector,
)
from signal_intelligence.connectors.sec_edgar import SECEdgarConnector
from signal_intelligence.connectors.source_registry import (
    SourceAccessError,
    SourceRegistry,
)
from signal_intelligence.connectors.wikipedia_pageviews import (
    WikipediaPageviewsConnector,
)
from signal_intelligence.signal_manager import SignalIntelligenceManager

ConnectorFactory = Callable[[ConfigManager, LoggingManager, SourceRegistry], Any]

DEFAULT_CONNECTOR_FACTORIES: dict[str, ConnectorFactory] = {
    "arxiv": lambda cfg, log, reg: ArXivConnector(config=cfg, logger_manager=log),
    "github": lambda cfg, log, reg: GitHubConnector(config=cfg, logger_manager=log),
    "huggingface": lambda cfg, log, reg: HuggingFaceConnector(
        config=cfg, logger_manager=log
    ),
    "tech_feed": lambda cfg, log, reg: FeedConnector(config=cfg, logger_manager=log),
    "policy_feed": lambda cfg, log, reg: FeedConnector(config=cfg, logger_manager=log),
    "openalex": lambda cfg, log, reg: OpenAlexConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "epoch_ai": lambda cfg, log, reg: EpochAIConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "federal_register": lambda cfg, log, reg: FederalRegisterConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "sec_edgar": lambda cfg, log, reg: SECEdgarConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "wikipedia_pageviews": lambda cfg, log, reg: WikipediaPageviewsConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "metr": lambda cfg, log, reg: METRConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "nist": lambda cfg, log, reg: NISTConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "uk_aisi": lambda cfg, log, reg: UKAISIConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "caisi": lambda cfg, log, reg: CAISIConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "eia": lambda cfg, log, reg: EIAConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "eur_lex": lambda cfg, log, reg: EurLexConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "oecd_ai": lambda cfg, log, reg: OECDAIConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "patentsview": lambda cfg, log, reg: PatentsViewConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "uspto": lambda cfg, log, reg: USPTOConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "congress_gov": lambda cfg, log, reg: CongressGovConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "gdelt": lambda cfg, log, reg: GDELTConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "openreview": lambda cfg, log, reg: OpenReviewConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "crossref": lambda cfg, log, reg: CrossrefConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "stanford_ai_index": lambda cfg, log, reg: StanfordAIIndexConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "usgs": lambda cfg, log, reg: USGSConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "iea": lambda cfg, log, reg: IEAConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
    "semantic_scholar": lambda cfg, log, reg: SemanticScholarConnector(
        config=cfg, logger_manager=log, registry=reg
    ),
}


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def get_reviewed_collectible_sources(registry: SourceRegistry) -> list[str]:
    """Return sorted source_ids that are OPEN, reviewed with review_date & reviewer, and metadata_allowed."""
    ready: list[str] = []
    for sid, entry in sorted(registry.all_entries().items()):
        if (
            entry.access_class == "OPEN"
            and entry.reviewed
            and entry.review_date
            and entry.reviewer
            and entry.metadata_allowed
            and sid in DEFAULT_CONNECTOR_FACTORIES
        ):
            ready.append(sid)
    return ready


def collect_reviewed_sources(
    *,
    signal_repository: SignalRepository,
    collection_repository: CollectionRepository,
    config: Optional[ConfigManager] = None,
    logger_manager: Optional[LoggingManager] = None,
    registry: Optional[SourceRegistry] = None,
    sources: Optional[Sequence[str]] = None,
    query: str = "artificial intelligence",
    max_items: int = 10,
    anomaly_factor: float = 2.0,
    connector_factories: Optional[dict[str, ConnectorFactory]] = None,
    sleep_fn: Optional[Callable[[float], None]] = None,
) -> dict[str, Any]:
    """Run scheduled collection strictly on reviewed OPEN sources; refuses unreviewed or excluded sources."""
    cfg = config or ConfigManager()
    log_mgr = logger_manager or LoggingManager(config_manager=cfg)
    reg = registry or SourceRegistry()
    factories = connector_factories or DEFAULT_CONNECTOR_FACTORIES

    if sources:
        target_sources = [str(s).strip().lower() for s in sources if str(s).strip()]
        # Strictly enforce reviewed-only gate (allow_unreviewed is NEVER permitted here)
        for sid in target_sources:
            reg.assert_allowed(
                sid, allow_conditional_if_reviewed=False, allow_unreviewed=False
            )
    else:
        target_sources = get_reviewed_collectible_sources(reg)

    sig_mgr = SignalIntelligenceManager(
        signal_repository=signal_repository,
        config=cfg,
        logger_manager=log_mgr,
    )

    runs: list[dict[str, Any]] = []
    alerts_created: list[dict[str, Any]] = []
    warnings_list: list[dict[str, str]] = []
    _sleep = sleep_fn or time.sleep
    _mod_logger = logging.getLogger(__name__)
    _app_logger = log_mgr.get_logger("application")

    for idx, sid in enumerate(target_sources):
        entry = reg.assert_allowed(
            sid, allow_conditional_if_reviewed=False, allow_unreviewed=False
        )
        if not str(getattr(entry, "terms_url", None) or "").strip():
            warn_msg = f"Source '{sid}' has no terms_url recorded in source_registry."
            _mod_logger.warning(warn_msg)
            _app_logger.warning(warn_msg)
            print(f"WARNING: {warn_msg}", file=sys.stderr)
            warnings_list.append({"source_id": sid, "warning": warn_msg})

        started_at = _utc_now_iso()
        items_fetched = 0
        items_kept = 0
        items_rejected = 0
        duplicates_count = 0
        rejection_reasons: dict[str, int] = {}
        rate_limit_events = 0
        error_text: Optional[str] = None

        try:
            factory = factories.get(sid)
            if factory is None:
                raise ValueError(f"No connector registered for source {sid!r}.")
            connector = factory(cfg, log_mgr, reg)
            rate_limit_sec = float(getattr(entry, "rate_limit_seconds", 0.0) or 0.0)
            if rate_limit_sec > 0.0:
                if hasattr(connector, "min_request_interval"):
                    current_interval = float(
                        getattr(connector, "min_request_interval", 0.0) or 0.0
                    )
                    connector.min_request_interval = max(
                        current_interval, rate_limit_sec
                    )
                if idx > 0:
                    _sleep(rate_limit_sec)
            raw_items = connector.fetch_signals(query=query, max_items=max_items)
            items_fetched = len(raw_items)
            rate_limit_events = int(getattr(connector, "rate_limit_events", 0) or 0)
            conn_stats = getattr(connector, "last_run_stats", None)
            if isinstance(conn_stats, dict):
                for r_key, r_cnt in (
                    conn_stats.get("rejected_by_reason") or {}
                ).items():
                    if int(r_cnt) > 0:
                        k = f"nav_filter:{r_key}"
                        rejection_reasons[k] = rejection_reasons.get(k, 0) + int(r_cnt)
                        items_rejected += int(r_cnt)

            records = [
                item.to_dict() if hasattr(item, "to_dict") else dict(item)
                for item in raw_items
            ]
            if records:
                existing_signals = signal_repository.get_all(
                    include_excluded=True, reviewed_only=False
                )
                existing_ids = {str(s["id"]) for s in existing_signals}
                proc = sig_mgr.process_records(
                    records,
                    reference_signals=existing_signals,
                    persist=True,
                )
                persisted_sigs = proc.get("signals") or []
                if int(proc.get("persisted_count", 0)) == 0:
                    items_kept = 0
                else:
                    items_kept = sum(
                        1
                        for s in persisted_sigs
                        if str(s.get("id")) not in existing_ids
                    )
                unique_cnt = int(proc.get("unique_count", 0))
                duplicates_count = max(0, items_fetched - items_kept)
                rejected_in_pipeline = max(0, items_fetched - unique_cnt)
                items_rejected += rejected_in_pipeline
                if rejected_in_pipeline > 0:
                    rejection_reasons["near_duplicate_or_filtered"] = (
                        rejected_in_pipeline
                    )
        except SourceAccessError:
            raise
        except Exception as exc:
            error_text = str(exc)

        ended_at = _utc_now_iso()
        run_row = collection_repository.record_collection_run(
            source_id=sid,
            started_at=started_at,
            ended_at=ended_at,
            items_fetched=items_fetched,
            items_kept=items_kept,
            items_rejected=items_rejected,
            rejection_reasons=rejection_reasons,
            duplicates_count=duplicates_count,
            rate_limit_events=rate_limit_events,
            error_text=error_text,
            review_status_at_run=reg.review_status_for(sid),
            access_class_at_run=entry.access_class,
        )
        runs.append(run_row)
        run_id = str(run_row["run_id"])

        if error_text is not None:
            alerts_created.append(
                collection_repository.create_alert(
                    run_id=run_id,
                    source_id=sid,
                    alert_type="error_run",
                    severity="error",
                    message=f"Collection failed for '{sid}': {error_text}",
                    details={"error_text": error_text},
                )
            )
        elif items_fetched == 0:
            alerts_created.append(
                collection_repository.create_alert(
                    run_id=run_id,
                    source_id=sid,
                    alert_type="zero_items",
                    severity="warning",
                    message=f"Zero items fetched for reviewed source '{sid}'.",
                    details={"query": query, "max_items": max_items},
                )
            )

        # Check weekly coverage anomaly for this source
        cov_rows = [
            c
            for c in collection_repository.get_weekly_coverage(
                weeks=1, anomaly_factor=anomaly_factor
            )
            if c["source_id"] == sid
        ]
        if (
            cov_rows
            and cov_rows[0].get("anomaly_flag")
            and cov_rows[0].get("trailing_4w_median") is not None
        ):
            alerts_created.append(
                collection_repository.create_alert(
                    run_id=run_id,
                    source_id=sid,
                    alert_type="coverage_anomaly",
                    severity="warning",
                    message=f"Coverage anomaly for '{sid}' in {cov_rows[0]['iso_week']}: {cov_rows[0]['anomaly_reason']}",
                    details=cov_rows[0],
                )
            )

    return {
        "sources_run": target_sources,
        "runs_count": len(runs),
        "alerts_created_count": len(alerts_created),
        "warnings_count": len(warnings_list),
        "warnings": warnings_list,
        "runs": runs,
        "alerts": alerts_created,
    }
