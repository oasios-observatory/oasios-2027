"""Parameter generation and validation tests."""

"""
OASIOS Parameter Engine Tests.

Tests:
    - ParameterValidator (JSON Schema, Pydantic models, domain consistency rules)
    - SpeculativeParameterGenerator determinism with random seeds
    - Batch generation and ParameterRepository SQLite persistence
    - ParameterMapper scenario specification and prompt context formatting
    - EvidenceParameterGenerator determinism, signal-driven adjustments, and provenance persistence
"""

from copy import deepcopy
from pathlib import Path

import pytest

import database.database as database_module
from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager
from database.database import Database
from database.repositories.experiment_repository import ExperimentRepository
from database.repositories.parameter_repository import ParameterRepository
from database.repositories.signal_repository import SignalRepository
from parameter_engine import (
    ParameterGenerationError,
    ParameterMapper,
    ParameterValidationError,
    ParameterValidator,
    SpeculativeParameterGenerator,
)
from parameter_engine.evidence_generator import EvidenceParameterGenerator

# ============================================================
# FIXTURES
# ============================================================


@pytest.fixture
def database(tmp_path: Path):
    """Create an isolated SQLite database."""
    schema_path = Path(database_module.__file__).resolve().parent / "schema.sql"
    db = Database(
        database_path=str(tmp_path / "test_parameters.db"),
        schema_path=str(schema_path),
    )
    try:
        db.initialize()
        yield db
    finally:
        db.close()


@pytest.fixture
def logger_manager(tmp_path: Path):
    """Create an isolated LoggingManager."""
    lm = LoggingManager(
        log_directory=tmp_path / "logs",
        log_level="DEBUG",
        console_logging=False,
    )
    try:
        yield lm
    finally:
        lm.close()


@pytest.fixture
def config() -> ConfigManager:
    """Load real project ConfigManager (including config/schemas/parameter_schema.json)."""
    return ConfigManager(load_environment=False)


@pytest.fixture
def validator(config: ConfigManager) -> ParameterValidator:
    """Create a ParameterValidator backed by the project schema."""
    return ParameterValidator(config=config)


@pytest.fixture
def generator(
    database: Database,
    config: ConfigManager,
    logger_manager: LoggingManager,
    validator: ParameterValidator,
) -> SpeculativeParameterGenerator:
    """Create a SpeculativeParameterGenerator wired to ParameterRepository."""
    return SpeculativeParameterGenerator(
        config=config,
        logger_manager=logger_manager,
        validator=validator,
        parameter_repository=ParameterRepository(database),
    )


@pytest.fixture
def experiment(database: Database) -> dict:
    """Create an experiment for persistence tests."""
    return ExperimentRepository(database).create(
        name="Speculative Parameter Experiment",
        generation_method="speculative",
        random_seed=42,
    )


# ============================================================
# 1. PARAMETER VALIDATOR TESTS
# ============================================================


class TestParameterValidator:
    """Test schema, Pydantic, and cross-parameter consistency rules."""

    def test_valid_generated_parameters_pass_validation(
        self,
        generator: SpeculativeParameterGenerator,
        validator: ParameterValidator,
    ) -> None:
        """Sampled parameters should pass JSON schema and domain checks."""
        params = generator.generate_parameters(random_seed=101)
        result = validator.validate(params)
        assert result.valid is True
        assert result.errors == []

    def test_missing_section_and_out_of_range_values_fail(
        self,
        generator: SpeculativeParameterGenerator,
        validator: ParameterValidator,
    ) -> None:
        """Missing required keys or out-of-bounds numbers must be rejected."""
        params = generator.generate_parameters(random_seed=102)
        broken = deepcopy(params)
        del broken["asi_emergence"]
        broken["alignment_and_control"]["alignment_maturity"] = 1.5

        result = validator.validate(broken)
        assert result.valid is False
        assert any("asi_emergence" in err for err in result.errors)
        assert any("alignment_maturity" in err for err in result.errors)

        with pytest.raises(ParameterValidationError):
            validator.validate_or_raise(broken)

    def test_domain_consistency_rules_catch_contradictions(
        self,
        generator: SpeculativeParameterGenerator,
        validator: ParameterValidator,
    ) -> None:
        """Domain rules must reject contradictory parameter combinations."""
        params = generator.generate_parameters(random_seed=103)

        # Monopoly with 10 frontier actors
        bad_monopoly = deepcopy(params)
        bad_monopoly["technological_concentration"]["market_structure"] = "monopoly"
        bad_monopoly["technological_concentration"]["frontier_actor_count"] = 10
        res1 = validator.validate(bad_monopoly)
        assert res1.valid is False
        assert any("monopoly" in err for err in res1.errors)

        # Verified corrigibility with high deception risk
        bad_align = deepcopy(params)
        bad_align["alignment_and_control"]["corrigibility"] = "verified_corrigible"
        bad_align["alignment_and_control"]["deception_risk"] = 0.85
        res2 = validator.validate(bad_align)
        assert res2.valid is False
        assert any("verified_corrigible" in err for err in res2.errors)


# ============================================================
# 2. SPECULATIVE GENERATOR & PERSISTENCE TESTS
# ============================================================


class TestSpeculativeGenerator:
    """Test determinism, batch generation, and SQLite persistence."""

    def test_deterministic_generation_with_identical_seeds(
        self,
        generator: SpeculativeParameterGenerator,
    ) -> None:
        """Identical random seeds must yield identical parameter dictionaries."""
        p1 = generator.generate_parameters(random_seed=2026)
        p2 = generator.generate_parameters(random_seed=2026)
        p3 = generator.generate_parameters(random_seed=2027)

        assert p1 == p2
        assert p1 != p3

    def test_generate_and_persist_saves_to_repository(
        self,
        generator: SpeculativeParameterGenerator,
        database: Database,
        experiment: dict,
    ) -> None:
        """generate_and_persist should store parameters and metadata in SQLite."""
        record = generator.generate_and_persist(
            experiment_id=experiment["id"],
            random_seed=77,
        )

        assert record["id"] is not None
        assert record["experiment_id"] == experiment["id"]
        assert record["generation_method"] == "speculative"
        assert record["random_seed"] == 77
        assert record["generation_metadata"]["generator_class"] == (
            "SpeculativeParameterGenerator"
        )

        fetched = ParameterRepository(database).get_by_id(record["id"])
        assert fetched == record

    def test_generate_batch_produces_reproducible_sequence(
        self,
        generator: SpeculativeParameterGenerator,
        experiment: dict,
    ) -> None:
        """generate_batch should persist N deterministic parameter sets."""
        batch = generator.generate_batch(
            experiment_id=experiment["id"],
            count=4,
            base_seed=500,
        )

        assert len(batch) == 4
        assert [item["random_seed"] for item in batch] == [500, 501, 502, 503]
        assert [item["generation_metadata"]["batch_index"] for item in batch] == [
            0,
            1,
            2,
            3,
        ]

    def test_generate_and_persist_without_repository_raises_error(
        self,
        config: ConfigManager,
        logger_manager: LoggingManager,
    ) -> None:
        """Calling generate_and_persist without a repository must fail clearly."""
        stateless_gen = SpeculativeParameterGenerator(
            config=config,
            logger_manager=logger_manager,
            parameter_repository=None,
        )
        with pytest.raises(ParameterGenerationError):
            stateless_gen.generate_and_persist(
                experiment_id="exp-1",
                random_seed=1,
            )


# ============================================================
# 3. PARAMETER MAPPER TESTS
# ============================================================


class TestParameterMapper:
    """Test scenario specification mapping and prompt formatting."""

    def test_map_to_scenario_specification_and_prompt_context(
        self,
        generator: SpeculativeParameterGenerator,
        validator: ParameterValidator,
    ) -> None:
        """ParameterMapper should produce regime tags, emergence profile, and prompt text."""
        params = generator.generate_parameters(random_seed=42)
        mapper = ParameterMapper(validator=validator)

        spec = mapper.map_to_scenario_specification(
            parameters=params,
            parameter_set_id="pset-42",
            generation_method="speculative",
            random_seed=42,
        )

        assert spec["parameter_set_id"] == "pset-42"
        assert spec["target_horizon_years"] == (
            params["ai_capability_progression"]["horizon_years"]
        )
        assert len(spec["regime_tags"]) >= 1
        assert "ANALYTICAL REGIME TAGS:" in spec["prompt_context"]
        assert "ai_capability_progression:" in spec["prompt_context"]
        assert "asi_emergence:" in spec["prompt_context"]


# ============================================================
# 4. EVIDENCE PARAMETER GENERATOR TESTS
# ============================================================


class TestEvidenceParameterGenerator:
    """Test evidence-based parameter generation and signal provenance."""

    def test_deterministic_with_same_seed_and_signals(
        self,
        validator: ParameterValidator,
        config: ConfigManager,
        logger_manager: LoggingManager,
    ) -> None:
        """Identical seeds and signal inputs must produce identical valid parameters."""
        ev_gen = EvidenceParameterGenerator(
            config=config,
            logger_manager=logger_manager,
            validator=validator,
        )
        signals = [
            {
                "id": "sig-1",
                "classification": "alignment_safety",
                "relevance_score": 0.9,
                "confidence_score": 0.8,
            }
        ]

        p1 = ev_gen.generate_parameters(random_seed=123, signals=signals)
        p2 = ev_gen.generate_parameters(random_seed=123, signals=signals)
        assert p1 == p2
        assert validator.validate(p1).valid is True

    def test_signals_shift_relevant_parameters_and_persist_provenance(
        self,
        database: Database,
        validator: ParameterValidator,
        config: ConfigManager,
        logger_manager: LoggingManager,
        experiment: dict,
    ) -> None:
        """Relevant signals should shift parameters and link influencing signals."""
        sig_repo = SignalRepository(database)
        param_repo = ParameterRepository(database)

        sig1 = sig_repo.create(
            title="Alignment benchmark breakthrough",
            classification="alignment_safety",
            relevance_score=0.95,
            confidence_score=0.9,
            content="Formal verification reduces alignment failure modes.",
        )
        sig2 = sig_repo.create(
            title="Low-relevance note",
            classification="economic_labor",
            relevance_score=0.1,
            confidence_score=0.5,
            content="Minor background item.",
        )

        ev_gen = EvidenceParameterGenerator(
            signal_repository=sig_repo,
            parameter_repository=param_repo,
            config=config,
            logger_manager=logger_manager,
            validator=validator,
        )

        baseline = ev_gen.generate_parameters(random_seed=99, signals=[])
        evidenced = ev_gen.generate_parameters(
            random_seed=99,
            min_relevance=0.5,
        )
        assert (
            evidenced["alignment_and_control"]["alignment_maturity"]
            > baseline["alignment_and_control"]["alignment_maturity"]
        )

        persisted = ev_gen.generate_and_persist(
            experiment_id=experiment["id"],
            random_seed=99,
            min_relevance=0.5,
        )
        linked = param_repo.get_signals(persisted["id"])
        linked_ids = {row["id"] for row in linked}
        assert linked_ids == {sig1["id"]}
        assert sig2["id"] not in linked_ids
        assert persisted["generation_metadata"]["influencing_signal_ids"] == [
            sig1["id"]
        ]

    @pytest.mark.parametrize(
        "classification,section,field_name",
        [
            ("alignment_and_safety", "alignment_and_control", "alignment_maturity"),
            (
                "compute_and_hardware",
                "ai_capability_progression",
                "recursive_self_improvement_rate",
            ),
            ("governance_and_policy", "governance_regime", "enforcement_capacity"),
            ("geopolitics_and_security", "geopolitical_competition", "race_intensity"),
            (
                "economic_and_labor",
                "economic_transformation",
                "automation_displacement",
            ),
            (
                "ai_capability",
                "ai_capability_progression",
                "recursive_self_improvement_rate",
            ),
        ],
    )
    def test_signal_classifier_labels_shift_parameters(
        self, classification, section, field_name
    ):
        ev_gen = EvidenceParameterGenerator()
        baseline = ev_gen.generate_parameters(random_seed=200, signals=[])
        shifted = ev_gen.generate_parameters(
            random_seed=200,
            signals=[
                {
                    "id": "sig-cls-test",
                    "classification": classification,
                    "relevance_score": 0.9,
                    "confidence_score": 0.8,
                }
            ],
            evidence_weight=0.65,
        )
        assert shifted[section][field_name] > baseline[section][field_name]
