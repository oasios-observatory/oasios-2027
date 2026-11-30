"""Scenario generation and assembly tests."""
"""
OASIOS Scenario Engine Tests.

Tests:
    - NarrativeGenerator & ScenarioCorrector (with mocked OllamaClient)
    - ScenarioGenerator schema validation & SQLite persistence via ScenarioRepository
    - ScenarioManager coordination
"""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

import database.database as database_module
from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager
from database.database import Database
from database.repositories.experiment_repository import ExperimentRepository
from database.repositories.parameter_repository import ParameterRepository
from database.repositories.scenario_repository import ScenarioRepository
from parameter_engine.parameter_mapper import ParameterMapper
from parameter_engine.speculative_generator import SpeculativeParameterGenerator
from scenario_engine import (
    ScenarioGenerationError,
    ScenarioGenerator,
    ScenarioManager,
)


@pytest.fixture
def database(tmp_path: Path):
    schema_path = Path(database_module.__file__).resolve().parent / "schema.sql"
    db = Database(
        database_path=str(tmp_path / "test_scenarios.db"),
        schema_path=str(schema_path),
    )
    db.initialize()
    yield db
    db.close()


@pytest.fixture
def logger_manager(tmp_path: Path):
    lm = LoggingManager(
        log_directory=tmp_path / "logs",
        log_level="DEBUG",
        console_logging=False,
    )
    yield lm
    lm.close()


@pytest.fixture
def config() -> ConfigManager:
    return ConfigManager(load_environment=False)


@pytest.fixture
def mock_ollama() -> MagicMock:
    client = MagicMock()
    client.model = "qwen2.5:3b"
    return client


@pytest.fixture
def experiment_and_parameter(database: Database, config: ConfigManager, logger_manager: LoggingManager):
    exp_repo = ExperimentRepository(database)
    param_repo = ParameterRepository(database)
    exp = exp_repo.create(name="Scenario Test Exp", generation_method="speculative")
    gen = SpeculativeParameterGenerator(config=config, logger_manager=logger_manager)
    params = gen.generate_parameters(random_seed=42)
    pset = param_repo.create(
        experiment_id=exp["id"],
        generation_method="speculative",
        parameters=params,
    )
    return exp, pset


class TestScenarioGenerator:
    """Test ScenarioGenerator workflow and repository persistence."""

    def test_generate_scenario_success(
        self,
        database: Database,
        config: ConfigManager,
        logger_manager: LoggingManager,
        mock_ollama: MagicMock,
        experiment_and_parameter: tuple[dict, dict],
    ) -> None:
        exp, pset = experiment_and_parameter

        # Horizon, emergence profile and regime tags are fully determined by
        # the parameters; the Validation System requires the scenario to match.
        spec = ParameterMapper().map_to_scenario_specification(pset["parameters"])

        valid_scenario_dict = {
            "title": "Recursive Singularity Takeoff",
            "executive_summary": "A rapid recursive self-improvement cycle leads to autonomous ASI emergence within 3 years.",
            "target_horizon_years": spec["target_horizon_years"],
            "emergence_profile": dict(spec["emergence_profile"]),
            "narrative_arcs": {
                "catalyst": "Algorithmic breakthrough in automated theorem proving.",
                "acceleration": "Hardware scaling combined with 100x efficiency gains.",
                "inflection_point": "Self-modifying code rewrite across decentralized datacenters.",
                "stabilization": "Planetary-scale resource allocation and alignment lock-in.",
            },
            "implications": {
                "economic": "Total automation of cognitive labor and post-scarcity transition.",
                "geopolitical": "Instantaneous unipolar consolidation under leading frontier lab.",
                "societal": "Mass psychological adaptation to decentralized cognitive governance.",
                "alignment": "Verification achieved via formal provable safety bounds.",
            },
            "wildcards": ["Extraterrestrial signal detection", "Global quantum cryptography break"],
            "regime_tags": list(spec["regime_tags"]),
        }

        mock_ollama.generate_json.return_value = valid_scenario_dict

        generator = ScenarioGenerator(
            database=database,
            config=config,
            logger_manager=logger_manager,
            ollama_client=mock_ollama,
        )

        record = generator.generate_scenario_from_parameters(
            parameters=pset["parameters"],
            experiment_id=exp["id"],
            parameter_set_id=pset["id"],
            random_seed=42,
        )

        assert record["id"] is not None
        assert record["title"] == "Recursive Singularity Takeoff"
        assert record["status"] == "validated"
        mock_ollama.generate_json.assert_called_once()  # narrative only; no correction call

        manager = ScenarioManager(database=database, scenario_generator=generator)
        fetched = manager.get_scenario(record["id"])
        assert fetched["id"] == record["id"]

        list_all = manager.list_scenarios(exp["id"])
        assert len(list_all) == 1