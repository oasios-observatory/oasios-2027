"""OASIOS Streamlit interface package and shared service wiring."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from analysis.analysis_manager import AnalysisManager
from core.config_manager import ConfigManager
from core.experiment_manager import ExperimentManager
from core.logging_manager import LoggingManager
from core.ollama_client import OllamaClient
from database.database import Database
from database.repositories.claim_repository import ClaimRepository
from database.repositories.collection_repository import CollectionRepository
from database.repositories.evolution_repository import EvolutionRepository
from database.repositories.experiment_repository import ExperimentRepository
from database.repositories.hypothesis_repository import HypothesisRepository
from database.repositories.indicator_repository import IndicatorRepository
from database.repositories.parameter_repository import ParameterRepository
from database.repositories.scenario_repository import ScenarioRepository
from database.repositories.signal_repository import SignalRepository
from database.repositories.signpost_repository import SignpostRepository
from database.repositories.snapshot_repository import (
    SnapshotRepository,
    SnapshotSignalRepository,
)
from database.repositories.trend_repository import TrendRepository
from database.repositories.trigger_repository import TriggerRepository
from database.repositories.wildcard_repository import WildcardRepository
from database.repositories.workbench_repository import WorkbenchRepository

_INITIALIZED_DBS: set[str] = set()


@dataclass
class ServiceContext:
    """Container holding initialized OASIOS repositories and managers."""

    db_path: Path
    database: Database
    config: ConfigManager
    logger_manager: LoggingManager
    experiments: ExperimentRepository
    parameters: ParameterRepository
    scenarios: ScenarioRepository
    signals: SignalRepository
    evolution: EvolutionRepository
    experiment_manager: ExperimentManager
    analysis_manager: AnalysisManager
    ollama_client: Optional[OllamaClient] = None
    collection: Optional[CollectionRepository] = None
    claims: Optional[ClaimRepository] = None
    snapshots: Optional[SnapshotRepository] = None
    indicators: Optional[IndicatorRepository] = None
    hypotheses: Optional[HypothesisRepository] = None
    trends: Optional[TrendRepository] = None
    signposts: Optional[SignpostRepository] = None
    triggers: Optional[TriggerRepository] = None
    wildcards: Optional[WildcardRepository] = None
    workbench: Optional[WorkbenchRepository] = None
    active_snapshot: Optional[dict[str, Any]] = None

    def close(self) -> None:
        if self.ollama_client is not None and hasattr(self.ollama_client, "close"):
            try:
                self.ollama_client.close()
            except Exception:
                pass
        if hasattr(self.database, "close"):
            self.database.close()


def open_services(
    db_path: Optional[str | Path] = None,
    *,
    with_ollama: bool = False,
    snapshot_id: Optional[str] = None,
) -> ServiceContext:
    """Initialize repositories and service managers for UI views."""
    config = ConfigManager()
    logger_manager = LoggingManager(config_manager=config)

    configured = db_path or config.get("database.path", "data/oasios.db")
    resolved = Path(configured)
    if not resolved.is_absolute():
        root = Path(__file__).resolve().parent.parent
        resolved = root / resolved
    resolved.parent.mkdir(parents=True, exist_ok=True)

    database = Database(database_path=str(resolved))
    db_key = str(resolved.resolve())
    if db_key not in _INITIALIZED_DBS:
        database.initialize()
        _INITIALIZED_DBS.add(db_key)

    experiments = ExperimentRepository(database)
    parameters = ParameterRepository(database)
    scenarios = ScenarioRepository(database)
    signals = SignalRepository(database)
    evolution = EvolutionRepository(database)
    collection = CollectionRepository(database)
    claims = ClaimRepository(database)
    snapshots = SnapshotRepository(database)
    indicators = IndicatorRepository(database)
    hypotheses = HypothesisRepository(database)
    trends = TrendRepository(database)
    signposts = SignpostRepository(database)
    triggers = TriggerRepository(database)
    wildcards = WildcardRepository(database)
    workbench = WorkbenchRepository(database)
    active_snapshot: Optional[dict[str, Any]] = None
    if snapshot_id is not None:
        payload = snapshots.load_snapshot_payload(snapshot_id)
        signals = SnapshotSignalRepository(payload["signals"])  # type: ignore[assignment]
        active_snapshot = payload["snapshot"]
    else:
        try:
            active_snapshot = snapshots.get_latest_snapshot()
        except Exception:
            active_snapshot = None

    ollama_client = (
        OllamaClient(config=config, logger_manager=logger_manager)
        if with_ollama
        else None
    )

    experiment_manager = ExperimentManager(
        database=database,
        config=config,
        logger_manager=logger_manager,
        ollama_client=ollama_client,
        experiment_repository=experiments,
        parameter_repository=parameters,
        scenario_repository=scenarios,
        signal_repository=signals,
        evolution_repository=evolution,
    )
    analysis_manager = AnalysisManager(
        experiment_repo=experiments,
        parameter_repo=parameters,
        signal_repo=signals,
        scenario_repo=scenarios,
        evolution_repo=evolution,
    )

    return ServiceContext(
        db_path=resolved,
        database=database,
        config=config,
        logger_manager=logger_manager,
        experiments=experiments,
        parameters=parameters,
        scenarios=scenarios,
        signals=signals,
        evolution=evolution,
        collection=collection,
        claims=claims,
        snapshots=snapshots,
        indicators=indicators,
        hypotheses=hypotheses,
        trends=trends,
        signposts=signposts,
        triggers=triggers,
        wildcards=wildcards,
        workbench=workbench,
        active_snapshot=active_snapshot,
        experiment_manager=experiment_manager,
        analysis_manager=analysis_manager,
        ollama_client=ollama_client,
    )
