"""OASIOS — Unified LLM Provider Abstraction (Ollama, vLLM, OpenAI-compatible APIs)."""

from __future__ import annotations

import json
import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional

import requests

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager, logging_manager
from core.ollama_client import OllamaClient


class LLMProviderError(Exception):
    """Raised when an LLM provider call fails or exceeds budget."""


@dataclass(frozen=True)
class LLMResponse:
    """Normalized response payload with latency and token telemetry."""

    text: str
    model: str
    provider: str
    model_digest: Optional[str] = None
    latency_seconds: float = 0.0
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    raw: dict[str, Any] = field(default_factory=dict)


class LLMProvider(ABC):
    """Abstract interface over local Ollama, vLLM, and API-hosted LLMs."""

    provider_name: str
    model: str

    @abstractmethod
    def check_connection(self) -> bool:
        """Return True if the provider endpoint is reachable."""

    @abstractmethod
    def get_model_digest(self, model: Optional[str] = None) -> Optional[str]:
        """Return pinned model digest/identifier when supported."""

    @abstractmethod
    def generate(
        self,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        seed: Optional[int] = None,
        timeout: Optional[float] = None,
    ) -> LLMResponse:
        """Generate a text completion."""

    @abstractmethod
    def generate_json(
        self,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        schema: Optional[dict[str, Any]] = None,
        temperature: Optional[float] = None,
        seed: Optional[int] = None,
        timeout: Optional[float] = None,
        experiment_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Generate a parsed JSON object."""

    def close(self) -> None:
        """Release any underlying HTTP sessions."""


class OllamaProvider(LLMProvider):
    """Provider adapter wrapping OASIOS OllamaClient."""

    def __init__(
        self,
        client: Optional[OllamaClient] = None,
        config: Optional[ConfigManager] = None,
        logger_manager: Optional[LoggingManager] = None,
    ) -> None:
        self.config = config if config is not None else ConfigManager()
        self.logger_manager = (
            logger_manager if logger_manager is not None else logging_manager
        )
        self.client = (
            client
            if client is not None
            else OllamaClient(config=self.config, logger_manager=self.logger_manager)
        )
        self.provider_name = "ollama"
        self.model = self.client.model

    def check_connection(self) -> bool:
        return self.client.check_connection()

    def get_model_digest(self, model: Optional[str] = None) -> Optional[str]:
        return self.client.get_model_digest(model=model)

    def generate(
        self,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        seed: Optional[int] = None,
        timeout: Optional[float] = None,
    ) -> LLMResponse:
        started = time.monotonic()
        res = self.client.generate(
            prompt=prompt,
            system_prompt=system_prompt,
            temperature=temperature,
            seed=seed,
        )
        return LLMResponse(
            text=res.response,
            model=res.model,
            provider=self.provider_name,
            model_digest=self.get_model_digest(),
            latency_seconds=round(time.monotonic() - started, 4),
            prompt_tokens=res.prompt_eval_count,
            completion_tokens=res.eval_count,
            total_tokens=(
                (res.prompt_eval_count or 0) + (res.eval_count or 0)
                if res.prompt_eval_count is not None or res.eval_count is not None
                else None
            ),
        )

    def generate_json(
        self,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        schema: Optional[dict[str, Any]] = None,
        temperature: Optional[float] = None,
        seed: Optional[int] = None,
        timeout: Optional[float] = None,
        experiment_id: Optional[str] = None,
    ) -> dict[str, Any]:
        return self.client.generate_json(
            prompt=prompt,
            system_prompt=system_prompt,
            schema=schema,
            temperature=temperature,
            seed=seed,
            experiment_id=experiment_id,
        )

    def close(self) -> None:
        self.client.close()


class OpenAICompatibleProvider(LLMProvider):
    """Provider for vLLM and OpenAI-compatible HTTP chat/completions endpoints."""

    def __init__(
        self,
        *,
        provider_name: str = "vllm",
        base_url: str = "http://localhost:8000/v1",
        model: str = "Gemma3:4b",
        api_key: Optional[str] = None,
        timeout: float = 120.0,
        max_tokens_budget: int = 0,
        logger_manager: Optional[LoggingManager] = None,
    ) -> None:
        self.provider_name = provider_name
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = float(timeout)
        self.max_tokens_budget = int(max_tokens_budget)
        self._tokens_used = 0
        self.logger_manager = (
            logger_manager if logger_manager is not None else logging_manager
        )
        self.logger = self.logger_manager.get_logger("application")
        self._session = requests.Session()

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def check_connection(self) -> bool:
        try:
            resp = self._session.get(
                f"{self.base_url}/models",
                headers=self._headers(),
                timeout=min(5.0, self.timeout),
            )
            return resp.status_code == 200
        except Exception:
            return False

    def get_model_digest(self, model: Optional[str] = None) -> Optional[str]:
        return f"{self.provider_name}:{model or self.model}"

    def _check_budget(self) -> None:
        if self.max_tokens_budget > 0 and self._tokens_used >= self.max_tokens_budget:
            raise LLMProviderError(
                f"Token budget exceeded ({self._tokens_used} >= {self.max_tokens_budget})."
            )

    def generate(
        self,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        seed: Optional[int] = None,
        timeout: Optional[float] = None,
    ) -> LLMResponse:
        self._check_budget()
        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
        }
        if temperature is not None:
            payload["temperature"] = float(temperature)
        if seed is not None:
            payload["seed"] = int(seed)

        started = time.monotonic()
        try:
            resp = self._session.post(
                f"{self.base_url}/chat/completions",
                headers=self._headers(),
                json=payload,
                timeout=float(timeout if timeout is not None else self.timeout),
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            raise LLMProviderError(
                f"{self.provider_name} request failed: {exc}"
            ) from exc

        latency = round(time.monotonic() - started, 4)
        usage = data.get("usage") or {}
        p_tok = usage.get("prompt_tokens")
        c_tok = usage.get("completion_tokens")
        t_tok = usage.get("total_tokens")
        if isinstance(t_tok, int):
            self._tokens_used += t_tok

        choices = data.get("choices") or []
        text = ""
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get("message") or {}
            text = str(msg.get("content") or "")

        self.logger.info(
            "LLM provider call | PROVIDER=%s | MODEL=%s | LATENCY=%.4fs | TOKENS=%s",
            self.provider_name,
            self.model,
            latency,
            t_tok,
        )
        return LLMResponse(
            text=text,
            model=self.model,
            provider=self.provider_name,
            model_digest=self.get_model_digest(),
            latency_seconds=latency,
            prompt_tokens=p_tok,
            completion_tokens=c_tok,
            total_tokens=t_tok,
            raw=data,
        )

    def generate_json(
        self,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        schema: Optional[dict[str, Any]] = None,
        temperature: Optional[float] = None,
        seed: Optional[int] = None,
        timeout: Optional[float] = None,
        experiment_id: Optional[str] = None,
    ) -> dict[str, Any]:
        res = self.generate(
            prompt=prompt,
            system_prompt=system_prompt,
            temperature=temperature,
            seed=seed,
            timeout=timeout,
        )
        try:
            parsed = json.loads(res.text)
            if not isinstance(parsed, dict):
                raise ValueError("Expected JSON object response.")
            return parsed
        except Exception as exc:
            raise LLMProviderError(
                f"Invalid JSON from {self.provider_name}: {exc}"
            ) from exc

    def close(self) -> None:
        self._session.close()


def create_llm_provider(
    config: Optional[ConfigManager] = None,
    logger_manager: Optional[LoggingManager] = None,
    **overrides: Any,
) -> LLMProvider:
    """Instantiate the configured LLM provider (ollama, vllm, or openai_api)."""
    cfg = config if config is not None else ConfigManager()
    provider_type = (
        str(overrides.get("provider") or cfg.get("llm.provider", "ollama"))
        .strip()
        .lower()
    )
    timeout = float(overrides.get("timeout") or cfg.get("llm.timeout_seconds", 120.0))
    budget = int(
        overrides.get("max_tokens_budget") or cfg.get("llm.max_tokens_budget", 0)
    )

    if provider_type == "ollama":
        return OllamaProvider(config=cfg, logger_manager=logger_manager)

    if provider_type in ("vllm", "openai_api", "openai"):
        section = "vllm" if provider_type == "vllm" else "openai_api"
        default_url = (
            "http://localhost:8000/v1"
            if provider_type == "vllm"
            else "https://api.openai.com/v1"
        )
        base_url = str(
            overrides.get("base_url") or cfg.get(f"llm.{section}.base_url", default_url)
        )
        model = str(
            overrides.get("model")
            or cfg.get(f"llm.{section}.model", cfg.get("ollama.model", "Gemma3:4b"))
        )
        api_key_env = str(cfg.get(f"llm.{section}.api_key_env", "OPENAI_API_KEY"))
        api_key = overrides.get("api_key") or os.environ.get(api_key_env)
        return OpenAICompatibleProvider(
            provider_name=provider_type,
            base_url=base_url,
            model=model,
            api_key=api_key,
            timeout=timeout,
            max_tokens_budget=budget,
            logger_manager=logger_manager,
        )

    raise ValueError(f"Unsupported LLM provider: {provider_type!r}")
