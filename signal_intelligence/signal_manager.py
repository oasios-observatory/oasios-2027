"""
OASIOS — Signal Intelligence Manager
============================================================
Coordinates weak signal collection, extraction, normalization,
near-duplicate filtering, classification, relevance scoring,
trend detection, and SignalRepository persistence.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable, Optional, Sequence

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager, logging_manager
from database.database import Database
from database.repositories.parameter_repository import ParameterRepository
from database.repositories.scenario_repository import ScenarioRepository
from database.repositories.signal_repository import SignalRepository
from signal_intelligence.connectors.base import normalize_publication_date
from signal_intelligence.connectors.source_registry import SourceRegistry
from signal_intelligence.duplicate_detector import NearDuplicateDetector
from signal_intelligence.relevance_scorer import RelevanceScorer
from signal_intelligence.scraper import RawCollectedItem, SignalScraper
from signal_intelligence.signal_analyzer import SignalAnalysisSummary, SignalAnalyzer
from signal_intelligence.signal_classifier import SignalClassifier
from signal_intelligence.signal_extractor import SignalExtractor
from signal_intelligence.signal_normalizer import SignalNormalizer
from signal_intelligence.trend_detector import DetectedTrend, TrendDetector


class SignalIntelligenceManager:
    """High-level coordinator for Signal Intelligence workflows."""

    def __init__(
        self,
        database: Optional[Database] = None,
        signal_repository: Optional[SignalRepository] = None,
        parameter_repository: Optional[ParameterRepository] = None,
        scenario_repository: Optional[ScenarioRepository] = None,
        config: Optional[ConfigManager] = None,
        logger_manager: Optional[LoggingManager] = None,
        scraper: Optional[SignalScraper] = None,
        extractor: Optional[SignalExtractor] = None,
        normalizer: Optional[SignalNormalizer] = None,
        duplicate_detector: Optional[NearDuplicateDetector] = None,
        classifier: Optional[SignalClassifier] = None,
        relevance_scorer: Optional[RelevanceScorer] = None,
        analyzer: Optional[SignalAnalyzer] = None,
        trend_detector: Optional[TrendDetector] = None,
    ) -> None:
        self.config = config if config is not None else ConfigManager()
        self.logger_manager = (
            logger_manager if logger_manager is not None else logging_manager
        )
        self.logger = self.logger_manager.get_logger("application")

        self.database = database
        self.repository: Optional[SignalRepository] = (
            signal_repository
            if signal_repository is not None
            else (SignalRepository(database) if database is not None else None)
        )
        self.parameter_repository: Optional[ParameterRepository] = (
            parameter_repository
            if parameter_repository is not None
            else (ParameterRepository(database) if database is not None else None)
        )
        self.scenario_repository: Optional[ScenarioRepository] = (
            scenario_repository
            if scenario_repository is not None
            else (ScenarioRepository(database) if database is not None else None)
        )

        self.scraper = (
            scraper
            if scraper is not None
            else SignalScraper(config=self.config, logger_manager=self.logger_manager)
        )
        self.extractor = (
            extractor
            if extractor is not None
            else SignalExtractor(logger_manager=self.logger_manager)
        )
        self.normalizer = (
            normalizer
            if normalizer is not None
            else SignalNormalizer(config=self.config)
        )
        self.duplicate_detector = (
            duplicate_detector
            if duplicate_detector is not None
            else NearDuplicateDetector(config=self.config)
        )
        self.classifier = (
            classifier
            if classifier is not None
            else SignalClassifier(config=self.config)
        )
        self.relevance_scorer = (
            relevance_scorer
            if relevance_scorer is not None
            else RelevanceScorer(config=self.config)
        )
        self.analyzer = (
            analyzer if analyzer is not None else SignalAnalyzer(config=self.config)
        )
        self.trend_detector = (
            trend_detector
            if trend_detector is not None
            else TrendDetector(config=self.config)
        )

    def process_records(
        self,
        records: Iterable[dict[str, Any]],
        default_source: str = "manual_feed",
        signal_type: Optional[str] = None,
        reference_signals: Optional[Sequence[dict[str, Any]]] = None,
        persist: bool = True,
    ) -> dict[str, Any]:
        """Run full deterministic batch processing on raw record dictionaries."""
        with self.logger_manager.track_execution(
            "signal_intelligence.process_records",
            logger_name="application",
        ):
            raw_items: list[RawCollectedItem] = self.scraper.collect_from_records(
                records=records,
                default_source=default_source,
            )
            extracted = self.extractor.extract_batch(
                items=raw_items,
                signal_type=signal_type,
            )
            normalized = self.normalizer.normalize_batch(extracted)
            unique_candidates, near_duplicates = (
                self.duplicate_detector.filter_duplicates(
                    candidates=normalized,
                    reference_signals=reference_signals,
                )
            )
            classified = self.classifier.classify_batch(
                unique_candidates, apply_to_records=True
            )
            scored = self.relevance_scorer.score_batch(
                classified, apply_to_records=True
            )

            persisted_records: list[dict[str, Any]] = []
            seen_ids: set[str] = set()
            exact_duplicates_skipped = 0

            if persist and self.repository is not None:
                registry = SourceRegistry()
                for sig in scored:
                    meta = dict(sig.get("metadata") or {})
                    source_url = meta.get("source_uri")
                    pub_date = normalize_publication_date(
                        meta.get("published_at"),
                        logger=getattr(self, "logger", None),
                        source=str(sig.get("source") or ""),
                    )
                    col_date = meta.get("collected_at")
                    review_status = meta.get(
                        "review_status_at_collection"
                    ) or registry.review_status_for(str(sig.get("source") or ""))

                    created = self.repository.create(
                        title=sig["title"],
                        description=sig.get("description"),
                        source_name=sig.get("source"),
                        source_url=source_url,
                        publication_date=pub_date,
                        collection_date=col_date,
                        signal_type=sig.get("signal_type"),
                        classification=sig.get("classification"),
                        relevance_score=sig.get("relevance_score"),
                        classification_confidence=meta.get("classification_confidence"),
                        content=sig.get("content"),
                        metadata=meta,
                        review_status_at_collection=review_status,
                    )
                    if created["id"] in seen_ids:
                        exact_duplicates_skipped += 1
                    else:
                        seen_ids.add(created["id"])
                        persisted_records.append(created)

            active_records = persisted_records if persisted_records else scored
            summary: SignalAnalysisSummary = self.analyzer.analyze(active_records)
            trends: list[DetectedTrend] = self.trend_detector.detect_trends(
                active_records
            )

            return {
                "collected_count": len(raw_items),
                "extracted_count": len(extracted),
                "unique_count": len(scored),
                "near_duplicate_count": len(near_duplicates),
                "exact_duplicate_skipped": exact_duplicates_skipped,
                "persisted_count": len(persisted_records),
                "signals": active_records,
                "near_duplicates": near_duplicates,
                "analysis": summary.to_dict(),
                "trends": [t.to_dict() for t in trends],
            }

    def process_file(
        self,
        file_path: str | Path,
        default_source: Optional[str] = None,
        signal_type: Optional[str] = None,
        persist: bool = True,
    ) -> dict[str, Any]:
        """Collect and process signals from a JSON or JSONL file."""
        raw_items = self.scraper.collect_from_file(
            file_path=file_path,
            default_source=default_source,
        )
        raw_dicts = [item.to_dict() for item in raw_items]
        return self.process_records(
            records=raw_dicts,
            default_source=default_source or Path(file_path).name,
            signal_type=signal_type,
            persist=persist,
        )

    def link_to_parameter_set(
        self,
        parameter_set_id: str,
        signal_ids: Sequence[str],
        influence_weight: Optional[float] = 1.0,
        influence_description: Optional[str] = None,
    ) -> int:
        """Associate persisted signals with a parameter set via ParameterRepository."""
        if self.parameter_repository is None:
            raise RuntimeError(
                "ParameterRepository is not configured on SignalIntelligenceManager."
            )
        linked = 0
        for sid in signal_ids:
            self.parameter_repository.add_signal(
                parameter_set_id=parameter_set_id,
                signal_id=sid,
                influence_description=influence_description,
                influence_weight=influence_weight,
            )
            linked += 1
        return linked

    def link_to_scenario(
        self,
        scenario_id: str,
        signal_ids: Sequence[str],
        relationship_description: Optional[str] = None,
    ) -> int:
        """Associate persisted signals with a scenario via ScenarioRepository."""
        if self.scenario_repository is None:
            raise RuntimeError(
                "ScenarioRepository is not configured on SignalIntelligenceManager."
            )
        linked = 0
        for sid in signal_ids:
            self.scenario_repository.add_signal(
                scenario_id=scenario_id,
                signal_id=sid,
                relationship_description=relationship_description,
            )
            linked += 1
        return linked
