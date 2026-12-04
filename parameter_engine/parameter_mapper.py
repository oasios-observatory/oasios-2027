"""
OASIOS — Parameter Mapper
============================================================

Translates validated parameter configurations into structured
scenario specifications, analytical regime tags, and formatted
prompt context blocks for downstream Scenario Engine modules.
"""

from __future__ import annotations

from typing import Any, Optional

from parameter_engine.parameter_validator import ParameterValidator


class ParameterMapper:
    """
    Maps structured ASI trajectory parameters into scenario specifications
    and LLM prompt representations.
    """

    def __init__(
        self,
        validator: Optional[ParameterValidator] = None,
    ) -> None:
        self.validator = (
            validator if validator is not None else ParameterValidator()
        )

    @staticmethod
    def _derive_regime_tags(parameters: dict[str, Any]) -> list[str]:
        """Derive high-level analytical tags characterizing the parameter regime."""
        tags: list[str] = []

        cap = parameters["ai_capability_progression"]
        align = parameters["alignment_and_control"]
        gov = parameters["governance_regime"]
        geo = parameters["geopolitical_competition"]
        conc = parameters["technological_concentration"]
        emg = parameters["asi_emergence"]

        if cap["pace"] in {"rapid", "discontinuous"} or emg["takeoff_speed"] in {
            "hard_months",
            "acute_days",
        }:
            tags.append("fast_takeoff_regime")
        else:
            tags.append("gradual_transition_regime")

        if align["alignment_maturity"] >= 0.7 and align["deception_risk"] <= 0.35:
            tags.append("high_alignment_assurance")
        elif align["alignment_maturity"] < 0.35 or align["deception_risk"] >= 0.65:
            tags.append("acute_alignment_vulnerability")

        if gov["enforcement_capacity"] >= 0.65 and gov[
            "international_coordination"
        ] in {"multilateral_partial", "global_consensus"}:
            tags.append("strong_global_governance")
        elif gov["regulatory_model"] == "laissez_faire" or gov[
            "international_coordination"
        ] == "fragmented":
            tags.append("uncoordinated_regulatory_landscape")

        if geo["race_intensity"] >= 0.7:
            tags.append("intense_geopolitical_race")

        if conc["market_structure"] in {"monopoly", "oligopoly"}:
            tags.append("concentrated_compute_power")
        else:
            tags.append("diffused_capability_ecosystem")

        return tags

    def map_to_scenario_specification(
        self,
        parameters: dict[str, Any],
        parameter_set_id: Optional[str] = None,
        generation_method: str = "speculative",
        random_seed: Optional[int] = None,
    ) -> dict[str, Any]:
        """
        Convert a validated parameter configuration into a structured
        scenario specification ready for Scenario Engine consumption.
        """
        self.validator.validate_or_raise(parameters)

        cap = parameters["ai_capability_progression"]
        emg = parameters["asi_emergence"]
        regime_tags = self._derive_regime_tags(parameters)

        return {
            "parameter_set_id": parameter_set_id,
            "generation_method": generation_method,
            "random_seed": random_seed,
            "target_horizon_years": cap["horizon_years"],
            "emergence_profile": {
                "mode": emg["emergence_mode"],
                "takeoff_speed": emg["takeoff_speed"],
                "capability_pace": cap["pace"],
                "strategic_decisiveness": emg["strategic_decisiveness"],
            },
            "regime_tags": regime_tags,
            "dimensions": parameters,
            "prompt_context": self.format_prompt_context(
                parameters,
                regime_tags=regime_tags,
            ),
        }

    def format_prompt_context(
        self,
        parameters: dict[str, Any],
        regime_tags: Optional[list[str]] = None,
    ) -> str:
        """
        Render parameters into a compact, deterministic text block suitable
        for local Ollama context windows.
        """
        self.validator.validate_or_raise(parameters)
        tags = (
            regime_tags
            if regime_tags is not None
            else self._derive_regime_tags(parameters)
        )

        lines = [
            f"ANALYTICAL REGIME TAGS: {', '.join(tags)}",
            "",
            "TRAJECTORY PARAMETERS:",
        ]

        for section_name, section_values in parameters.items():
            formatted_fields = ", ".join(
                f"{k}={v}" for k, v in section_values.items()
            )
            lines.append(f"- {section_name}: {formatted_fields}")

        return "\n".join(lines)
