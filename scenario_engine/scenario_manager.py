"""
OASIOS — Scenario Manager
============================================================
High-level application coordinator for managing scenario execution and queries.
"""

from __future__ import annotations

from typing import Any, Optional

from database.database import Database
from database.repositories.scenario_repository import ScenarioRepository
from scenario_engine.scenario_generator import ScenarioGenerator


class ScenarioManager:
    """Coordinates scenario generation and repository access."""

    def __init__(
        self,
        database: Database,
        scenario_generator: Optional[ScenarioGenerator] = None,
        scenario_repository: Optional[ScenarioRepository] = None,
    ) -> None:
        self.database = database
        self.repository = (
            scenario_repository
            if scenario_repository is not None
            else ScenarioRepository(database)
        )
        self.generator = (
            scenario_generator
            if scenario_generator is not None
            else ScenarioGenerator(database=database)
        )

    def get_scenario(self, scenario_id: str) -> Optional[dict[str, Any]]:
        """Retrieve a scenario by ID."""
        return self.repository.get_by_id(scenario_id)

    def list_scenarios(self, experiment_id: str) -> list[dict[str, Any]]:
        """List all scenarios for an experiment."""
        return self.repository.get_by_experiment(experiment_id)
