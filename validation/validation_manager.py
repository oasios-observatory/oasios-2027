"""
OASIOS — Validation Manager
============================================================

Coordinates scenario validation:

    validate -> (deterministic repair) -> (LLM correction) -> revalidate

Responsibilities:
    * Run the structural, semantic and consistency validators.
    * Aggregate results and decide whether correction is appropriate.
    * Repair parameter-derived fields in code before any LLM call.
    * Enforce the LLM correction-attempt limit.
    * Persist the outcome through ``ScenarioRepository`` and log it.

The manager contains no SQL and no HTTP. The corrector is injected (it is
never imported here) so that ``validation/`` and ``scenario_engine/`` stay
free of circular imports.

Configuration (``config/settings.json``, read as ``settings.validation.*``):
    max_correction_attempts        default 2
    repair_parameter_fields        default true
    semantic.min_section_words     default 5
    semantic.min_summary_words     default 8
    semantic.duplicate_similarity_threshold   default 0.8
    semantic.require_latin_script  default true
    consistency.strategic_decisiveness_tolerance   default 0.05
"""

from __future__ import annotations

import copy
import time
from typing import Any, Optional

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager, logging_manager
from validation.consistency_validator import (
    ConsistencyValidator,
    find_tag_contradictions,
)
from validation.results import (
    ValidationConfigurationError,
    ValidationIssue,
    ValidationOutcome,
    ValidationReport,
    ValidatorResult,
)
from validation.semantic_validator import SemanticValidator
from validation.structural_validator import StructuralValidator

# Errors that editing the narrative cannot fix. Their presence stops the
# correction loop immediately instead of wasting LLM calls.
UNCORRECTABLE_CODES = frozenset(
    {
        "VALIDATOR_ERROR",
        "PARAMETERS_UNAVAILABLE",
        "PARAMETERS_INVALID",
        "METADATA_INVALID",
    }
)


class ValidationManager:
    """Validation workflow coordinator."""

    def __init__(
        self,
        config: Optional[ConfigManager] = None,
        logger_manager: Optional[LoggingManager] = None,
        scenario_repository: Optional[Any] = None,
        corrector: Optional[Any] = None,
        schema: Optional[dict[str, Any]] = None,
        structural_validator: Optional[StructuralValidator] = None,
        semantic_validator: Optional[SemanticValidator] = None,
        consistency_validator: Optional[ConsistencyValidator] = None,
    ) -> None:
        self.config = config if config is not None else ConfigManager()
        self.logger_manager = (
            logger_manager if logger_manager is not None else logging_manager
        )
        self.scenario_repository = scenario_repository
        self.corrector = corrector

        self.structural = (
            structural_validator
            if structural_validator is not None
            else StructuralValidator(schema=schema, config=self.config)
        )
        self.semantic = (
            semantic_validator
            if semantic_validator is not None
            else SemanticValidator(
                min_section_words=int(self._cfg("semantic.min_section_words", 5)),
                min_summary_words=int(self._cfg("semantic.min_summary_words", 8)),
                duplicate_similarity_threshold=float(
                    self._cfg("semantic.duplicate_similarity_threshold", 0.8)
                ),
                require_latin_script=bool(
                    self._cfg("semantic.require_latin_script", True)
                ),
            )
        )
        self.consistency = (
            consistency_validator
            if consistency_validator is not None
            else ConsistencyValidator(
                decisiveness_tolerance=float(
                    self._cfg("consistency.strategic_decisiveness_tolerance", 0.05)
                )
            )
        )

        self.max_correction_attempts = self._check_attempts(
            self._cfg("max_correction_attempts", 2)
        )
        self.repair_parameter_fields = bool(self._cfg("repair_parameter_fields", True))

        self.logger = self.logger_manager.get_logger("validation")

    # ------------------------------------------------------------------

    def _cfg(self, key: str, default: Any) -> Any:
        return self.config.get(f"settings.validation.{key}", default)

    @staticmethod
    def _check_attempts(value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("max_correction_attempts must be a non-negative integer.")
        return value

    @property
    def validators(self) -> tuple[Any, ...]:
        return (self.structural, self.semantic, self.consistency)

    # ------------------------------------------------------------------
    # SINGLE-PASS VALIDATION (pure: no correction, no persistence)
    # ------------------------------------------------------------------

    def validate(
        self,
        payload: Any,
        parameters: Optional[dict[str, Any]] = None,
        metadata: Optional[dict[str, Any]] = None,
        iteration: int = 0,
        correction: Optional[dict[str, Any]] = None,
    ) -> ValidationReport:
        """Run every validator once. A crashing validator fails closed."""

        results: list[ValidatorResult] = []

        for validator in self.validators:
            started = time.perf_counter()
            try:
                result = validator.validate(
                    payload, parameters=parameters, metadata=metadata
                )
            except Exception as exc:  # noqa: BLE001 - fail closed
                result = ValidatorResult(
                    stage=validator.STAGE,
                    validator_name=type(validator).__name__,
                    issues=[
                        ValidationIssue(
                            "VALIDATOR_ERROR", f"{type(exc).__name__}: {exc}"
                        )
                    ],
                )
            result.duration_seconds = time.perf_counter() - started
            results.append(result)

        return ValidationReport(
            iteration=iteration, results=results, correction=correction
        )

    # ------------------------------------------------------------------
    # DETERMINISTIC REPAIR
    # ------------------------------------------------------------------

    def _expected_fields(
        self, parameters: Optional[dict[str, Any]]
    ) -> Optional[dict[str, Any]]:
        if parameters is None:
            return None
        try:
            return self.consistency.expected_fields(parameters)
        except ValueError:
            return None

    def repair_payload(
        self, payload: Any, expected: dict[str, Any]
    ) -> tuple[Any, list[dict[str, Any]]]:
        """
        Overwrite parameter-derived fields that are wrong or missing.

        Only ``target_horizon_years``, ``emergence_profile`` and
        ``regime_tags`` are touched; narrative text never is. Returns the
        repaired copy and a list of ``{field, before, after}`` changes.
        """
        if not isinstance(payload, dict):
            return payload, []

        repaired = copy.deepcopy(payload)
        changes: list[dict[str, Any]] = []

        def change(name: str, after: Any) -> None:
            changes.append(
                {
                    "field": name,
                    "before": repaired.get(name),
                    "after": copy.deepcopy(after),
                }
            )
            repaired[name] = copy.deepcopy(after)

        horizon = repaired.get("target_horizon_years")
        if isinstance(horizon, bool) or horizon != expected["target_horizon_years"]:
            change("target_horizon_years", expected["target_horizon_years"])

        want = expected["emergence_profile"]
        profile = repaired.get("emergence_profile")
        profile_ok = (
            isinstance(profile, dict)
            and set(profile) == set(want)
            and all(
                profile[k] == want[k]
                for k in ("mode", "takeoff_speed", "capability_pace")
            )
            and self.consistency.decisiveness_matches(
                profile["strategic_decisiveness"], want["strategic_decisiveness"]
            )
        )
        if not profile_ok:
            change("emergence_profile", want)

        tags = repaired.get("regime_tags")
        tags_ok = (
            isinstance(tags, list)
            and all(isinstance(t, str) for t in tags)
            and set(expected["regime_tags"]) <= set(tags)
            and not find_tag_contradictions(tags)
        )
        if not tags_ok:
            change("regime_tags", expected["regime_tags"])

        return repaired, changes

    # ------------------------------------------------------------------
    # FULL WORKFLOW (no persistence)
    # ------------------------------------------------------------------

    @staticmethod
    def _has_uncorrectable(report: ValidationReport) -> bool:
        return any(issue.code in UNCORRECTABLE_CODES for issue in report.errors)

    def _log_report(self, entity: str, report: ValidationReport) -> None:
        self.logger_manager.log_validation(
            entity_id=entity,
            validation_type=f"ITERATION_{report.iteration}",
            status="PASSED" if report.passed else "FAILED",
            details=f"errors={len(report.errors)} warnings={len(report.warnings)}",
        )

    def run(
        self,
        payload: Any,
        parameters: Optional[dict[str, Any]] = None,
        metadata: Optional[dict[str, Any]] = None,
        experiment_id: Optional[str] = None,
        schema: Optional[dict[str, Any]] = None,
        max_correction_attempts: Optional[int] = None,
    ) -> ValidationOutcome:
        """
        Validate, correct and revalidate a scenario payload.

        Order of correction steps:
            1. One deterministic repair of parameter-derived fields.
            2. Up to ``max_correction_attempts`` LLM corrections.

        The input payload is never mutated. Nothing is persisted here.
        """
        limit = (
            self.max_correction_attempts
            if max_correction_attempts is None
            else self._check_attempts(max_correction_attempts)
        )
        schema = schema if schema is not None else self.structural.schema
        entity = str((metadata or {}).get("parameter_set_id") or "unsaved-scenario")
        base_seed = (metadata or {}).get("random_seed")
        if isinstance(base_seed, bool) or not isinstance(base_seed, int):
            base_seed = None

        current = copy.deepcopy(payload)
        corrections: list[dict[str, Any]] = []
        iteration = 0
        llm_attempts = 0

        report = self.validate(current, parameters, metadata, iteration)
        reports = [report]
        self._log_report(entity, report)

        expected = self._expected_fields(parameters)

        def apply_repair(source: Any) -> tuple[Any, list[dict[str, Any]]]:
            if not self.repair_parameter_fields or expected is None:
                return source, []
            return self.repair_payload(source, expected)

        # Step 1: deterministic repair (free; no LLM call).
        if not report.passed and not self._has_uncorrectable(report):
            repaired, changes = apply_repair(current)
            if changes:
                iteration += 1
                correction = {
                    "iteration": iteration,
                    "type": "deterministic_repair",
                    "changes": changes,
                }
                corrections.append(correction)
                current = repaired
                report = self.validate(
                    current, parameters, metadata, iteration, correction
                )
                reports.append(report)
                self._log_report(entity, report)

        # Step 2: LLM correction loop.
        reason = "passed"
        while not report.passed:
            if self._has_uncorrectable(report):
                reason = "uncorrectable_errors"
                break
            if self.corrector is None:
                reason = "no_corrector"
                break
            if llm_attempts >= limit:
                reason = "max_correction_attempts_reached"
                break

            llm_attempts += 1
            iteration += 1
            feedback = [issue.format() for issue in report.errors]

            self.logger.warning(
                "Scenario validation failed (LLM correction %d/%d): %d error(s)",
                llm_attempts,
                limit,
                len(feedback),
            )

            # Each attempt gets its own deterministic seed so a retry cannot
            # simply reproduce the previous attempt's sampling.
            request: dict[str, Any] = {
                "invalid_output": current,
                "validation_errors": feedback,
                "schema": schema,
                "experiment_id": experiment_id,
            }
            if base_seed is not None:
                request["seed"] = base_seed + llm_attempts

            try:
                corrected = self.corrector.correct_scenario(**request)
            except Exception as exc:  # noqa: BLE001
                corrections.append(
                    {
                        "iteration": iteration,
                        "type": "llm",
                        "status": "failed",
                        "error": f"{type(exc).__name__}: {exc}",
                        "feedback": feedback,
                    }
                )
                self.logger.error("Scenario correction failed: %s", exc)
                reason = "correction_failed"
                break

            corrected, post_repairs = apply_repair(corrected)
            correction = {
                "iteration": iteration,
                "type": "llm",
                "status": "applied",
                "feedback": feedback,
                "post_repairs": post_repairs,
            }
            corrections.append(correction)
            current = copy.deepcopy(corrected)
            report = self.validate(current, parameters, metadata, iteration, correction)
            reports.append(report)
            self._log_report(entity, report)

        if report.passed:
            reason = "passed"

        return ValidationOutcome(
            payload=current,
            reports=reports,
            corrections=corrections,
            llm_attempts=llm_attempts,
            max_correction_attempts=limit,
            termination_reason=reason,
        )

    # ------------------------------------------------------------------
    # PERSISTENCE
    # ------------------------------------------------------------------

    def finalize(self, scenario_id: str, outcome: ValidationOutcome) -> dict[str, Any]:
        """
        Persist the outcome and set the final scenario status atomically.

        ``validated`` only if the final iteration passed; otherwise
        ``rejected``. Validation history and correction history are stored
        through ``ScenarioRepository.finalize_validation``.
        """
        if self.scenario_repository is None:
            raise ValidationConfigurationError(
                "scenario_repository is required to persist validation results."
            )

        record = self.scenario_repository.finalize_validation(
            scenario_id=scenario_id,
            results=outcome.to_result_records(),
            status=outcome.status,
        )

        if record is None:
            raise ValueError(f"Scenario not found: {scenario_id}")

        summary = outcome.summary()
        self.logger_manager.log_validation(
            entity_id=scenario_id,
            validation_type="SCENARIO",
            status="PASSED" if outcome.passed else "REJECTED",
            details=(
                f"reason={summary['termination_reason']} "
                f"iterations={summary['iterations']} "
                f"llm_attempts={summary['llm_attempts']} "
                f"repairs={summary['repairs_applied']} "
                f"errors={summary['error_count']}"
            ),
        )

        return record
