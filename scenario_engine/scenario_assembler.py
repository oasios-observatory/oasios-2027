"""
OASIOS — Scenario Assembler
============================================================
Assembles raw LLM outputs, parameter specs, and provenance metadata
into complete, validated scenario dictionaries.
"""

from __future__ import annotations

from typing import Any, Optional


class ScenarioAssembler:
    """Assembles scenario records."""

    @staticmethod
    def assemble(
        raw_output: dict[str, Any],
        parameter_set_id: Optional[str] = None,
        generation_method: str = "speculative",
        random_seed: Optional[int] = None,
    ) -> dict[str, Any]:
        """Merge raw LLM output with structural metadata."""
        scenario = dict(raw_output)
        scenario["parameter_set_id"] = parameter_set_id
        scenario["generation_method"] = generation_method
        scenario["random_seed"] = random_seed
        return scenario
