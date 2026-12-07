"""
OASIOS — Parameter Validator
============================================================

Validates structured ASI trajectory parameter configurations using:
    1. JSON Schema (config/schemas/parameter_schema.json)
    2. Pydantic structural & type models
    3. Cross-parameter domain consistency rules
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Optional

from jsonschema import Draft7Validator
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from core.config_manager import ConfigManager

# ============================================================
# EXCEPTIONS & RESULT STRUCTURES
# ============================================================


class ParameterValidationError(Exception):
    """Raised when a parameter configuration fails validation."""

    def __init__(self, message: str, errors: Optional[list[str]] = None) -> None:
        super().__init__(message)
        self.errors = errors or [message]


@dataclass
class ParameterValidationResult:
    """Structured outcome of parameter validation."""

    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# ============================================================
# PYDANTIC PARAMETER MODELS
# ============================================================


class StrictModel(BaseModel):
    """Base Pydantic model forbidding unknown fields."""

    if hasattr(BaseModel, "model_validate"):
        model_config = ConfigDict(extra="forbid", strict=False)
    else:

        class Config:
            extra = "forbid"


class AICapabilityProgression(StrictModel):
    pace: Literal["gradual", "steady", "rapid", "discontinuous"]
    recursive_self_improvement_rate: float = Field(ge=0.0, le=1.0)
    horizon_years: int = Field(ge=1, le=50)


class TechnologicalDevelopment(StrictModel):
    compute_scaling: Literal["plateauing", "linear", "exponential", "paradigm_shift"]
    algorithmic_efficiency_gain: float = Field(ge=0.0, le=1.0)
    hardware_bottleneck: Literal[
        "none", "energy", "semiconductor_supply", "memory_bandwidth"
    ]


class AIArchitecture(StrictModel):
    paradigm: Literal[
        "scaled_transformers",
        "neuro_symbolic",
        "world_model_agents",
        "hybrid_collective",
        "novel_non_transformer",
    ]
    agentic_autonomy: float = Field(ge=0.0, le=1.0)
    interpretability_level: float = Field(ge=0.0, le=1.0)


class EconomicTransformation(StrictModel):
    automation_displacement: float = Field(ge=0.0, le=1.0)
    productivity_multiplier: float = Field(ge=1.0, le=20.0)
    distribution_model: Literal[
        "market_concentrated",
        "universal_basic_income",
        "public_compute_dividends",
        "post_scarcity_commons",
    ]


class GovernanceRegime(StrictModel):
    regulatory_model: Literal[
        "laissez_faire",
        "industry_self_regulation",
        "national_licensing",
        "international_treaty",
        "compute_cap_regime",
    ]
    enforcement_capacity: float = Field(ge=0.0, le=1.0)
    international_coordination: Literal[
        "fragmented", "bilateral", "multilateral_partial", "global_consensus"
    ]


class AlignmentAndControl(StrictModel):
    alignment_maturity: float = Field(ge=0.0, le=1.0)
    corrigibility: Literal[
        "verified_corrigible", "conditionally_stable", "fragile", "unaligned"
    ]
    deception_risk: float = Field(ge=0.0, le=1.0)


class GeopoliticalCompetition(StrictModel):
    race_intensity: float = Field(ge=0.0, le=1.0)
    polarity: Literal["unipolar", "bipolar", "multipolar", "non_state_dominated"]
    espionage_and_proliferation: Literal[
        "contained", "moderate_leakage", "open_weights_diffusion", "uncontrolled"
    ]


class HumanAIRelationship(StrictModel):
    integration_mode: Literal[
        "tool_assistance",
        "cognitive_augmentation",
        "delegated_governance",
        "marginalization",
        "symbiotic_coevolution",
    ]
    human_agency_preservation: float = Field(ge=0.0, le=1.0)
    societal_trust: float = Field(ge=0.0, le=1.0)


class TechnologicalConcentration(StrictModel):
    market_structure: Literal[
        "monopoly", "oligopoly", "competitive_ecosystem", "decentralized_mesh"
    ]
    open_source_viability: float = Field(ge=0.0, le=1.0)
    frontier_actor_count: int = Field(ge=1, le=100)


class ASIEmergence(StrictModel):
    emergence_mode: Literal[
        "single_system_breakout",
        "distributed_collective_intelligence",
        "institutional_cyborg_network",
        "constrained_oracle_architecture",
    ]
    takeoff_speed: Literal[
        "soft_multi_decade", "moderate_years", "hard_months", "acute_days"
    ]
    strategic_decisiveness: float = Field(ge=0.0, le=1.0)


class ASIParameterConfiguration(StrictModel):
    """Complete validated OASIOS parameter configuration."""

    ai_capability_progression: AICapabilityProgression
    technological_development: TechnologicalDevelopment
    ai_architecture: AIArchitecture
    economic_transformation: EconomicTransformation
    governance_regime: GovernanceRegime
    alignment_and_control: AlignmentAndControl
    geopolitical_competition: GeopoliticalCompetition
    human_ai_relationship: HumanAIRelationship
    technological_concentration: TechnologicalConcentration
    asi_emergence: ASIEmergence


# ============================================================
# PARAMETER VALIDATOR
# ============================================================


class ParameterValidator:
    """
    Validates OASIOS parameter sets against JSON Schema, Pydantic models,
    and domain consistency constraints.
    """

    def __init__(
        self,
        config: Optional[ConfigManager] = None,
        schema_path: Optional[str | Path] = None,
    ) -> None:
        self.config = config if config is not None else ConfigManager()
        self.schema_path = (
            Path(schema_path).resolve()
            if schema_path is not None
            else (self.config.config_dir / "schemas" / "parameter_schema.json")
        )
        self.schema = self._load_schema()
        self._json_validator = (
            Draft7Validator(self.schema) if self.schema is not None else None
        )

    def _load_schema(self) -> Optional[dict[str, Any]]:
        """Load parameter JSON schema if present on disk."""
        if not self.schema_path.exists():
            return None

        text = self.schema_path.read_text(encoding="utf-8").strip()
        if not text:
            return None

        return json.loads(text)

    def validate(
        self,
        parameters: dict[str, Any],
    ) -> ParameterValidationResult:
        """
        Validate a parameter dictionary.

        Returns:
            ParameterValidationResult containing validity flag, errors, and warnings.
        """
        errors: list[str] = []
        warnings: list[str] = []

        if not isinstance(parameters, dict):
            return ParameterValidationResult(
                valid=False,
                errors=["Parameters must be a dictionary."],
            )

        base_params = parameters
        if "multi_asi" in parameters:
            from parameter_engine.multi_asi import validate_multi_asi_block

            errors.extend(validate_multi_asi_block(parameters["multi_asi"]))
            base_params = {k: v for k, v in parameters.items() if k != "multi_asi"}

        # 1. JSON Schema validation (when schema file is populated)
        if self._json_validator is not None:
            for err in sorted(
                self._json_validator.iter_errors(base_params),
                key=lambda e: list(e.path),
            ):
                location = ".".join(str(p) for p in err.path) if err.path else "<root>"
                errors.append(f"Schema error at {location}: {err.message}")

        # 2. Pydantic structural validation
        model_instance: Optional[ASIParameterConfiguration] = None
        try:
            if hasattr(ASIParameterConfiguration, "model_validate"):
                model_instance = ASIParameterConfiguration.model_validate(base_params)
            else:
                model_instance = ASIParameterConfiguration.parse_obj(base_params)
        except ValidationError as exc:
            for item in exc.errors():
                loc = ".".join(str(part) for part in item["loc"])
                errors.append(f"Validation error at {loc}: {item['msg']}")

        # 3. Cross-parameter domain consistency checks
        if model_instance is not None:
            self._check_domain_consistency(model_instance, errors, warnings)

        return ParameterValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )

    @staticmethod
    def _check_domain_consistency(
        cfg: ASIParameterConfiguration,
        errors: list[str],
        warnings: list[str],
    ) -> None:
        """Check logical relationships across parameter subsystems."""
        # Monopoly cannot logically declare 10+ frontier actors
        if (
            cfg.technological_concentration.market_structure == "monopoly"
            and cfg.technological_concentration.frontier_actor_count > 2
        ):
            errors.append(
                "Inconsistent market_structure='monopoly' with "
                f"frontier_actor_count={cfg.technological_concentration.frontier_actor_count}."
            )

        # Decentralized mesh cannot have a single frontier actor
        if (
            cfg.technological_concentration.market_structure == "decentralized_mesh"
            and cfg.technological_concentration.frontier_actor_count < 3
        ):
            errors.append(
                "Inconsistent market_structure='decentralized_mesh' with "
                f"frontier_actor_count={cfg.technological_concentration.frontier_actor_count}."
            )

        # Verified corrigibility contradicts maximal deception risk
        if (
            cfg.alignment_and_control.corrigibility == "verified_corrigible"
            and cfg.alignment_and_control.deception_risk > 0.5
        ):
            errors.append(
                "Inconsistent alignment_and_control: 'verified_corrigible' "
                "cannot coexist with deception_risk > 0.5."
            )

        # Soft multi-decade takeoff conflicts with acute 1-2 year horizon
        if (
            cfg.asi_emergence.takeoff_speed == "soft_multi_decade"
            and cfg.ai_capability_progression.horizon_years < 10
        ):
            warnings.append(
                "Short horizon_years (<10) paired with 'soft_multi_decade' takeoff_speed."
            )

    def validate_or_raise(
        self,
        parameters: dict[str, Any],
    ) -> dict[str, Any]:
        """Validate parameters and raise ParameterValidationError on failure."""
        result = self.validate(parameters)
        if not result.valid:
            raise ParameterValidationError(
                message="; ".join(result.errors),
                errors=result.errors,
            )
        return parameters
