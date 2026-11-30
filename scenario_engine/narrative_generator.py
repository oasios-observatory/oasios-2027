"""
OASIOS — Narrative Generator
============================================================
Communicates with local Ollama via OllamaClient to generate structured
speculative scenario narratives from parameter specifications.
"""

from __future__ import annotations

from typing import Any, Optional

from core.ollama_client import OllamaClient, OllamaClientError
from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager, logging_manager


class NarrativeGenerationError(Exception):
    """Raised when narrative generation fails."""


class NarrativeGenerator:
    """
    Generates structured JSON scenario narratives using Ollama.

    The user prompt is loaded from ``prompts/speculative_narrative.txt``.
    Its ``{prompt_context}`` placeholder is replaced with the parameter
    specification. ``PROMPT_VERSION`` identifies the template revision and
    is recorded in scenario provenance; change it whenever the template's
    wording changes.
    """

    PROMPT_VERSION = "v1.1"
    PROMPT_TEMPLATE_NAME = "speculative_narrative.txt"
    PROMPT_PLACEHOLDER = "{prompt_context}"

    def __init__(
        self,
        ollama_client: Optional[OllamaClient] = None,
        config: Optional[ConfigManager] = None,
        logger_manager: Optional[LoggingManager] = None,
    ) -> None:
        self.ollama_client = ollama_client if ollama_client is not None else OllamaClient()
        self.config = config if config is not None else ConfigManager()
        self.logger_manager = logger_manager if logger_manager is not None else logging_manager
        self.logger = self.logger_manager.get_logger("application")
        self._prompt_template: Optional[str] = None

    def _load_prompt_template(self) -> str:
        """Load (and cache) the narrative prompt template. Fails closed."""
        if self._prompt_template is not None:
            return self._prompt_template

        path = self.config.root_dir / "prompts" / self.PROMPT_TEMPLATE_NAME

        try:
            template = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise NarrativeGenerationError(
                f"Narrative prompt template could not be read: {path} ({exc})"
            ) from exc

        if template.count(self.PROMPT_PLACEHOLDER) != 1:
            raise NarrativeGenerationError(
                f"Narrative prompt template must contain "
                f"{self.PROMPT_PLACEHOLDER} exactly once: {path}"
            )

        self._prompt_template = template
        return template

    def _build_prompt(self, prompt_context: str) -> str:
        # str.replace rather than str.format: the specification may contain braces.
        return self._load_prompt_template().replace(
            self.PROMPT_PLACEHOLDER, prompt_context.strip()
        )

    def generate_narrative(
        self,
        prompt_context: str,
        schema: Optional[dict[str, Any]] = None,
        experiment_id: Optional[str] = None,
        temperature: Optional[float] = None,
        seed: Optional[int] = None,
    ) -> dict[str, Any]:
        """
        Generate structured narrative JSON from parameter context.

        ``seed`` is forwarded to Ollama so the same seed, model, prompt
        version and temperature reproduce the same narrative.
        """
        if not isinstance(prompt_context, str) or not prompt_context.strip():
            raise ValueError("prompt_context must be a non-empty string.")

        system_prompt = (
            "You are a rigorous Artificial Superintelligence foresight analyst. "
            "Generate a speculative future scenario exploring an ASI trajectory. "
            "Return valid JSON only."
        )

        prompt = self._build_prompt(prompt_context)

        request: dict[str, Any] = {
            "prompt": prompt,
            "system_prompt": system_prompt,
            "schema": schema,
            "experiment_id": experiment_id,
            "temperature": temperature,
        }
        if seed is not None:
            request["seed"] = seed

        try:
            with self.logger_manager.track_inference(
                model=self.ollama_client.model,
                experiment_id=experiment_id,
            ):
                result = self.ollama_client.generate_json(**request)
            return result
        except OllamaClientError as exc:
            raise NarrativeGenerationError(
                f"Ollama narrative generation failed: {exc}"
            ) from exc