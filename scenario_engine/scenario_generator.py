"""
OASIOS — Scenario Generator
============================================================
Coordinates parameter mapping, narrative generation, validation,
automated correction, and SQLite persistence.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from jsonschema import Draft7Validator

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager, logging_manager
from core.ollama_client import OllamaClient
from database.repositories.scenario_repository import ScenarioRepository
from parameter_engine.parameter_mapper import ParameterMapper
from scenario_engine.information_extractor import InformationExtractor
from scenario_engine.narrative_generator import NarrativeGenerator
from scenario_engine.provenance_manager import ProvenanceManager
from scenario_engine.scenario_assembler import ScenarioAssembler
from scenario_engine.scenario_corrector import ScenarioCorrector
from validation.validation_manager import ValidationManager


class ScenarioGenerationError(Exception):
    """
    Raised when scenario generation or validation fails.

    Attributes:
        scenario_id: ID of the persisted ``rejected`` scenario, if one was
            stored for the failed attempt.
        validation_errors: Final-iteration validation errors.
    """

    def __init__(
        self,
        message: str = "",
        scenario_id: Optional[str] = None,
        validation_errors: Optional[list[str]] = None,
    ) -> None:
        super().__init__(message)
        self.scenario_id = scenario_id
        self.validation_errors = list(validation_errors or [])


class ScenarioGenerator:
    """High-level coordinator for speculative scenario generation pipelines."""

    GENERATION_METHOD = "speculative"
    GENERATOR_VERSION = "0.1.0"

    def __init__(
        self,
        database: Optional[Any] = None,
        config: Optional[ConfigManager] = None,
        logger_manager: Optional[LoggingManager] = None,
        ollama_client: Optional[OllamaClient] = None,
        scenario_repository: Optional[ScenarioRepository] = None,
        validation_manager: Optional[ValidationManager] = None,
    ) -> None:
        self.config = config if config is not None else ConfigManager()
        self.logger_manager = (
            logger_manager if logger_manager is not None else logging_manager
        )
        self.ollama_client = (
            ollama_client if ollama_client is not None else OllamaClient()
        )
        self.scenario_repository = (
            scenario_repository
            if scenario_repository is not None
            else (ScenarioRepository(database) if database is not None else None)
        )

        self.mapper = ParameterMapper()
        self.narrative_generator = NarrativeGenerator(
            ollama_client=self.ollama_client,
            config=self.config,
            logger_manager=self.logger_manager,
        )
        self.corrector = ScenarioCorrector(ollama_client=self.ollama_client)
        self.logger = self.logger_manager.get_logger("application")

        self.schema = self._load_schema()
        self._json_validator = Draft7Validator(self.schema) if self.schema else None

        self.validation_manager = (
            validation_manager
            if validation_manager is not None
            else ValidationManager(
                config=self.config,
                logger_manager=self.logger_manager,
                scenario_repository=self.scenario_repository,
                corrector=self.corrector,
                schema=self.schema,
            )
        )

    def _load_schema(self) -> Optional[dict[str, Any]]:
        schema_path = self.config.config_dir / "schemas" / "scenario_schema.json"
        if not schema_path.exists():
            return None
        text = schema_path.read_text(encoding="utf-8").strip()
        if not text:
            return None
        return json.loads(text)

    def validate_scenario(self, scenario: dict[str, Any]) -> list[str]:
        """Validate scenario dictionary against schema. Returns list of errors."""
        if self._json_validator is None:
            return []
        errors = []
        for err in sorted(
            self._json_validator.iter_errors(scenario),
            key=lambda e: list(e.path),
        ):
            loc = ".".join(str(p) for p in err.path) if err.path else "<root>"
            errors.append(f"Schema error at {loc}: {err.message}")
        return errors

    @staticmethod
    def _text_or_none(value: Any) -> Optional[str]:
        return value if isinstance(value, str) else None

    def _prompt_version(self) -> str:
        """Prompt template version reported by the narrative generator."""
        version = getattr(self.narrative_generator, "PROMPT_VERSION", None)
        return version if isinstance(version, str) and version else "v1.0"

    def generate_scenario_from_parameters(
        self,
        parameters: dict[str, Any],
        experiment_id: str,
        parameter_set_id: Optional[str] = None,
        random_seed: Optional[int] = None,
        max_correction_attempts: Optional[int] = None,
        generation_method: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Generate, validate, correct, and persist a scenario from parameters.

        Validation, deterministic repair, LLM correction and the correction
        limit are handled by ``ValidationManager``. ``max_correction_attempts``
        overrides ``settings.validation.max_correction_attempts`` for this call.

        A scenario that fails final validation is persisted with status
        ``rejected`` together with its validation history, and
        ``ScenarioGenerationError`` is raised (its ``scenario_id`` attribute
        identifies the stored record). Only scenarios that pass final
        validation receive status ``validated``.
        """
        if not isinstance(experiment_id, str) or not experiment_id.strip():
            raise ValueError("experiment_id must be a non-empty string.")

        if parameter_set_id is None:
            raise ValueError("parameter_set_id is required to persist scenarios.")

        effective_method = str(generation_method or self.GENERATION_METHOD)

        spec = self.mapper.map_to_scenario_specification(
            parameters=parameters,
            parameter_set_id=parameter_set_id,
            generation_method=effective_method,
            random_seed=random_seed,
        )

        multi_asi_block = (
            parameters.get("multi_asi")
            if isinstance(parameters.get("multi_asi"), dict)
            else None
        )
        prompt_context = spec["prompt_context"]
        prompt_path = None
        if multi_asi_block is not None:
            from pathlib import Path as _Path

            m_lines = [
                "",
                "Multi-ASI specification (multi_asi):",
                *(f"- {k}: {v}" for k, v in multi_asi_block.items()),
            ]
            prompt_context = prompt_context + "\n" + "\n".join(m_lines)
            candidate_prompt = (
                _Path(__file__).resolve().parents[1]
                / "prompts"
                / "multi_asi_narrative_v1.txt"
            )
            if candidate_prompt.exists():
                prompt_path = candidate_prompt

        gen_kwargs_narr: dict[str, Any] = {
            "prompt_context": prompt_context,
            "schema": self.schema,
            "experiment_id": experiment_id,
            "seed": random_seed,
        }
        if prompt_path is not None:
            gen_kwargs_narr["prompt_path"] = prompt_path
        raw_output = self.narrative_generator.generate_narrative(**gen_kwargs_narr)

        outcome = self.validation_manager.run(
            payload=raw_output,
            parameters=parameters,
            metadata={
                "parameter_set_id": parameter_set_id,
                "generation_method": effective_method,
                "random_seed": random_seed,
            },
            experiment_id=experiment_id,
            schema=self.schema,
            max_correction_attempts=max_correction_attempts,
        )

        final_payload = outcome.payload

        scenario = ScenarioAssembler.assemble(
            raw_output=final_payload if isinstance(final_payload, dict) else {},
            parameter_set_id=parameter_set_id,
            generation_method=effective_method,
            random_seed=random_seed,
        )

        raw_rendered = (
            self.narrative_generator._build_prompt(spec["prompt_context"])
            if hasattr(self.narrative_generator, "_build_prompt")
            else spec["prompt_context"]
        )
        rendered_prompt = (
            raw_rendered
            if isinstance(raw_rendered, str)
            else str(spec["prompt_context"])
        )
        prompt_hash = ProvenanceManager.hash_text(rendered_prompt)
        raw_digest = (
            self.ollama_client.get_model_digest()
            if hasattr(self.ollama_client, "get_model_digest")
            else None
        )
        model_digest = (
            raw_digest.strip()
            if isinstance(raw_digest, str) and raw_digest.strip()
            else None
        )
        code_commit = ProvenanceManager.get_git_commit()
        raw_model = getattr(self.ollama_client, "model", None)
        raw_temp = getattr(self.ollama_client, "temperature", None)
        raw_ka = getattr(self.ollama_client, "keep_alive", None)
        sampling_parameters = {
            "model": raw_model if isinstance(raw_model, str) else str(raw_model),
            "model_digest": model_digest,
            "seed": random_seed,
            "temperature": (
                float(raw_temp)
                if isinstance(raw_temp, (int, float)) and not isinstance(raw_temp, bool)
                else None
            ),
            "keep_alive": (
                raw_ka
                if isinstance(raw_ka, (int, float, str))
                and not isinstance(raw_ka, bool)
                else None
            ),
        }
        provenance = ProvenanceManager.build_metadata(
            generator_class=self.__class__.__name__,
            generator_version=self.GENERATOR_VERSION,
            random_seed=random_seed,
            extra={
                "prompt_hash": prompt_hash,
                "model_digest": model_digest,
                "sampling_parameters": sampling_parameters,
                "code_commit": code_commit,
            },
        )

        arcs = scenario.get("narrative_arcs")
        if not isinstance(arcs, dict):
            arcs = {}

        narrative_text = "\n\n".join(
            f"{stage.upper()}: {arcs.get(stage, '')}"
            for stage in (
                "catalyst",
                "acceleration",
                "inflection_point",
                "stabilization",
            )
            if arcs.get(stage)
        )

        extracted_insights = InformationExtractor.extract_structured_insights(scenario)
        assembled_payload = {
            "scenario": scenario,
            "provenance": provenance,
            "correction_attempts": outcome.llm_attempts,
            "validation": outcome.summary(),
            "extracted_insights": extracted_insights,
        }

        if self.scenario_repository is None:
            if not outcome.passed:
                raise ScenarioGenerationError(
                    f"Scenario failed validation "
                    f"({outcome.termination_reason}): {outcome.format_errors()}",
                    validation_errors=outcome.format_errors(),
                )
            return scenario

        record = self.scenario_repository.create(
            experiment_id=experiment_id,
            parameter_set_id=parameter_set_id,
            generation_method=effective_method,
            title=self._text_or_none(scenario.get("title")),
            summary=self._text_or_none(scenario.get("executive_summary")),
            narrative=narrative_text,
            structured_data=parameters,
            assembled_data=assembled_payload,
            model_name=self.ollama_client.model,
            model_version=model_digest or "unpinned",
            prompt_version=(
                "multi_asi_v1.0"
                if multi_asi_block is not None
                else self._prompt_version()
            ),
            schema_version=(
                "2.0"
                if multi_asi_block is not None
                else str(self.config.get("experiments.schema_version", "0.1.0"))
            ),
            random_seed=random_seed,
        )

        record = self.validation_manager.finalize(record["id"], outcome)

        if not outcome.passed:
            raise ScenarioGenerationError(
                f"Scenario {record['id']} was rejected "
                f"({outcome.termination_reason}): {outcome.format_errors()}",
                scenario_id=record["id"],
                validation_errors=outcome.format_errors(),
            )

        return record
