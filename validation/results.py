"""
OASIOS — Validation Result Types
============================================================

Shared, dependency-free data structures used by every module in
``validation/``.

Conventions
-----------
* ``correction_iteration`` 0 is the scenario as generated. Iteration N
  is the scenario after its N-th correction step (deterministic repair
  or LLM correction).
* Only ``error`` issues make a validator fail. ``warning`` issues are
  recorded but never block a scenario and never trigger correction.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"

STAGE_STRUCTURAL = "structural"
STAGE_SEMANTIC = "semantic"
STAGE_CONSISTENCY = "consistency"
STAGE_FINAL = "final"

STATUS_VALIDATED = "validated"
STATUS_REJECTED = "rejected"


class ValidationConfigurationError(Exception):
    """Raised when the validation system itself is misconfigured."""


@dataclass(frozen=True)
class ValidationIssue:
    """A single validation finding."""

    code: str
    message: str
    path: str = "<root>"
    severity: str = SEVERITY_ERROR

    def __post_init__(self) -> None:
        if self.severity not in (SEVERITY_ERROR, SEVERITY_WARNING):
            raise ValueError(f"Invalid severity: {self.severity}")

    def to_dict(self) -> dict[str, str]:
        return {
            "code": self.code,
            "path": self.path,
            "message": self.message,
            "severity": self.severity,
        }

    def format(self) -> str:
        """Single-line text form, used as corrector feedback and in logs."""
        return f"[{self.code}] {self.path}: {self.message}"


@dataclass
class ValidatorResult:
    """Outcome of one validator run."""

    stage: str
    validator_name: str
    issues: list[ValidationIssue] = field(default_factory=list)
    duration_seconds: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def errors(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == SEVERITY_ERROR]

    @property
    def warnings(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == SEVERITY_WARNING]

    @property
    def passed(self) -> bool:
        return not self.errors


@dataclass
class ValidationReport:
    """All validator results for one correction iteration."""

    iteration: int
    results: list[ValidatorResult]
    correction: Optional[dict[str, Any]] = None

    @property
    def passed(self) -> bool:
        return all(r.passed for r in self.results)

    @property
    def errors(self) -> list[ValidationIssue]:
        return [i for r in self.results for i in r.errors]

    @property
    def warnings(self) -> list[ValidationIssue]:
        return [i for r in self.results for i in r.warnings]


@dataclass
class ValidationOutcome:
    """Result of a complete validate -> correct -> revalidate run."""

    payload: Any
    reports: list[ValidationReport]
    corrections: list[dict[str, Any]]
    llm_attempts: int
    max_correction_attempts: int
    termination_reason: str

    @property
    def final_report(self) -> ValidationReport:
        return self.reports[-1]

    @property
    def passed(self) -> bool:
        return self.final_report.passed

    @property
    def status(self) -> str:
        return STATUS_VALIDATED if self.passed else STATUS_REJECTED

    @property
    def repairs_applied(self) -> int:
        return sum(
            1 for c in self.corrections if c.get("type") == "deterministic_repair"
        )

    def format_errors(self) -> list[str]:
        """Final-iteration errors as plain strings."""
        return [issue.format() for issue in self.final_report.errors]

    def summary(self) -> dict[str, Any]:
        final = self.final_report
        return {
            "status": self.status,
            "termination_reason": self.termination_reason,
            "iterations": final.iteration,
            "llm_attempts": self.llm_attempts,
            "max_correction_attempts": self.max_correction_attempts,
            "repairs_applied": self.repairs_applied,
            "error_count": len(final.errors),
            "warning_count": len(final.warnings),
        }

    def to_result_records(self) -> list[dict[str, Any]]:
        """
        Flatten into ``ScenarioRepository.finalize_validation`` records.

        One record per validator per iteration (chronological), followed
        by a single ``final`` aggregate record that carries the complete
        correction history.
        """
        records: list[dict[str, Any]] = []

        for report in self.reports:
            for result in report.results:
                records.append(
                    {
                        "validation_stage": result.stage,
                        "validator_name": result.validator_name,
                        "passed": result.passed,
                        "errors": [i.to_dict() for i in result.errors],
                        "warnings": [i.to_dict() for i in result.warnings],
                        "correction_iteration": report.iteration,
                        "execution_metadata": {
                            "duration_seconds": round(result.duration_seconds, 6),
                            "correction_applied": report.correction,
                            **result.metadata,
                        },
                    }
                )

        final = self.final_report
        records.append(
            {
                "validation_stage": STAGE_FINAL,
                "validator_name": "ValidationManager",
                "passed": self.passed,
                "errors": [i.to_dict() for i in final.errors],
                "warnings": [i.to_dict() for i in final.warnings],
                "correction_iteration": final.iteration,
                "execution_metadata": {
                    **self.summary(),
                    "corrections": self.corrections,
                },
            }
        )

        return records
