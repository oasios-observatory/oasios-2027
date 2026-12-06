"""
OASIOS Validation System Tests.

Covers:
    - StructuralValidator, SemanticValidator, ConsistencyValidator
    - ValidationManager: aggregation, deterministic repair, LLM correction,
      attempt limits, uncorrectable errors, fail-closed behaviour
    - ScenarioRepository.finalize_validation: atomicity, guards, ordering
    - ScenarioGenerator integration with ValidationManager (mocked Ollama)

Fixtures insert experiment / parameter-set rows with plain SQL so these
tests do not depend on other repositories' APIs.
"""

import copy
import json
import uuid
from pathlib import Path
from unittest.mock import MagicMock

import pytest

import database.database as database_module
from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager
from database.database import Database, DatabaseError
from database.repositories.scenario_repository import ScenarioRepository
from parameter_engine.parameter_mapper import ParameterMapper
from parameter_engine.speculative_generator import SpeculativeParameterGenerator
from scenario_engine.narrative_generator import NarrativeGenerator
from scenario_engine.scenario_generator import (
    ScenarioGenerationError,
    ScenarioGenerator,
)
from validation import (
    ConsistencyValidator,
    SemanticValidator,
    StructuralValidator,
    ValidationConfigurationError,
    ValidationManager,
)

PARAMETERS = {
    "ai_capability_progression": {
        "pace": "rapid",
        "recursive_self_improvement_rate": 0.6,
        "horizon_years": 12,
    },
    "technological_development": {
        "compute_scaling": "exponential",
        "algorithmic_efficiency_gain": 0.5,
        "hardware_bottleneck": "energy",
    },
    "ai_architecture": {
        "paradigm": "scaled_transformers",
        "agentic_autonomy": 0.5,
        "interpretability_level": 0.4,
    },
    "economic_transformation": {
        "automation_displacement": 0.5,
        "productivity_multiplier": 3.0,
        "distribution_model": "market_concentrated",
    },
    "governance_regime": {
        "regulatory_model": "national_licensing",
        "enforcement_capacity": 0.5,
        "international_coordination": "bilateral",
    },
    "alignment_and_control": {
        "alignment_maturity": 0.5,
        "corrigibility": "conditionally_stable",
        "deception_risk": 0.4,
    },
    "geopolitical_competition": {
        "race_intensity": 0.8,
        "polarity": "bipolar",
        "espionage_and_proliferation": "moderate_leakage",
    },
    "human_ai_relationship": {
        "integration_mode": "tool_assistance",
        "human_agency_preservation": 0.6,
        "societal_trust": 0.5,
    },
    "technological_concentration": {
        "market_structure": "oligopoly",
        "open_source_viability": 0.4,
        "frontier_actor_count": 5,
    },
    "asi_emergence": {
        "emergence_mode": "single_system_breakout",
        "takeoff_speed": "hard_months",
        "strategic_decisiveness": 0.7,
    },
}


class _PassthroughValidator:
    """Parameter validator stand-in so unit tests are independent of it."""

    def validate_or_raise(self, parameters):
        return None


class _RejectingValidator:
    def validate_or_raise(self, parameters):
        raise ValueError("bad parameters")


def make_payload(expected: dict, **overrides) -> dict:
    payload = {
        "title": "Recursive Singularity Takeoff",
        "executive_summary": (
            "A rapid recursive self-improvement cycle leads to autonomous "
            "ASI emergence within one decade."
        ),
        "target_horizon_years": expected["target_horizon_years"],
        "emergence_profile": dict(expected["emergence_profile"]),
        "narrative_arcs": {
            "catalyst": "Algorithmic breakthrough in automated theorem proving.",
            "acceleration": "Hardware scaling combined with large efficiency gains.",
            "inflection_point": "Self-modifying code rewrites spread across datacenters.",
            "stabilization": "Planetary resource allocation settles into a new equilibrium.",
        },
        "implications": {
            "economic": "Cognitive labor is almost entirely automated within years.",
            "geopolitical": "Two competing blocs race for frontier compute access.",
            "societal": "Populations adapt slowly to delegated cognitive governance.",
            "alignment": "Oversight relies on partial interpretability and audits.",
        },
        "wildcards": [
            "Extraterrestrial signal detection",
            "Global quantum cryptography break",
        ],
        "regime_tags": list(expected["regime_tags"]),
    }
    payload.update(overrides)
    return payload


def with_text(payload: dict, path: str, text: str) -> dict:
    result = copy.deepcopy(payload)
    parts = path.split(".")
    target = result
    for part in parts[:-1]:
        target = target[part]
    target[parts[-1]] = text
    return result


def error_codes(result) -> set:
    return {i.code for i in result.errors}


def warning_codes(result) -> set:
    return {i.code for i in result.warnings}


# ======================================================================
# FIXTURES
# ======================================================================


@pytest.fixture
def database(tmp_path: Path):
    schema_path = Path(database_module.__file__).resolve().parent / "schema.sql"
    db = Database(
        database_path=str(tmp_path / "test_validation.db"),
        schema_path=str(schema_path),
    )
    db.initialize()
    yield db
    db.close()


@pytest.fixture
def logger_manager(tmp_path: Path):
    lm = LoggingManager(
        log_directory=tmp_path / "logs", log_level="DEBUG", console_logging=False
    )
    yield lm
    lm.close()


@pytest.fixture
def config() -> ConfigManager:
    return ConfigManager(load_environment=False)


@pytest.fixture
def repository(database: Database) -> ScenarioRepository:
    return ScenarioRepository(database)


@pytest.fixture
def mapper() -> ParameterMapper:
    return ParameterMapper(validator=_PassthroughValidator())


@pytest.fixture
def consistency(mapper) -> ConsistencyValidator:
    return ConsistencyValidator(mapper=mapper)


@pytest.fixture
def expected(consistency) -> dict:
    return consistency.expected_fields(PARAMETERS)


@pytest.fixture
def payload(expected) -> dict:
    return make_payload(expected)


@pytest.fixture
def metadata() -> dict:
    return {
        "parameter_set_id": "pset-1",
        "generation_method": "speculative",
        "random_seed": 42,
    }


@pytest.fixture
def corrector() -> MagicMock:
    return MagicMock()


@pytest.fixture
def manager(config, logger_manager, repository, consistency, corrector):
    return ValidationManager(
        config=config,
        logger_manager=logger_manager,
        scenario_repository=repository,
        corrector=corrector,
        consistency_validator=consistency,
    )


def insert_experiment_and_parameters(database: Database, parameters: dict):
    experiment_id = str(uuid.uuid4())
    parameter_set_id = str(uuid.uuid4())
    database.execute(
        "INSERT INTO experiments (id, name, generation_method) VALUES (?, ?, ?)",
        (experiment_id, "Validation Test", "speculative"),
    )
    database.execute(
        """
        INSERT INTO parameter_sets
            (id, experiment_id, generation_method, parameters_json)
        VALUES (?, ?, ?, ?)
        """,
        (parameter_set_id, experiment_id, "speculative", json.dumps(parameters)),
    )
    return experiment_id, parameter_set_id


@pytest.fixture
def scenario_row(database, repository) -> dict:
    experiment_id, parameter_set_id = insert_experiment_and_parameters(
        database, PARAMETERS
    )
    return repository.create(
        experiment_id=experiment_id,
        parameter_set_id=parameter_set_id,
        generation_method="speculative",
        title="Test scenario",
    )


# ======================================================================
# STRUCTURAL VALIDATOR
# ======================================================================


class TestStructuralValidator:
    @pytest.fixture
    def validator(self, config):
        return StructuralValidator(config=config)

    def test_valid_payload_passes(self, validator, payload):
        result = validator.validate(payload)
        assert result.passed
        assert result.stage == "structural"

    def test_missing_required_key(self, validator, payload):
        del payload["wildcards"]
        result = validator.validate(payload)
        assert not result.passed
        assert error_codes(result) == {"SCHEMA_VIOLATION"}

    def test_additional_property_rejected(self, validator, payload):
        payload["parameter_set_id"] = "x"
        assert not validator.validate(payload).passed

    def test_wrong_type_reports_path(self, validator, payload):
        payload["target_horizon_years"] = "twelve"
        result = validator.validate(payload)
        assert any(i.path == "target_horizon_years" for i in result.errors)

    def test_non_dict_payload_fails(self, validator):
        assert not validator.validate("not json").passed

    def test_valid_metadata_passes(self, validator, payload, metadata):
        assert validator.validate(payload, metadata=metadata).passed

    @pytest.mark.parametrize(
        "field,value",
        [
            ("parameter_set_id", None),
            ("parameter_set_id", "  "),
            ("generation_method", "magic"),
            ("random_seed", "42"),
            ("random_seed", True),
        ],
    )
    def test_invalid_metadata(self, validator, payload, metadata, field, value):
        metadata[field] = value
        result = validator.validate(payload, metadata=metadata)
        assert error_codes(result) == {"METADATA_INVALID"}

    def test_null_seed_allowed(self, validator, payload, metadata):
        metadata["random_seed"] = None
        assert validator.validate(payload, metadata=metadata).passed

    def test_missing_schema_fails_closed(self, tmp_path):
        empty_config = ConfigManager(config_dir=tmp_path, load_environment=False)
        with pytest.raises(ValidationConfigurationError):
            StructuralValidator(config=empty_config)

    def test_invalid_schema_rejected(self):
        with pytest.raises(ValidationConfigurationError):
            StructuralValidator(schema={"type": "not-a-type"})

    def test_empty_schema_rejected(self):
        with pytest.raises(ValidationConfigurationError):
            StructuralValidator(schema={})


# ======================================================================
# SEMANTIC VALIDATOR
# ======================================================================


class TestSemanticValidator:
    @pytest.fixture
    def validator(self):
        return SemanticValidator()

    def test_valid_payload_passes(self, validator, payload):
        result = validator.validate(payload)
        assert result.passed
        assert result.warnings == []

    @pytest.mark.parametrize(
        "text,code",
        [
            ("Lorem ipsum dolor sit amet consectetur.", "PLACEHOLDER_TEXT"),
            ("This part is still TBD for the final draft.", "PLACEHOLDER_TEXT"),
            ("[insert catalyst description here please]", "PLACEHOLDER_TEXT"),
            (
                "As an AI language model I will describe the catalyst.",
                "MODEL_META_TEXT",
            ),
            ("I cannot provide a scenario about this topic today.", "MODEL_META_TEXT"),
            (
                "```json the catalyst was a breakthrough in proofs```",
                "FORMATTING_ARTIFACT",
            ),
            ('"catalyst": "a breakthrough in automated proofs"', "FORMATTING_ARTIFACT"),
            (
                "The the the the system accelerated rapidly across labs.",
                "REPETITION_LOOP",
            ),
            (
                "The catalyst was 这是一个关于未来的场景描述 in labs.",
                "UNEXPECTED_SCRIPT",
            ),
        ],
    )
    def test_text_defects(self, validator, payload, text, code):
        bad = with_text(payload, "narrative_arcs.catalyst", text)
        result = validator.validate(bad)
        assert code in error_codes(result)
        assert any(i.path == "narrative_arcs.catalyst" for i in result.errors)

    def test_latin_script_check_can_be_disabled(self, payload):
        validator = SemanticValidator(require_latin_script=False)
        bad = with_text(
            payload,
            "narrative_arcs.catalyst",
            "The catalyst was 这是一个关于未来的场景描述 in labs.",
        )
        assert validator.validate(bad).passed

    def test_diacritics_are_latin(self, validator, payload):
        ok = with_text(
            payload,
            "narrative_arcs.catalyst",
            "The Zaječar research cluster produced a decisive breakthrough.",
        )
        assert validator.validate(ok).passed

    def test_low_word_count(self, validator, payload):
        bad = with_text(payload, "narrative_arcs.catalyst", "Short breakthrough here.")
        result = validator.validate(bad)
        assert "LOW_WORD_COUNT" in error_codes(result)

    def test_low_summary_word_count(self, validator, payload):
        bad = with_text(payload, "executive_summary", "Short summary of events.")
        assert "LOW_WORD_COUNT" in error_codes(validator.validate(bad))

    def test_parameter_dump_detected(self, validator, payload):
        bad = with_text(
            payload,
            "implications.economic",
            "automation_displacement=0.358, productivity_multiplier=10.64, "
            "distribution_model=post_scarcity_commons",
        )
        result = validator.validate(bad)
        codes = {i.code for i in result.errors if i.path == "implications.economic"}
        assert "PARAMETER_DUMP" in codes
        assert "IDENTIFIER_LEAK" not in codes  # reported once per field

    def test_identifier_leak_detected(self, validator, payload):
        bad = with_text(
            payload,
            "narrative_arcs.catalyst",
            "The catalyst was acute_alignment_vulnerability across many labs.",
        )
        result = validator.validate(bad)
        assert any(
            i.code == "IDENTIFIER_LEAK" and i.path == "narrative_arcs.catalyst"
            for i in result.errors
        )

    def test_real_model_prompt_echo_is_rejected(self, validator, payload):
        """Verbatim narrative text from a real Gemma3:4b run (seed 14)."""
        echoed = copy.deepcopy(payload)
        echoed["narrative_arcs"] = {
            "catalyst": "acute_alignment_vulnerability",
            "acceleration": "uncoordinated_regulatory_landscape",
            "inflection_point": "uncontrolled_agriculture",
            "stabilization": "post_scarcity_commons",
        }
        echoed["implications"] = {
            "economic": "automation_displacement=0.358, productivity_multiplier=10.64, distribution_model=post_scarcity_commons",
            "geopolitical": "race_intensity=0.329, polarity=bipolar, espionage_and_proliferation=moderate_leakage",
            "societal": "human_agency_preservation=0.716, societal_trust=0.32",
            "alignment": "alignment_maturity=0.287, corrigibility=unaligned, deception_risk=0.629",
        }
        result = validator.validate(echoed)
        flagged = {i.path for i in result.errors}
        assert flagged >= {f"narrative_arcs.{k}" for k in echoed["narrative_arcs"]} | {
            f"implications.{k}" for k in echoed["implications"]
        }

    def test_real_wildcard_with_spaced_count_is_not_a_leak(self, validator, payload):
        """Verbatim wildcard from a real run (seed 1): prose, not a leak."""
        ok = copy.deepcopy(payload)
        ok["wildcards"] = [
            "The emergence of a single, powerful AI entity (frontier actor count = 1) could exacerbate these challenges.",
            "The international coordination for international treaties will likely increase as AI impacts become more evident.",
        ]
        assert validator.validate(ok).passed

    def test_real_wildcard_parameter_dump_is_rejected(self, validator, payload):
        """Verbatim wildcards from a real run (seed 5)."""
        bad = copy.deepcopy(payload)
        bad["wildcards"] = ["open_source_viability=0.588", "frontier_actor_count=2"]
        result = validator.validate(bad)
        assert {i.path for i in result.errors if i.code == "PARAMETER_DUMP"} == {
            "wildcards[0]",
            "wildcards[1]",
        }

    def test_real_wildcard_identifiers_are_rejected(self, validator, payload):
        """Verbatim wildcards from a real run (seed 13)."""
        bad = copy.deepcopy(payload)
        bad["wildcards"] = [
            "uncoordinated_regulatory_landscape",
            "uncontrolled_espionage_and_proliferation",
            "fragmented_international_cooperation",
        ]
        result = validator.validate(bad)
        assert {i.path for i in result.errors if i.code == "IDENTIFIER_LEAK"} == {
            "wildcards[0]",
            "wildcards[1]",
            "wildcards[2]",
        }

    def test_parameter_recital_is_warning_only(self, validator, payload):
        """Excerpt of a real summary (seed 12) that recites parameter values."""
        recital = with_text(
            payload,
            "executive_summary",
            "The economic transformation includes a productivity multiplier of 13.13, "
            "with a regulatory model that matures to 0.93 in alignment and control. "
            "Societal trust stays at 0.755 while open-source viability is 0.656.",
        )
        result = validator.validate(recital)
        assert result.passed
        assert "PARAMETER_RECITAL" in warning_codes(result)

    def test_few_decimals_are_not_a_recital(self, validator, payload):
        ok = with_text(
            payload,
            "executive_summary",
            "Compute costs fall by 2.5 percent each quarter while capability "
            "gains compound across the leading laboratories for years.",
        )
        assert "PARAMETER_RECITAL" not in warning_codes(validator.validate(ok))

    def test_ordinary_prose_is_not_flagged(self, validator, payload):
        ok = with_text(
            payload,
            "narrative_arcs.catalyst",
            "A post-scarcity transition begins after a 40% efficiency gain, "
            "driven by self-improving lock-in effects at three labs.",
        )
        assert validator.validate(ok).passed

    def test_word_count_ignores_symbols_and_punctuation(self, validator, payload):
        bad = with_text(payload, "narrative_arcs.catalyst", "Breakthrough - - ... 42 !")
        assert "LOW_WORD_COUNT" in error_codes(validator.validate(bad))

    def test_duplicate_sections(self, validator, payload):
        bad = with_text(
            payload,
            "narrative_arcs.acceleration",
            payload["narrative_arcs"]["catalyst"],
        )
        assert "DUPLICATE_CONTENT" in error_codes(validator.validate(bad))

    def test_title_equals_summary(self, validator, payload):
        bad = copy.deepcopy(payload)
        bad["executive_summary"] = bad["title"]
        assert "TITLE_SUMMARY_IDENTICAL" in error_codes(validator.validate(bad))

    def test_duplicate_wildcards(self, validator, payload):
        bad = copy.deepcopy(payload)
        bad["wildcards"] = ["Quantum break", "quantum break "]
        result = validator.validate(bad)
        assert any(
            i.code == "DUPLICATE_ITEM" and i.path == "wildcards" for i in result.errors
        )

    def test_tag_format_is_warning_only(self, validator, payload):
        bad = copy.deepcopy(payload)
        bad["regime_tags"].append("Not Snake Case")
        result = validator.validate(bad)
        assert result.passed
        assert "TAG_FORMAT" in warning_codes(result)

    def test_repeated_sentence_is_warning_only(self, validator, payload):
        sentence = "The labs scaled their clusters across three continents."
        bad = with_text(
            payload, "narrative_arcs.acceleration", f"{sentence} {sentence}"
        )
        result = validator.validate(bad)
        assert result.passed
        assert "REPEATED_SENTENCE" in warning_codes(result)

    def test_non_dict_payload_does_not_crash(self, validator):
        assert validator.validate(["x"]).passed

    def test_invalid_configuration(self):
        with pytest.raises(ValueError):
            SemanticValidator(duplicate_similarity_threshold=0)
        with pytest.raises(ValueError):
            SemanticValidator(min_section_words=-1)


# ======================================================================
# CONSISTENCY VALIDATOR
# ======================================================================


class TestConsistencyValidator:
    def test_matching_payload_passes(self, consistency, payload):
        result = consistency.validate(payload, parameters=PARAMETERS)
        assert result.passed

    def test_expected_fields_are_derived_from_parameters(self, expected):
        assert expected["target_horizon_years"] == 12
        assert expected["emergence_profile"] == {
            "mode": "single_system_breakout",
            "takeoff_speed": "hard_months",
            "capability_pace": "rapid",
            "strategic_decisiveness": 0.7,
        }
        assert "fast_takeoff_regime" in expected["regime_tags"]

    def test_horizon_mismatch(self, consistency, payload):
        payload["target_horizon_years"] = 3
        result = consistency.validate(payload, parameters=PARAMETERS)
        assert any(
            i.code == "PARAMETER_MISMATCH" and i.path == "target_horizon_years"
            for i in result.errors
        )

    @pytest.mark.parametrize("key", ["mode", "takeoff_speed", "capability_pace"])
    def test_profile_string_mismatch(self, consistency, payload, key):
        payload["emergence_profile"][key] = "something_else"
        result = consistency.validate(payload, parameters=PARAMETERS)
        assert any(i.path == f"emergence_profile.{key}" for i in result.errors)

    def test_decisiveness_within_tolerance(self, consistency, payload):
        payload["emergence_profile"]["strategic_decisiveness"] = 0.72
        assert consistency.validate(payload, parameters=PARAMETERS).passed

    def test_decisiveness_outside_tolerance(self, consistency, payload):
        payload["emergence_profile"]["strategic_decisiveness"] = 0.95
        assert not consistency.validate(payload, parameters=PARAMETERS).passed

    def test_missing_expected_tag(self, consistency, payload):
        payload["regime_tags"] = payload["regime_tags"][1:]
        result = consistency.validate(payload, parameters=PARAMETERS)
        assert "TAG_MISSING" in error_codes(result)

    def test_extra_tag_is_warning(self, consistency, payload):
        payload["regime_tags"].append("custom_tag")
        result = consistency.validate(payload, parameters=PARAMETERS)
        assert result.passed
        assert "TAG_EXTRA" in warning_codes(result)

    def test_tag_contradiction(self, consistency, payload):
        payload["regime_tags"].append("gradual_transition_regime")
        result = consistency.validate(payload, parameters=PARAMETERS)
        assert "TAG_CONTRADICTION" in error_codes(result)

    def test_absent_fields_are_skipped(self, consistency, payload):
        del payload["target_horizon_years"]
        del payload["emergence_profile"]
        assert consistency.validate(payload, parameters=PARAMETERS).passed

    def test_parameters_unavailable(self, consistency, payload):
        result = consistency.validate(payload)
        assert "PARAMETERS_UNAVAILABLE" in error_codes(result)

    def test_parameters_invalid(self, payload):
        validator = ConsistencyValidator(
            mapper=ParameterMapper(validator=_RejectingValidator())
        )
        result = validator.validate(payload, parameters=PARAMETERS)
        assert "PARAMETERS_INVALID" in error_codes(result)

    def test_alignment_text_conflict_is_warning(self, consistency):
        params = copy.deepcopy(PARAMETERS)
        params["alignment_and_control"]["alignment_maturity"] = 0.1
        # Derived regime tags depend on alignment, so rebuild the payload.
        payload = make_payload(consistency.expected_fields(params))
        bad = with_text(
            payload,
            "implications.alignment",
            "Verification achieved via formal provable safety bounds.",
        )
        result = consistency.validate(bad, parameters=params)
        assert result.passed
        assert "TEXT_PARAMETER_CONFLICT" in warning_codes(result)

    def test_polarity_text_conflict_is_warning(self, consistency, payload):
        bad = with_text(
            payload,
            "implications.geopolitical",
            "Instantaneous unipolar consolidation under one frontier lab.",
        )
        result = consistency.validate(bad, parameters=PARAMETERS)
        assert result.passed
        assert "TEXT_PARAMETER_CONFLICT" in warning_codes(result)

    def test_non_dict_payload_does_not_crash(self, consistency):
        assert consistency.validate("x", parameters=PARAMETERS).passed


# ======================================================================
# VALIDATION MANAGER
# ======================================================================


class TestValidationManager:
    def test_clean_scenario_passes_without_correction(
        self, manager, corrector, payload, metadata
    ):
        outcome = manager.run(payload, PARAMETERS, metadata)
        assert outcome.passed
        assert outcome.status == "validated"
        assert outcome.termination_reason == "passed"
        assert outcome.corrections == []
        assert len(outcome.reports) == 1
        corrector.correct_scenario.assert_not_called()

    def test_single_pass_validate_runs_all_three_validators(
        self, manager, payload, metadata
    ):
        report = manager.validate(payload, PARAMETERS, metadata)
        assert [r.stage for r in report.results] == [
            "structural",
            "semantic",
            "consistency",
        ]
        assert report.passed

    def test_derived_fields_repaired_without_llm(
        self, manager, corrector, payload, metadata
    ):
        payload["target_horizon_years"] = 3
        payload["emergence_profile"]["takeoff_speed"] = "acute_days"
        payload["regime_tags"] = ["gradual_transition_regime"]
        original = copy.deepcopy(payload)

        outcome = manager.run(payload, PARAMETERS, metadata)

        assert outcome.passed
        assert outcome.llm_attempts == 0
        corrector.correct_scenario.assert_not_called()
        assert [r.iteration for r in outcome.reports] == [0, 1]
        assert not outcome.reports[0].passed
        repair = outcome.corrections[0]
        assert repair["type"] == "deterministic_repair"
        assert {c["field"] for c in repair["changes"]} == {
            "target_horizon_years",
            "emergence_profile",
            "regime_tags",
        }
        assert outcome.payload["target_horizon_years"] == 12
        assert payload == original  # caller's dict is never mutated

    def test_missing_derived_fields_are_created(self, manager, payload, metadata):
        for key in ("target_horizon_years", "emergence_profile", "regime_tags"):
            del payload[key]
        outcome = manager.run(payload, PARAMETERS, metadata)
        assert outcome.passed
        assert outcome.repairs_applied == 1

    def test_repair_never_touches_narrative_text(self, manager, payload, metadata):
        payload["target_horizon_years"] = 99
        outcome = manager.run(payload, PARAMETERS, metadata)
        assert outcome.payload["narrative_arcs"] == payload["narrative_arcs"]
        assert outcome.payload["title"] == payload["title"]

    def test_repair_can_be_disabled(
        self, config, logger_manager, repository, consistency, payload, metadata
    ):
        config.set("settings.validation.repair_parameter_fields", False)
        mgr = ValidationManager(
            config=config,
            logger_manager=logger_manager,
            scenario_repository=repository,
            consistency_validator=consistency,
        )
        payload["target_horizon_years"] = 3
        outcome = mgr.run(payload, PARAMETERS, metadata)
        assert not outcome.passed
        assert outcome.termination_reason == "no_corrector"
        assert outcome.corrections == []

    def test_llm_correction_fixes_semantic_error(
        self, manager, corrector, payload, metadata
    ):
        bad = with_text(
            payload, "narrative_arcs.catalyst", "Lorem ipsum dolor sit amet."
        )
        corrector.correct_scenario.return_value = copy.deepcopy(payload)

        outcome = manager.run(bad, PARAMETERS, metadata, experiment_id="exp-1")

        assert outcome.passed
        assert outcome.llm_attempts == 1
        corrector.correct_scenario.assert_called_once()
        kwargs = corrector.correct_scenario.call_args.kwargs
        assert kwargs["experiment_id"] == "exp-1"
        assert kwargs["schema"] is manager.structural.schema
        assert any("[PLACEHOLDER_TEXT]" in e for e in kwargs["validation_errors"])
        assert outcome.corrections[0]["type"] == "llm"
        assert outcome.corrections[0]["status"] == "applied"

    def test_post_llm_repair_of_drifted_fields(
        self, manager, corrector, payload, metadata
    ):
        bad = with_text(
            payload, "narrative_arcs.catalyst", "Lorem ipsum dolor sit amet."
        )
        drifted = copy.deepcopy(payload)
        drifted["target_horizon_years"] = 5
        corrector.correct_scenario.return_value = drifted

        outcome = manager.run(bad, PARAMETERS, metadata)

        assert outcome.passed
        assert outcome.llm_attempts == 1
        post = outcome.corrections[0]["post_repairs"]
        assert [c["field"] for c in post] == ["target_horizon_years"]

    def test_correction_attempt_limit_enforced(
        self, manager, corrector, payload, metadata
    ):
        bad = with_text(
            payload, "narrative_arcs.catalyst", "Lorem ipsum dolor sit amet."
        )
        corrector.correct_scenario.return_value = copy.deepcopy(bad)

        outcome = manager.run(bad, PARAMETERS, metadata)

        assert not outcome.passed
        assert outcome.status == "rejected"
        assert outcome.termination_reason == "max_correction_attempts_reached"
        assert corrector.correct_scenario.call_count == 2
        assert outcome.llm_attempts == 2
        assert [r.iteration for r in outcome.reports] == [0, 1, 2]

    def test_attempt_limit_override_zero(self, manager, corrector, payload, metadata):
        bad = with_text(
            payload, "narrative_arcs.catalyst", "Lorem ipsum dolor sit amet."
        )
        outcome = manager.run(bad, PARAMETERS, metadata, max_correction_attempts=0)
        assert not outcome.passed
        assert outcome.termination_reason == "max_correction_attempts_reached"
        corrector.correct_scenario.assert_not_called()

    def test_attempt_limit_from_config(
        self, config, logger_manager, consistency, corrector, payload, metadata
    ):
        config.set("settings.validation.max_correction_attempts", 1)
        mgr = ValidationManager(
            config=config,
            logger_manager=logger_manager,
            corrector=corrector,
            consistency_validator=consistency,
        )
        bad = with_text(
            payload, "narrative_arcs.catalyst", "Lorem ipsum dolor sit amet."
        )
        corrector.correct_scenario.return_value = copy.deepcopy(bad)
        mgr.run(bad, PARAMETERS, metadata)
        assert corrector.correct_scenario.call_count == 1

    def test_each_correction_attempt_gets_its_own_deterministic_seed(
        self, manager, corrector, payload, metadata
    ):
        bad = with_text(
            payload, "narrative_arcs.catalyst", "Lorem ipsum dolor sit amet."
        )
        corrector.correct_scenario.return_value = copy.deepcopy(bad)

        manager.run(bad, PARAMETERS, metadata)  # metadata["random_seed"] == 42

        seeds = [c.kwargs["seed"] for c in corrector.correct_scenario.call_args_list]
        assert seeds == [43, 44]

    def test_no_seed_is_sent_to_the_corrector_without_a_scenario_seed(
        self, manager, corrector, payload, metadata
    ):
        metadata["random_seed"] = None
        bad = with_text(
            payload, "narrative_arcs.catalyst", "Lorem ipsum dolor sit amet."
        )
        corrector.correct_scenario.return_value = copy.deepcopy(payload)

        manager.run(bad, PARAMETERS, metadata)

        assert "seed" not in corrector.correct_scenario.call_args.kwargs

    @pytest.mark.parametrize("value", [-1, True, "2", 1.5])
    def test_invalid_attempt_limit(self, manager, payload, value):
        with pytest.raises(ValueError):
            manager.run(payload, PARAMETERS, max_correction_attempts=value)

    def test_corrector_exception_stops_loop(
        self, manager, corrector, payload, metadata
    ):
        bad = with_text(
            payload, "narrative_arcs.catalyst", "Lorem ipsum dolor sit amet."
        )
        corrector.correct_scenario.side_effect = RuntimeError("ollama down")

        outcome = manager.run(bad, PARAMETERS, metadata)

        assert not outcome.passed
        assert outcome.termination_reason == "correction_failed"
        assert corrector.correct_scenario.call_count == 1
        assert outcome.corrections[0]["status"] == "failed"
        assert "ollama down" in outcome.corrections[0]["error"]

    def test_no_corrector_available(
        self, config, logger_manager, consistency, payload, metadata
    ):
        mgr = ValidationManager(
            config=config,
            logger_manager=logger_manager,
            consistency_validator=consistency,
        )
        bad = with_text(
            payload, "narrative_arcs.catalyst", "Lorem ipsum dolor sit amet."
        )
        outcome = mgr.run(bad, PARAMETERS, metadata)
        assert outcome.termination_reason == "no_corrector"

    def test_missing_parameters_is_uncorrectable(
        self, manager, corrector, payload, metadata
    ):
        outcome = manager.run(payload, None, metadata)
        assert not outcome.passed
        assert outcome.termination_reason == "uncorrectable_errors"
        corrector.correct_scenario.assert_not_called()

    def test_invalid_metadata_is_uncorrectable(
        self, manager, corrector, payload, metadata
    ):
        metadata["parameter_set_id"] = None
        outcome = manager.run(payload, PARAMETERS, metadata)
        assert outcome.termination_reason == "uncorrectable_errors"
        corrector.correct_scenario.assert_not_called()

    def test_crashing_validator_fails_closed(
        self, config, logger_manager, consistency, corrector, payload, metadata
    ):
        broken = MagicMock()
        broken.STAGE = "semantic"
        broken.validate.side_effect = RuntimeError("boom")
        mgr = ValidationManager(
            config=config,
            logger_manager=logger_manager,
            corrector=corrector,
            semantic_validator=broken,
            consistency_validator=consistency,
        )
        outcome = mgr.run(payload, PARAMETERS, metadata)
        assert not outcome.passed
        assert any(i.code == "VALIDATOR_ERROR" for i in outcome.final_report.errors)
        assert outcome.termination_reason == "uncorrectable_errors"
        corrector.correct_scenario.assert_not_called()

    def test_warnings_do_not_block_or_trigger_correction(
        self, manager, corrector, payload, metadata
    ):
        payload["regime_tags"].append("custom_tag")
        outcome = manager.run(payload, PARAMETERS, metadata)
        assert outcome.passed
        assert outcome.corrections == []
        assert outcome.final_report.warnings
        corrector.correct_scenario.assert_not_called()

    def test_result_records_shape(self, manager, corrector, payload, metadata):
        bad = with_text(
            payload, "narrative_arcs.catalyst", "Lorem ipsum dolor sit amet."
        )
        corrector.correct_scenario.return_value = copy.deepcopy(payload)
        outcome = manager.run(bad, PARAMETERS, metadata)

        records = outcome.to_result_records()

        assert len(records) == 2 * 3 + 1
        assert [r["correction_iteration"] for r in records[:3]] == [0, 0, 0]
        assert [r["correction_iteration"] for r in records[3:6]] == [1, 1, 1]
        assert [r["validation_stage"] for r in records[:3]] == [
            "structural",
            "semantic",
            "consistency",
        ]
        final = records[-1]
        assert final["validation_stage"] == "final"
        assert final["validator_name"] == "ValidationManager"
        assert final["passed"] is True
        assert final["execution_metadata"]["corrections"][0]["type"] == "llm"
        assert final["execution_metadata"]["llm_attempts"] == 1
        json.dumps(records)  # must be JSON serializable


# ======================================================================
# PERSISTENCE (ScenarioRepository.finalize_validation + manager.finalize)
# ======================================================================


class TestPersistence:
    def test_finalize_validated(
        self, manager, repository, scenario_row, payload, metadata
    ):
        outcome = manager.run(payload, PARAMETERS, metadata)

        record = manager.finalize(scenario_row["id"], outcome)

        assert record["status"] == "validated"
        assert record["validated_at"] is not None
        results = repository.get_validation_results(scenario_row["id"])
        assert len(results) == 4
        assert all(r["passed"] for r in results)

    def test_latest_result_is_final_record(
        self, manager, repository, scenario_row, payload, metadata
    ):
        outcome = manager.run(payload, PARAMETERS, metadata)
        manager.finalize(scenario_row["id"], outcome)

        latest = repository.get_latest_validation_result(scenario_row["id"])
        assert latest["validation_stage"] == "final"
        assert (
            repository.get_validation_results(scenario_row["id"])[0]["validation_stage"]
            == "final"
        )

    def test_finalize_rejected_persists_failures(
        self, manager, corrector, repository, scenario_row, payload, metadata
    ):
        bad = with_text(
            payload, "narrative_arcs.catalyst", "Lorem ipsum dolor sit amet."
        )
        corrector.correct_scenario.return_value = copy.deepcopy(bad)
        outcome = manager.run(bad, PARAMETERS, metadata)

        record = manager.finalize(scenario_row["id"], outcome)

        assert record["status"] == "rejected"
        assert record["validated_at"] is None
        latest = repository.get_latest_validation_result(scenario_row["id"])
        assert latest["passed"] is False
        assert latest["errors"][0]["code"] == "PLACEHOLDER_TEXT"
        assert (
            latest["execution_metadata"]["termination_reason"]
            == "max_correction_attempts_reached"
        )
        assert len(latest["execution_metadata"]["corrections"]) == 2

    def test_correction_history_round_trips(
        self, manager, repository, scenario_row, payload, metadata
    ):
        payload["target_horizon_years"] = 3
        outcome = manager.run(payload, PARAMETERS, metadata)
        manager.finalize(scenario_row["id"], outcome)

        latest = repository.get_latest_validation_result(scenario_row["id"])
        change = latest["execution_metadata"]["corrections"][0]["changes"][0]
        assert change == {"field": "target_horizon_years", "before": 3, "after": 12}

    def test_validated_status_requires_passing_final_iteration(
        self, repository, scenario_row
    ):
        failing = [
            {
                "validation_stage": "structural",
                "validator_name": "StructuralValidator",
                "passed": False,
                "correction_iteration": 0,
            }
        ]
        with pytest.raises(ValueError):
            repository.finalize_validation(scenario_row["id"], failing, "validated")
        assert repository.get_validation_results(scenario_row["id"]) == []
        assert repository.get_by_id(scenario_row["id"])["status"] == "draft"

    def test_earlier_failures_do_not_block_validated(self, repository, scenario_row):
        history = [
            {
                "validation_stage": "semantic",
                "validator_name": "S",
                "passed": False,
                "correction_iteration": 0,
            },
            {
                "validation_stage": "semantic",
                "validator_name": "S",
                "passed": True,
                "correction_iteration": 1,
            },
        ]
        record = repository.finalize_validation(
            scenario_row["id"], history, "validated"
        )
        assert record["status"] == "validated"

    def test_unknown_scenario_returns_none_and_writes_nothing(
        self, repository, database
    ):
        result = repository.finalize_validation(
            "missing",
            [{"validation_stage": "final", "validator_name": "V", "passed": True}],
            "validated",
        )
        assert result is None
        assert (
            database.fetchone("SELECT COUNT(*) AS n FROM validation_results")["n"] == 0
        )

    def test_invalid_item_writes_nothing(self, repository, scenario_row):
        items = [
            {"validation_stage": "structural", "validator_name": "V", "passed": True},
            {"validation_stage": "semantic", "validator_name": "V", "passed": "yes"},
        ]
        with pytest.raises(TypeError):
            repository.finalize_validation(scenario_row["id"], items, "rejected")
        assert repository.get_validation_results(scenario_row["id"]) == []

    def test_invalid_final_status(self, repository, scenario_row):
        item = [{"validation_stage": "final", "validator_name": "V", "passed": True}]
        for status in ("draft", "archived", "bogus"):
            with pytest.raises(ValueError):
                repository.finalize_validation(scenario_row["id"], item, status)

    def test_empty_results_rejected(self, repository, scenario_row):
        with pytest.raises(ValueError):
            repository.finalize_validation(scenario_row["id"], [], "rejected")

    def test_database_failure_rolls_back_everything(
        self, repository, scenario_row, monkeypatch
    ):
        def boom(*args, **kwargs):
            raise DatabaseError("simulated failure")

        monkeypatch.setattr(repository, "update_status", boom)
        items = [
            {"validation_stage": "final", "validator_name": "V", "passed": True},
            {
                "validation_stage": "final",
                "validator_name": "V",
                "passed": True,
                "correction_iteration": 0,
            },
        ]
        with pytest.raises(DatabaseError):
            repository.finalize_validation(scenario_row["id"], items, "validated")

        assert repository.get_validation_results(scenario_row["id"]) == []
        assert repository.get_by_id(scenario_row["id"])["status"] == "draft"

    def test_joins_callers_transaction(self, database, repository, scenario_row):
        item = [{"validation_stage": "final", "validator_name": "V", "passed": True}]
        with database.transaction():
            record = repository.finalize_validation(
                scenario_row["id"], item, "validated"
            )
        assert record["status"] == "validated"
        assert len(repository.get_validation_results(scenario_row["id"])) == 1

    def test_manager_finalize_requires_repository(
        self, config, logger_manager, consistency, payload, metadata
    ):
        mgr = ValidationManager(
            config=config,
            logger_manager=logger_manager,
            consistency_validator=consistency,
        )
        outcome = mgr.run(payload, PARAMETERS, metadata)
        with pytest.raises(ValidationConfigurationError):
            mgr.finalize("any", outcome)

    def test_manager_finalize_unknown_scenario(self, manager, payload, metadata):
        outcome = manager.run(payload, PARAMETERS, metadata)
        with pytest.raises(ValueError):
            manager.finalize("missing", outcome)

    def test_add_validation_result_behaviour_unchanged(self, repository, scenario_row):
        created = repository.add_validation_result(
            scenario_id=scenario_row["id"],
            validation_stage="structural",
            validator_name="StructuralValidator",
            passed=True,
            warnings=[{"code": "X"}],
            correction_iteration=1,
            execution_metadata={"k": "v"},
        )
        assert created["passed"] is True
        assert created["warnings"] == [{"code": "X"}]
        assert created["correction_iteration"] == 1
        assert created["execution_metadata"] == {"k": "v"}

        with pytest.raises(TypeError):
            repository.add_validation_result(scenario_row["id"], "s", "v", passed=1)
        with pytest.raises(ValueError):
            repository.add_validation_result(scenario_row["id"], " ", "v", passed=True)
        with pytest.raises(ValueError):
            repository.add_validation_result(
                scenario_row["id"], "s", "v", passed=True, correction_iteration=-1
            )


# ======================================================================
# GENERATOR INTEGRATION (mocked Ollama and narrative generator)
# ======================================================================


@pytest.fixture
def generated_parameters(config, logger_manager) -> dict:
    gen = SpeculativeParameterGenerator(config=config, logger_manager=logger_manager)
    return gen.generate_parameters(random_seed=42)


@pytest.fixture
def mock_ollama() -> MagicMock:
    client = MagicMock()
    client.model = "Gemma3:4b"
    return client


@pytest.fixture
def generator_env(database, config, logger_manager, mock_ollama, generated_parameters):
    experiment_id, parameter_set_id = insert_experiment_and_parameters(
        database, generated_parameters
    )
    generator = ScenarioGenerator(
        database=database,
        config=config,
        logger_manager=logger_manager,
        ollama_client=mock_ollama,
    )
    generator.narrative_generator = MagicMock()

    spec = ParameterMapper().map_to_scenario_specification(generated_parameters)
    good = make_payload(spec)

    return {
        "generator": generator,
        "experiment_id": experiment_id,
        "parameter_set_id": parameter_set_id,
        "parameters": generated_parameters,
        "good": good,
        "ollama": mock_ollama,
        "repository": ScenarioRepository(database),
    }


def run_generator(env, **kwargs):
    return env["generator"].generate_scenario_from_parameters(
        parameters=env["parameters"],
        experiment_id=env["experiment_id"],
        parameter_set_id=env["parameter_set_id"],
        random_seed=42,
        **kwargs,
    )


class TestGeneratorIntegration:
    def test_valid_scenario_is_validated_and_history_stored(self, generator_env):
        env = generator_env
        env["generator"].narrative_generator.generate_narrative.return_value = env[
            "good"
        ]

        record = run_generator(env)

        assert record["status"] == "validated"
        assert record["title"] == env["good"]["title"]
        assert record["assembled_data"]["validation"]["status"] == "validated"
        assert record["assembled_data"]["correction_attempts"] == 0
        env["ollama"].generate_json.assert_not_called()
        results = env["repository"].get_validation_results(record["id"])
        assert {r["validation_stage"] for r in results} == {
            "structural",
            "semantic",
            "consistency",
            "final",
        }

    def test_wrong_derived_fields_repaired_without_llm_call(self, generator_env):
        env = generator_env
        bad = copy.deepcopy(env["good"])
        bad["target_horizon_years"] = 1 if bad["target_horizon_years"] != 1 else 2
        bad["regime_tags"] = ["custom_only"]
        env["generator"].narrative_generator.generate_narrative.return_value = bad

        record = run_generator(env)

        assert record["status"] == "validated"
        assert record["assembled_data"]["correction_attempts"] == 0
        env["ollama"].generate_json.assert_not_called()
        latest = env["repository"].get_latest_validation_result(record["id"])
        assert latest["execution_metadata"]["repairs_applied"] == 1
        assert (
            latest["execution_metadata"]["corrections"][0]["type"]
            == "deterministic_repair"
        )

    def test_llm_correction_path(self, generator_env):
        env = generator_env
        bad = with_text(
            env["good"], "narrative_arcs.catalyst", "Lorem ipsum dolor sit amet."
        )
        env["generator"].narrative_generator.generate_narrative.return_value = bad
        env["ollama"].generate_json.return_value = copy.deepcopy(env["good"])

        record = run_generator(env)

        assert record["status"] == "validated"
        assert record["assembled_data"]["correction_attempts"] == 1
        assert env["ollama"].generate_json.call_count == 1
        assert "Lorem" not in record["narrative"]

    def test_failed_scenario_is_persisted_as_rejected_then_raises(self, generator_env):
        env = generator_env
        bad = with_text(
            env["good"], "narrative_arcs.catalyst", "Lorem ipsum dolor sit amet."
        )
        env["generator"].narrative_generator.generate_narrative.return_value = bad
        env["ollama"].generate_json.return_value = copy.deepcopy(bad)

        with pytest.raises(ScenarioGenerationError) as info:
            run_generator(env)

        assert env["ollama"].generate_json.call_count == 2
        assert info.value.scenario_id is not None
        assert any("PLACEHOLDER_TEXT" in e for e in info.value.validation_errors)

        stored = env["repository"].get_by_id(info.value.scenario_id)
        assert stored["status"] == "rejected"
        assert stored["validated_at"] is None
        assert env["repository"].count(status="validated") == 0
        latest = env["repository"].get_latest_validation_result(stored["id"])
        assert latest["passed"] is False
        assert latest["execution_metadata"]["llm_attempts"] == 2

    def test_prompt_version_comes_from_narrative_generator(
        self, generator_env, config, logger_manager
    ):
        env = generator_env
        env["generator"].narrative_generator = NarrativeGenerator(
            ollama_client=env["ollama"], config=config, logger_manager=logger_manager
        )
        env["ollama"].generate_json.return_value = env["good"]

        record = run_generator(env)

        assert record["status"] == "validated"
        assert record["prompt_version"] == NarrativeGenerator.PROMPT_VERSION
        sent = env["ollama"].generate_json.call_args.kwargs["prompt"]
        assert "snake_case" in sent  # the loaded template, not an inline prompt

    def test_narrative_generation_receives_the_scenario_seed(self, generator_env):
        env = generator_env
        narrative = env["generator"].narrative_generator
        narrative.generate_narrative.return_value = env["good"]

        run_generator(env)  # random_seed=42

        assert narrative.generate_narrative.call_args.kwargs["seed"] == 42

    def test_prompt_version_falls_back_for_other_narrative_generators(
        self, generator_env
    ):
        env = generator_env
        env["generator"].narrative_generator.generate_narrative.return_value = env[
            "good"
        ]
        assert run_generator(env)["prompt_version"] == "v1.0"

    def test_per_call_attempt_override(self, generator_env):
        env = generator_env
        bad = with_text(
            env["good"], "narrative_arcs.catalyst", "Lorem ipsum dolor sit amet."
        )
        env["generator"].narrative_generator.generate_narrative.return_value = bad

        with pytest.raises(ScenarioGenerationError):
            run_generator(env, max_correction_attempts=0)

        env["ollama"].generate_json.assert_not_called()

    def test_malformed_output_is_rejected_not_crashing(self, generator_env):
        env = generator_env
        env["generator"].narrative_generator.generate_narrative.return_value = {
            "title": 5,
            "narrative_arcs": "not an object",
        }
        env["ollama"].generate_json.return_value = {"title": 5}

        with pytest.raises(ScenarioGenerationError) as info:
            run_generator(env)

        stored = env["repository"].get_by_id(info.value.scenario_id)
        assert stored["status"] == "rejected"
        assert stored["title"] is None

    def test_without_repository_returns_dict_or_raises(
        self, config, logger_manager, mock_ollama, generated_parameters
    ):
        generator = ScenarioGenerator(
            database=None,
            config=config,
            logger_manager=logger_manager,
            ollama_client=mock_ollama,
        )
        generator.narrative_generator = MagicMock()
        spec = ParameterMapper().map_to_scenario_specification(generated_parameters)
        good = make_payload(spec)

        generator.narrative_generator.generate_narrative.return_value = good
        scenario = generator.generate_scenario_from_parameters(
            generated_parameters, "exp-1", parameter_set_id="pset-1", random_seed=42
        )
        assert scenario["title"] == good["title"]
        assert scenario["parameter_set_id"] == "pset-1"

        generator.narrative_generator.generate_narrative.return_value = with_text(
            good, "narrative_arcs.catalyst", "Lorem ipsum dolor sit amet."
        )
        mock_ollama.generate_json.return_value = with_text(
            good, "narrative_arcs.catalyst", "Lorem ipsum dolor sit amet."
        )
        with pytest.raises(ScenarioGenerationError) as info:
            generator.generate_scenario_from_parameters(
                generated_parameters, "exp-1", parameter_set_id="pset-1"
            )
        assert info.value.scenario_id is None
