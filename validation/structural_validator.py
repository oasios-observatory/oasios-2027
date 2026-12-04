"""
OASIOS — Structural Validator
============================================================

Validates scenario structure against ``scenario_schema.json`` and checks
assembly metadata.

The validator is fail-closed: if the schema cannot be loaded it raises
``ValidationConfigurationError`` instead of silently passing everything.

The scenario payload (the schema's eight narrative keys) and the assembly
metadata (``parameter_set_id``, ``generation_method``, ``random_seed``) are
validated separately because the schema forbids additional properties.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from jsonschema import Draft7Validator
from jsonschema.exceptions import SchemaError

from core.config_manager import ConfigManager
from validation.results import (
    STAGE_STRUCTURAL,
    ValidationConfigurationError,
    ValidationIssue,
    ValidatorResult,
)


class StructuralValidator:
    """Schema and structural validation."""

    STAGE = STAGE_STRUCTURAL

    VALID_GENERATION_METHODS = ("speculative", "evidence_based", "genetic")

    def __init__(
        self,
        schema: Optional[dict[str, Any]] = None,
        config: Optional[ConfigManager] = None,
    ) -> None:
        if schema is None:
            schema = self._load_schema(config)

        if not isinstance(schema, dict) or not schema:
            raise ValidationConfigurationError(
                "Scenario schema must be a non-empty dictionary."
            )

        try:
            Draft7Validator.check_schema(schema)
        except SchemaError as exc:
            raise ValidationConfigurationError(
                f"Scenario schema is not a valid JSON Schema: {exc.message}"
            ) from exc

        self.schema = schema
        self._validator = Draft7Validator(schema)

    @staticmethod
    def _load_schema(config: Optional[ConfigManager]) -> dict[str, Any]:
        config = config if config is not None else ConfigManager()
        path = config.config_dir / "schemas" / "scenario_schema.json"

        if not path.exists():
            raise ValidationConfigurationError(
                f"Scenario schema not found: {path}"
            )

        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValidationConfigurationError(
                f"Scenario schema could not be read: {path} ({exc})"
            ) from exc

    def validate(
        self,
        scenario: Any,
        *,
        parameters: Optional[dict[str, Any]] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> ValidatorResult:
        """Validate the narrative payload and, if given, its metadata."""

        issues: list[ValidationIssue] = []

        for error in sorted(
            self._validator.iter_errors(scenario),
            key=lambda e: [str(p) for p in e.absolute_path],
        ):
            path = (
                ".".join(str(p) for p in error.absolute_path)
                if error.absolute_path
                else "<root>"
            )
            issues.append(
                ValidationIssue(
                    code="SCHEMA_VIOLATION",
                    path=path,
                    message=error.message,
                )
            )

        if metadata is not None:
            issues.extend(self._check_metadata(metadata))

        return ValidatorResult(
            stage=self.STAGE,
            validator_name=type(self).__name__,
            issues=issues,
        )

    def _check_metadata(self, metadata: dict[str, Any]) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []

        def bad(field_name: str, message: str) -> None:
            issues.append(
                ValidationIssue(
                    code="METADATA_INVALID",
                    path=f"metadata.{field_name}",
                    message=message,
                )
            )

        parameter_set_id = metadata.get("parameter_set_id")
        if not isinstance(parameter_set_id, str) or not parameter_set_id.strip():
            bad("parameter_set_id", "must be a non-empty string")

        method = metadata.get("generation_method")
        if method not in self.VALID_GENERATION_METHODS:
            bad(
                "generation_method",
                f"must be one of {list(self.VALID_GENERATION_METHODS)}",
            )

        seed = metadata.get("random_seed")
        if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int)):
            bad("random_seed", "must be an integer or null")

        return issues
