"""
OASIOS — Consistency Validator
============================================================

Checks that a scenario is consistent with the parameter configuration it
was generated from, and internally consistent.

Hard errors (deterministic):
    * ``target_horizon_years``, ``emergence_profile`` and ``regime_tags``
      must match the values derived from the parameters by
      ``ParameterMapper``.
    * Mutually exclusive regime tags must not appear together.

Warnings only (keyword heuristics, never block a scenario):
    * Alignment and geopolitical wording that conflicts with parameters.
    * Regime tags beyond the derived set.

Fields absent from the payload are skipped; reporting them is the
structural validator's responsibility.
"""

from __future__ import annotations

import re
from typing import Any, Optional

from parameter_engine.parameter_mapper import ParameterMapper
from validation.results import (
    SEVERITY_WARNING,
    STAGE_CONSISTENCY,
    ValidationIssue,
    ValidatorResult,
)

EXCLUSIVE_TAG_PAIRS = (
    ("fast_takeoff_regime", "gradual_transition_regime"),
    ("high_alignment_assurance", "acute_alignment_vulnerability"),
    ("strong_global_governance", "uncoordinated_regulatory_landscape"),
    ("concentrated_compute_power", "diffused_capability_ecosystem"),
)

_ALIGNMENT_OPTIMISTIC = re.compile(
    r"\b(provabl[ey]|fully aligned|alignment (was|is|has been) solved|"
    r"verified safe|formally verified|guaranteed safe)\b",
    re.IGNORECASE,
)
_ALIGNMENT_PESSIMISTIC = re.compile(
    r"\b(catastroph\w*|deceptive|misaligned|loss of control)\b",
    re.IGNORECASE,
)
_UNIPOLAR = re.compile(r"\bunipolar\b", re.IGNORECASE)
_MULTIPOLAR = re.compile(r"\b(multi|bi)polar\b", re.IGNORECASE)
_ARRIVAL_YEARS_RE = re.compile(
    r"\b(?:arrived?|emerged?|achieved?|reached?|within|in)\s+(?:within\s+)?(\d{1,2})\s+years?\b",
    re.IGNORECASE,
)
_DECENTRALIZED_PHRASES_RE = re.compile(
    r"\b(decentralized mesh|many competing|dozens of competing|\d{2,}\s+competing)\b",
    re.IGNORECASE,
)
_MONOPOLY_PHRASES_RE = re.compile(
    r"\b(single monopoly|sole monopolist|monopolistic control by one)\b",
    re.IGNORECASE,
)


def find_tag_contradictions(tags: Any) -> list[tuple[str, str]]:
    """Return mutually exclusive tag pairs that are both present."""
    if not isinstance(tags, list):
        return []
    present = {t for t in tags if isinstance(t, str)}
    return [(a, b) for a, b in EXCLUSIVE_TAG_PAIRS if a in present and b in present]


class ConsistencyValidator:
    """Parameter-contract and internal consistency validation."""

    STAGE = STAGE_CONSISTENCY

    def __init__(
        self,
        mapper: Optional[ParameterMapper] = None,
        decisiveness_tolerance: float = 0.05,
    ) -> None:
        if decisiveness_tolerance < 0:
            raise ValueError("decisiveness_tolerance cannot be negative.")

        self.mapper = mapper if mapper is not None else ParameterMapper()
        self.decisiveness_tolerance = decisiveness_tolerance

    # ------------------------------------------------------------------

    def expected_fields(self, parameters: dict[str, Any]) -> dict[str, Any]:
        """
        Scenario fields that are fully determined by the parameters.

        Raises ValueError if the parameters cannot be mapped.
        """
        try:
            spec = self.mapper.map_to_scenario_specification(parameters=parameters)
        except Exception as exc:
            raise ValueError(f"Parameters could not be mapped: {exc}") from exc

        return {
            "target_horizon_years": spec["target_horizon_years"],
            "emergence_profile": dict(spec["emergence_profile"]),
            "regime_tags": list(spec["regime_tags"]),
        }

    def decisiveness_matches(self, actual: Any, expected: float) -> bool:
        return (
            isinstance(actual, (int, float))
            and not isinstance(actual, bool)
            and abs(actual - expected) <= self.decisiveness_tolerance
        )

    # ------------------------------------------------------------------

    def validate(
        self,
        scenario: Any,
        *,
        parameters: Optional[dict[str, Any]] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> ValidatorResult:
        issues: list[ValidationIssue] = []

        if isinstance(scenario, dict):
            for a, b in find_tag_contradictions(scenario.get("regime_tags")):
                issues.append(
                    ValidationIssue(
                        "TAG_CONTRADICTION",
                        f"Mutually exclusive tags {a!r} and {b!r} both present.",
                        "regime_tags",
                    )
                )

            if parameters is None:
                issues.append(
                    ValidationIssue(
                        "PARAMETERS_UNAVAILABLE",
                        "Parameters are required to check consistency.",
                    )
                )
            else:
                try:
                    expected = self.expected_fields(parameters)
                except ValueError as exc:
                    issues.append(ValidationIssue("PARAMETERS_INVALID", str(exc)))
                else:
                    issues.extend(self._compare(scenario, expected))
                    issues.extend(self._narrative_contradictions(scenario, parameters))
                    issues.extend(self._text_warnings(scenario, parameters))

        return ValidatorResult(
            stage=self.STAGE,
            validator_name=type(self).__name__,
            issues=issues,
            metadata={"decisiveness_tolerance": self.decisiveness_tolerance},
        )

    # ------------------------------------------------------------------

    def _compare(
        self, scenario: dict[str, Any], expected: dict[str, Any]
    ) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []

        def mismatch(path: str, want: Any, got: Any) -> None:
            issues.append(
                ValidationIssue(
                    "PARAMETER_MISMATCH",
                    f"Expected {want!r} (from parameters), found {got!r}.",
                    path,
                )
            )

        if "target_horizon_years" in scenario:
            got = scenario["target_horizon_years"]
            want = expected["target_horizon_years"]
            if isinstance(got, bool) or got != want:
                mismatch("target_horizon_years", want, got)

        profile = scenario.get("emergence_profile")
        if isinstance(profile, dict):
            want_profile = expected["emergence_profile"]

            for key in ("mode", "takeoff_speed", "capability_pace"):
                if key in profile and profile[key] != want_profile[key]:
                    mismatch(
                        f"emergence_profile.{key}", want_profile[key], profile[key]
                    )

            if "strategic_decisiveness" in profile and not self.decisiveness_matches(
                profile["strategic_decisiveness"],
                want_profile["strategic_decisiveness"],
            ):
                mismatch(
                    "emergence_profile.strategic_decisiveness",
                    want_profile["strategic_decisiveness"],
                    profile["strategic_decisiveness"],
                )

        tags = scenario.get("regime_tags")
        if isinstance(tags, list):
            present = {t for t in tags if isinstance(t, str)}
            for tag in expected["regime_tags"]:
                if tag not in present:
                    issues.append(
                        ValidationIssue(
                            "TAG_MISSING",
                            f"Required regime tag {tag!r} is missing.",
                            "regime_tags",
                        )
                    )
            for tag in sorted(present - set(expected["regime_tags"])):
                issues.append(
                    ValidationIssue(
                        "TAG_EXTRA",
                        f"Regime tag {tag!r} is not derived from the parameters.",
                        "regime_tags",
                        severity=SEVERITY_WARNING,
                    )
                )

        return issues

    @staticmethod
    def _narrative_contradictions(
        scenario: dict[str, Any], parameters: dict[str, Any]
    ) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []
        narrative = str(scenario.get("narrative") or "")
        if not narrative.strip():
            return issues

        cap = parameters.get("ai_capability_progression") or {}
        horizon = cap.get("horizon_years")
        if isinstance(horizon, (int, float)) and not isinstance(horizon, bool):
            for m in _ARRIVAL_YEARS_RE.finditer(narrative):
                mentioned = int(m.group(1))
                if horizon >= 30 and mentioned <= 5:
                    issues.append(
                        ValidationIssue(
                            "NARRATIVE_PARAMETER_CONTRADICTION",
                            f"Narrative claims arrival in {mentioned} year(s) but horizon_years={horizon}.",
                            "narrative",
                        )
                    )
                    break
                if horizon <= 5 and mentioned >= 25:
                    issues.append(
                        ValidationIssue(
                            "NARRATIVE_PARAMETER_CONTRADICTION",
                            f"Narrative claims arrival in {mentioned} year(s) but horizon_years={horizon}.",
                            "narrative",
                        )
                    )
                    break

        conc = parameters.get("technological_concentration") or {}
        market = conc.get("market_structure")
        if market == "monopoly" and _DECENTRALIZED_PHRASES_RE.search(narrative):
            issues.append(
                ValidationIssue(
                    "NARRATIVE_PARAMETER_CONTRADICTION",
                    "Narrative describes a decentralized/many-competitor ecosystem but market_structure='monopoly'.",
                    "narrative",
                )
            )
        elif market == "decentralized_mesh" and _MONOPOLY_PHRASES_RE.search(narrative):
            issues.append(
                ValidationIssue(
                    "NARRATIVE_PARAMETER_CONTRADICTION",
                    "Narrative describes a single monopoly but market_structure='decentralized_mesh'.",
                    "narrative",
                )
            )

        multi_asi = parameters.get("multi_asi")
        if isinstance(multi_asi, dict):
            num_asi = multi_asi.get("number_of_asis")
            if num_asi and num_asi != "not_specified":
                from tools.audit_multi_asi import classify_narrative_multi_asi

                full_text = " ".join(
                    part
                    for part in [
                        str(scenario.get("title") or ""),
                        str(scenario.get("summary") or ""),
                        narrative,
                    ]
                    if part
                )
                cls_res = classify_narrative_multi_asi(full_text)
                lbl = cls_res["label"]
                if lbl == "contradictory":
                    issues.append(
                        ValidationIssue(
                            "MULTI_ASI_CONTRADICTION",
                            f"Contradictory polarity/cardinality terms in narrative ({cls_res['all_rules']}).",
                            "narrative",
                        )
                    )
                elif num_asi == "one" and lbl == "multiple":
                    issues.append(
                        ValidationIssue(
                            "MULTI_ASI_CARDINALITY_MISMATCH",
                            "multi_asi.number_of_asis='one' but narrative describes multiple independent systems.",
                            "narrative",
                        )
                    )
                elif num_asi in ("two_to_three", "many") and lbl in (
                    "single",
                    "unclear",
                ):
                    issues.append(
                        ValidationIssue(
                            "MULTI_ASI_CARDINALITY_MISMATCH",
                            f"multi_asi.number_of_asis={num_asi!r} requires at least two independent systems in narrative (got {lbl!r}).",
                            "narrative",
                        )
                    )

        return issues

    @staticmethod
    def _text_warnings(
        scenario: dict[str, Any], parameters: dict[str, Any]
    ) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []
        implications = scenario.get("implications")
        if not isinstance(implications, dict):
            return issues

        def warn(path: str, message: str) -> None:
            issues.append(
                ValidationIssue(
                    "TEXT_PARAMETER_CONFLICT",
                    message,
                    path,
                    severity=SEVERITY_WARNING,
                )
            )

        alignment_text = implications.get("alignment")
        alignment = parameters.get("alignment_and_control")
        if isinstance(alignment_text, str) and isinstance(alignment, dict):
            maturity = alignment.get("alignment_maturity")
            deception = alignment.get("deception_risk")
            if (
                isinstance(maturity, (int, float))
                and maturity < 0.35
                and _ALIGNMENT_OPTIMISTIC.search(alignment_text)
            ):
                warn(
                    "implications.alignment",
                    f"Text implies solved alignment but alignment_maturity is {maturity}.",
                )
            if (
                isinstance(maturity, (int, float))
                and isinstance(deception, (int, float))
                and maturity >= 0.7
                and deception <= 0.35
                and _ALIGNMENT_PESSIMISTIC.search(alignment_text)
            ):
                warn(
                    "implications.alignment",
                    "Text implies alignment failure but parameters indicate high assurance.",
                )

        geo_text = implications.get("geopolitical")
        geo = parameters.get("geopolitical_competition")
        if isinstance(geo_text, str) and isinstance(geo, dict):
            polarity = geo.get("polarity")
            if polarity == "unipolar" and _MULTIPOLAR.search(geo_text):
                warn(
                    "implications.geopolitical",
                    "Text describes a multipolar/bipolar order but polarity is unipolar.",
                )
            elif polarity in {"bipolar", "multipolar", "non_state_dominated"} and (
                _UNIPOLAR.search(geo_text)
            ):
                warn(
                    "implications.geopolitical",
                    f"Text describes a unipolar order but polarity is {polarity}.",
                )

        return issues
