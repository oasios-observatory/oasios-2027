"""
OASIOS — Scenario Corrector
============================================================
Attempts automated self-correction of invalid scenario outputs via Ollama.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from core.ollama_client import OllamaClient, OllamaClientError


class ScenarioCorrectionError(Exception):
    """Raised when automated scenario correction fails."""


class ScenarioCorrector:
    """Handles automated schema correction loops for invalid scenarios."""

    def __init__(
        self,
        ollama_client: Optional[OllamaClient] = None,
    ) -> None:
        self.ollama_client = (
            ollama_client if ollama_client is not None else OllamaClient()
        )

    def correct_scenario(
        self,
        invalid_output: dict[str, Any] | str,
        validation_errors: list[str],
        schema: Optional[dict[str, Any]] = None,
        experiment_id: Optional[str] = None,
        seed: Optional[int] = None,
    ) -> dict[str, Any]:
        """Instruct Ollama to correct validation errors in a malformed scenario."""
        error_text = "\n".join(f"- {err}" for err in validation_errors)
        output_str = (
            json.dumps(invalid_output, ensure_ascii=False)
            if isinstance(invalid_output, dict)
            else str(invalid_output)
        )

        system_prompt = (
            "You are an expert AI schema validation debugger. "
            "Fix the reported validation errors in the provided JSON object. "
            "Return valid JSON only."
        )

        prompt = (
            f"Validation Errors:\n{error_text}\n\n"
            f"Invalid Output:\n{output_str}\n\n"
            "Return the corrected JSON object."
        )

        request: dict[str, Any] = {
            "prompt": prompt,
            "system_prompt": system_prompt,
            "schema": schema,
            "experiment_id": experiment_id,
        }
        if seed is not None:
            request["seed"] = seed

        try:
            return self.ollama_client.generate_json(**request)
        except OllamaClientError as exc:
            raise ScenarioCorrectionError(
                f"Automated scenario correction failed: {exc}"
            ) from exc