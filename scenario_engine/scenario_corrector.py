"""
OASIOS — Scenario Corrector
============================================================
Attempts automated self-correction of invalid scenario outputs via Ollama.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from core.ollama_client import OllamaClient, OllamaClientError


class ScenarioCorrectionError(Exception):
    """Raised when automated scenario correction fails."""


class ScenarioCorrector:
    """Handles automated schema correction loops for invalid scenarios."""

    DEFAULT_PROMPT_PATH = (
        Path(__file__).resolve().parent.parent / "prompts" / "scenario_correction.txt"
    )

    def __init__(
        self,
        ollama_client: Optional[OllamaClient] = None,
        prompt_path: Optional[Path] = None,
    ) -> None:
        self.ollama_client = (
            ollama_client if ollama_client is not None else OllamaClient()
        )
        self.prompt_path = prompt_path or self.DEFAULT_PROMPT_PATH

    def _load_template(self) -> str:
        if self.prompt_path.exists():
            try:
                text = self.prompt_path.read_text(encoding="utf-8").strip()
                if text:
                    return text
            except OSError:
                pass
        return (
            "Validation Errors:\n{validation_errors}\n\n"
            "Invalid Output:\n{invalid_output}\n\n"
            "Return the corrected JSON object."
        )

    def correct_scenario(
        self,
        invalid_output: dict[str, Any] | str,
        validation_errors: list[str],
        schema: Optional[dict[str, Any]] = None,
        experiment_id: Optional[str] = None,
        seed: Optional[int] = None,
        context_hint: Optional[str] = None,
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

        template = self._load_template()
        prompt = template.format(
            validation_errors=error_text,
            invalid_output=output_str,
        )
        if context_hint:
            prompt = f"{prompt}\n\nScenario Context:\n{context_hint}"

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
