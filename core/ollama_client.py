"""OASIOS - Ollama Client
Centralized local LLM communication interface for OASIOS.
Responsibilities:

- Connect to the local Ollama server.
- Check server availability.
- Retrieve installed models.
- Verify model availability.
- Generate text responses.
- Generate structured JSON responses.
- Support configurable generation parameters.
- Handle request timeouts.
- Implement controlled retry handling.
- Measure inference latency.
- Integrate with ConfigManager.
- Integrate with LoggingManager.
- Handle HTTP and response errors.
Dependencies:

- requests
- pydantic
Ollama API: GET  /api/tags POST /api/generate
"""

import json
import time
from typing import Optional, Any, Union, Callable
import requests
from pydantic import BaseModel, ValidationError

from core.config_manager import ConfigManager
from core.logging_manager import logging_manager

# ==========================================================
# DEFAULT CONFIGURATION
# ==========================================================
DEFAULT_OLLAMA_HOST = "http://localhost:11434"
DEFAULT_MODEL = "Gemma3:4b"
DEFAULT_TIMEOUT = 300
DEFAULT_RETRIES = 3
DEFAULT_TEMPERATURE = 0.7
DEFAULT_TOP_P = 0.9
DEFAULT_CONTEXT_LENGTH = 4096


# ==========================================================
# CUSTOM EXCEPTIONS
# ==========================================================
class OllamaClientError(Exception):
    """Base exception for Ollama client errors."""


class OllamaConnectionError(OllamaClientError):
    """Raised when Ollama is unavailable."""


class OllamaModelError(OllamaClientError):
    """Raised when a requested model is unavailable."""


class OllamaGenerationError(OllamaClientError):
    """Raised when text generation fails."""


class OllamaResponseError(OllamaClientError):
    """Raised when an LLM response is invalid."""


# ==========================================================
# RESPONSE MODELS
# ==========================================================
class OllamaResponse(BaseModel):
    """Represents an Ollama generation response."""

    model: str
    response: str
    done: bool = True
    total_duration: Optional[int] = None
    load_duration: Optional[int] = None
    prompt_eval_count: Optional[int] = None
    eval_count: Optional[int] = None
    eval_duration: Optional[int] = None


class OllamaModel(BaseModel):
    """Represents an installed Ollama model."""

    name: str
    size: Optional[int] = None
    modified_at: Optional[str] = None
    digest: Optional[str] = None


# ==========================================================
# OLLAMA CLIENT
# ==========================================================
class OllamaClient:
    """Centralized communication interface for Ollama.

    All OASIOS modules should communicate with Ollama
    through this client.

    Configuration is supplied by ConfigManager.

    Logging is supplied by LoggingManager.
    """

    def __init__(
        self,
        host: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[int] = None,
        retries: Optional[int] = None,
        temperature: Optional[float] = None,
        top_p: Optional[float] = None,
        context_length: Optional[int] = None,
        config: Optional[ConfigManager] = None,
        logger_manager: Any = None,
        keep_alive: Optional[Union[int, str]] = None,
    ) -> None:

        # --------------------------------------------------
        # CONFIGURATION
        # --------------------------------------------------

        self.config = (
            config
            if config is not None
            else ConfigManager()
        )

        self.host = (
            host
            if host is not None
            else self.config.get(
                "ollama.host",
                DEFAULT_OLLAMA_HOST,
            )
        ).rstrip("/")

        self.model = (
            model
            if model is not None
            else self.config.get(
                "ollama.model",
                DEFAULT_MODEL,
            )
        )

        self.timeout = (
            timeout
            if timeout is not None
            else self.config.get(
                "ollama.timeout",
                DEFAULT_TIMEOUT,
            )
        )

        self.retries = (
            retries
            if retries is not None
            else self.config.get(
                "ollama.retries",
                DEFAULT_RETRIES,
            )
        )

        self.temperature = (
            temperature
            if temperature is not None
            else self.config.get(
                "ollama.temperature",
                DEFAULT_TEMPERATURE,
            )
        )

        self.top_p = (
            top_p
            if top_p is not None
            else self.config.get(
                "ollama.top_p",
                DEFAULT_TOP_P,
            )
        )

        self.context_length = (
            context_length
            if context_length is not None
            else self.config.get(
                "ollama.context_length",
                DEFAULT_CONTEXT_LENGTH,
            )
        )

        # keep_alive: how long Ollama keeps the model loaded after a request
        # (seconds, or a duration such as "10m"). 0 unloads after every
        # request, so each request starts from a freshly loaded model, which
        # is what makes seeded generation reproducible. None leaves Ollama's
        # default (and sends nothing).
        self.keep_alive = (
            keep_alive
            if keep_alive is not None
            else self.config.get("ollama.keep_alive", None)
        )

        if self.keep_alive is not None:
            if isinstance(self.keep_alive, bool) or not isinstance(
                self.keep_alive, (int, str)
            ):
                raise ValueError(
                    "keep_alive must be an integer (seconds) or a duration string."
                )
            if isinstance(self.keep_alive, str) and not self.keep_alive.strip():
                raise ValueError("keep_alive duration string must not be empty.")

        # Optional live display: when set, generation requests are streamed
        # and every piece of generated text is passed to this callable as it
        # arrives. The final result is identical to a non-streamed request.
        self.stream_callback: Optional[Callable[[str], None]] = None

        # --------------------------------------------------
        # CONFIGURATION VALIDATION
        # --------------------------------------------------

        if not isinstance(self.host, str) or not self.host.strip():
            raise ValueError("Ollama host must be a non-empty string.")

        if not isinstance(self.model, str) or not self.model.strip():
            raise ValueError("Ollama model must be a non-empty string.")

        if not isinstance(self.timeout, int) or self.timeout <= 0:
            raise ValueError("Timeout must be a positive integer.")

        if not isinstance(self.retries, int) or self.retries < 1:
            raise ValueError("Retries must be at least 1.")

        if not isinstance(self.temperature, (int, float)):
            raise ValueError("Temperature must be numeric.")

        if not 0 <= self.temperature <= 2:
            raise ValueError("Temperature must be between 0 and 2.")

        if not isinstance(self.top_p, (int, float)):
            raise ValueError("Top_p must be numeric.")

        if not 0 <= self.top_p <= 1:
            raise ValueError("Top_p must be between 0 and 1.")

        if (
            not isinstance(self.context_length, int)
            or self.context_length <= 0
        ):
            raise ValueError("Context length must be positive.")

        # --------------------------------------------------
        # LOGGING
        # --------------------------------------------------

        self.logger_manager = (
            logger_manager
            if logger_manager is not None
            else logging_manager
        )

        self.logger = self.logger_manager.get_logger(
            "application"
        )

        # --------------------------------------------------
        # HTTP SESSION
        # --------------------------------------------------

        self.session = requests.Session()

        self.session.headers.update({
            "Content-Type": "application/json"
        })

        self._closed = False

        self.logger.info(
            "Ollama client initialized | HOST=%s | MODEL=%s",
            self.host,
            self.model,
        )

    # ======================================================
    # INTERNAL STATE
    # ======================================================

    def _ensure_open(self) -> None:
        """Prevent operations on a closed client."""

        if self._closed:
            raise OllamaClientError(
                "Ollama client has been closed."
            )

    # ======================================================
    # SERVER CONNECTION
    # ======================================================

    def check_connection(self) -> bool:
        """Check whether the Ollama server is accessible."""

        self._ensure_open()

        try:

            response = self.session.get(
                self.host,
                timeout=5,
            )

            response.raise_for_status()

            self.logger.info(
                "Ollama server connection established."
            )

            return True

        except requests.RequestException as error:

            self.logger.warning(
                "Ollama connection failed: %s",
                error,
            )

            return False

    # ======================================================
    # SERVER REQUIREMENT
    # ======================================================

    def require_connection(self) -> None:
        """Raise an exception if Ollama is unavailable."""

        if not self.check_connection():

            raise OllamaConnectionError(
                f"Cannot connect to Ollama at {self.host}. "
                "Ensure Ollama is running."
            )

    # ======================================================
    # MODEL LIST
    # ======================================================

    def list_models(self) -> list[OllamaModel]:
        """Retrieve installed Ollama models."""

        self._ensure_open()

        endpoint = f"{self.host}/api/tags"

        try:

            response = self.session.get(
                endpoint,
                timeout=10,
            )

            response.raise_for_status()

            data = response.json()

            if not isinstance(data, dict):
                raise OllamaResponseError(
                    "Invalid Ollama model response."
                )

            models_data = data.get("models", [])

            if not isinstance(models_data, list):
                raise OllamaResponseError(
                    "Ollama models field must be a list."
                )

            models = [
                OllamaModel(**model)
                for model in models_data
            ]

            self.logger.info(
                "Retrieved %d installed Ollama models.",
                len(models),
            )

            return models

        except requests.RequestException as error:

            raise OllamaConnectionError(
                f"Unable to retrieve Ollama models: {error}"
            ) from error

        except (ValueError, ValidationError) as error:

            raise OllamaResponseError(
                f"Invalid Ollama model response: {error}"
            ) from error

    # ======================================================
    # MODEL AVAILABILITY
    # ======================================================

    def model_available(
        self,
        model: Optional[str] = None,
    ) -> bool:
        """Check whether a model is installed locally."""

        target_model = model or self.model

        try:

            models = self.list_models()

            return any(
                item.name == target_model
                for item in models
            )

        except OllamaClientError:

            return False

    # ======================================================
    # MODEL REQUIREMENT
    # ======================================================

    def require_model(
        self,
        model: Optional[str] = None,
    ) -> None:
        """Raise an exception if the requested model is missing."""

        target_model = model or self.model

        if not self.model_available(target_model):

            raise OllamaModelError(
                f"Model '{target_model}' is not installed. "
                f"Install it using: ollama pull {target_model}"
            )

    # ======================================================
    # GENERATION OPTIONS
    # ======================================================

    def _build_options(
        self,
        temperature: Optional[float] = None,
        top_p: Optional[float] = None,
        context_length: Optional[int] = None,
        seed: Optional[int] = None,
    ) -> dict[str, Any]:
        """
        Construct Ollama generation options.

        ``seed`` makes sampling reproducible for the same model, prompt and
        options. It is sent only when provided, and is reduced modulo 2**31
        because Ollama expects a 32-bit seed.
        """

        selected_temperature = (
            self.temperature
            if temperature is None
            else temperature
        )

        selected_top_p = (
            self.top_p
            if top_p is None
            else top_p
        )

        selected_context = (
            self.context_length
            if context_length is None
            else context_length
        )

        if not isinstance(selected_temperature, (int, float)):
            raise ValueError("Temperature must be numeric.")

        if not 0 <= selected_temperature <= 2:
            raise ValueError("Temperature must be between 0 and 2.")

        if not isinstance(selected_top_p, (int, float)):
            raise ValueError("Top_p must be numeric.")

        if not 0 <= selected_top_p <= 1:
            raise ValueError("Top_p must be between 0 and 1.")

        if (
            not isinstance(selected_context, int)
            or selected_context <= 0
        ):
            raise ValueError("Context length must be positive.")

        options = {
            "temperature": selected_temperature,
            "top_p": selected_top_p,
            "num_ctx": selected_context,
        }

        if seed is not None:

            if isinstance(seed, bool) or not isinstance(seed, int):
                raise ValueError("Seed must be an integer.")

            options["seed"] = seed % (2**31)

        return options

    def _emit(self, text: str) -> None:
        """
        Pass generated text to the display callback.

        A failing callback must never break a generation that may have taken
        minutes, so the error is logged and the callback is switched off.
        """
        callback = self.stream_callback

        if callback is None:
            return

        self._emitted_this_attempt = True

        try:
            callback(text)
        except Exception as error:  # noqa: BLE001
            self.logger.warning(
                "Stream display callback failed and was disabled: %s",
                error,
            )
            self.stream_callback = None

    def _read_stream(
        self,
        endpoint: str,
        payload: dict[str, Any],
        request_timeout: int,
    ) -> dict[str, Any]:
        """
        Read a streamed generation and return it as one response dictionary.

        The read timeout applies between pieces of text, not to the whole
        generation.
        """
        streamed_payload = {**payload, "stream": True}

        pieces: list[str] = []
        final: Optional[dict[str, Any]] = None

        with self.session.post(
            endpoint,
            json=streamed_payload,
            timeout=request_timeout,
            stream=True,
        ) as response:

            response.raise_for_status()

            for line in response.iter_lines():

                if not line:
                    continue

                chunk = json.loads(line)

                if not isinstance(chunk, dict):
                    raise OllamaResponseError(
                        "Ollama returned an invalid stream chunk."
                    )

                if "error" in chunk:
                    raise OllamaResponseError(
                        f"Ollama reported an error: {chunk['error']}"
                    )

                text = chunk.get("response", "")

                if text:
                    pieces.append(text)
                    self._emit(text)

                if chunk.get("done"):
                    final = chunk

        if final is None:
            raise OllamaResponseError(
                "Ollama returned an incomplete response."
            )

        return {**final, "response": "".join(pieces)}

    def _apply_keep_alive(self, payload: dict[str, Any]) -> None:
        """Add keep_alive to a request payload when one is configured."""
        if self.keep_alive is not None:
            payload["keep_alive"] = self.keep_alive

    # ======================================================
    # GENERATION REQUEST
    # ======================================================

    def _generate_request(
        self,
        payload: dict[str, Any],
        model: str,
        experiment_id: Optional[str] = None,
        timeout: Optional[int] = None,
    ) -> OllamaResponse:
        """Execute an Ollama generation request.

        Retries transient connection and server errors.

        Permanent HTTP client errors are not retried.
        """

        self._ensure_open()

        endpoint = f"{self.host}/api/generate"

        request_timeout = (
            timeout
            if timeout is not None
            else self.timeout
        )

        if (
            not isinstance(request_timeout, int)
            or request_timeout <= 0
        ):
            raise ValueError("Request timeout must be positive.")

        last_error = None

        for attempt in range(1, self.retries + 1):

            start_time = time.perf_counter()

            status = "FAILED"

            self._emitted_this_attempt = False

            try:

                if self.stream_callback is not None and "prompt" in payload:

                    data = self._read_stream(
                        endpoint,
                        payload,
                        request_timeout,
                    )

                else:

                    response = self.session.post(
                        endpoint,
                        json=payload,
                        timeout=request_timeout,
                    )

                    response.raise_for_status()

                    data = response.json()

                if not isinstance(data, dict):
                    raise OllamaResponseError(
                        "Ollama returned an invalid response object."
                    )

                result = OllamaResponse(**data)

                if not result.done:
                    raise OllamaResponseError(
                        "Ollama returned an incomplete response."
                    )

                status = "SUCCESS"

                return result

            except requests.HTTPError as error:

                last_error = error

                status_code = (
                    error.response.status_code
                    if error.response is not None
                    else None
                )

                self.logger.error(
                    "Ollama HTTP error | STATUS=%s | ATTEMPT=%d/%d",
                    status_code,
                    attempt,
                    self.retries,
                )

                # Client errors are generally permanent.
                if (
                    status_code is not None
                    and 400 <= status_code < 500
                ):
                    break

            except requests.RequestException as error:

                last_error = error

                self.logger.warning(
                    "Ollama request failed | ATTEMPT=%d/%d | ERROR=%s",
                    attempt,
                    self.retries,
                    error,
                )

            except (ValueError, ValidationError) as error:

                last_error = OllamaResponseError(
                    f"Invalid Ollama response: {error}"
                )

                break

            except OllamaResponseError as error:

                last_error = error

                break

            finally:

                duration = time.perf_counter() - start_time

                self.logger_manager.log_inference(
                    model=model,
                    duration=duration,
                    status=status,
                    experiment_id=experiment_id,
                )

            if attempt < self.retries:

                if self._emitted_this_attempt:
                    self._emit("\n[request interrupted, retrying]\n")

                delay = min(2 ** (attempt - 1), 8)

                self.logger.debug(
                    "Retrying Ollama request in %d seconds.",
                    delay,
                )

                time.sleep(delay)

        raise OllamaGenerationError(
            f"Generation failed after {attempt} attempts: "
            f"{last_error}"
        ) from last_error

    # ======================================================
    # TEXT GENERATION
    # ======================================================

    def generate(
        self,
        prompt: str,
        model: Optional[str] = None,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        top_p: Optional[float] = None,
        context_length: Optional[int] = None,
        experiment_id: Optional[str] = None,
        timeout: Optional[int] = None,
        seed: Optional[int] = None,
    ) -> str:
        """Generate a text response using Ollama."""

        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Prompt must be a non-empty string.")

        target_model = model or self.model

        payload = {
            "model": target_model,
            "prompt": prompt,
            "stream": False,
            "options": self._build_options(
                temperature=temperature,
                top_p=top_p,
                context_length=context_length,
                seed=seed,
            ),
        }

        if system_prompt:
            payload["system"] = system_prompt

        self._apply_keep_alive(payload)

        result = self._generate_request(
            payload=payload,
            model=target_model,
            experiment_id=experiment_id,
            timeout=timeout,
        )

        generated_text = result.response.strip()

        if not generated_text:
            raise OllamaResponseError(
                "Ollama returned an empty response."
            )

        self.logger.info(
            "Generation completed | MODEL=%s | EXPERIMENT=%s",
            target_model,
            experiment_id or "N/A",
        )

        return generated_text

    # ======================================================
    # JSON GENERATION
    # ======================================================

    def generate_json(
        self,
        prompt: str,
        model: Optional[str] = None,
        schema: Optional[dict] = None,
        system_prompt: Optional[str] = None,
        experiment_id: Optional[str] = None,
        temperature: Optional[float] = None,
        top_p: Optional[float] = None,
        context_length: Optional[int] = None,
        timeout: Optional[int] = None,
        seed: Optional[int] = None,
    ) -> dict[str, Any]:
        """Generate and validate a structured JSON response."""

        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Prompt must be a non-empty string.")

        if schema is not None and not isinstance(schema, dict):
            raise ValueError("JSON schema must be a dictionary.")

        target_model = model or self.model

        instructions = (
            "Return a valid JSON object only. "
            "Do not include Markdown code fences, "
            "explanations, or text outside the JSON."
        )

        system_prompt = (
            f"{system_prompt}\n\n{instructions}"
            if system_prompt
            else instructions
        )

        payload = {
            "model": target_model,
            "prompt": prompt,
            "system": system_prompt,
            "stream": False,
            "format": schema if schema else "json",
            "options": self._build_options(
                temperature=temperature,
                top_p=top_p,
                context_length=context_length,
                seed=seed,
            ),
        }

        self._apply_keep_alive(payload)

        result = self._generate_request(
            payload=payload,
            model=target_model,
            experiment_id=experiment_id,
            timeout=timeout,
        )

        try:

            parsed = json.loads(result.response)

        except json.JSONDecodeError as error:

            raise OllamaResponseError(
                f"Invalid JSON returned by Ollama: {error}"
            ) from error

        if not isinstance(parsed, dict):
            raise OllamaResponseError(
                "Expected a JSON object."
            )

        self.logger.info(
            "JSON generation completed | MODEL=%s | EXPERIMENT=%s",
            target_model,
            experiment_id or "N/A",
        )

        return parsed

    # ======================================================
    # MODEL INFORMATION
    # ======================================================

    def unload_model(self, model: Optional[str] = None) -> None:
        """Ask Ollama to unload a model from memory, clearing its cached state."""

        target_model = model or self.model

        self._generate_request(
            payload={
                "model": target_model,
                "keep_alive": 0,
                "stream": False,
            },
            model=target_model,
        )

        self.logger.info("Model unloaded | MODEL=%s", target_model)

    def ensure_cold_start(self) -> bool:
        """
        Begin from a freshly loaded model when ``keep_alive`` is 0.

        With ``keep_alive=0`` every request unloads the model afterwards, so
        only a first request that finds the model already loaded by something
        else would run warm. Unloading once up front removes that exception.

        Returns True if the model was unloaded, False if nothing was done.
        """
        if (
            isinstance(self.keep_alive, int)
            and not isinstance(self.keep_alive, bool)
            and self.keep_alive == 0
        ):
            self.unload_model()
            return True

        return False

    def get_model_digest(self, model: Optional[str] = None) -> Optional[str]:
        """Return the Ollama SHA-256 digest for the active or requested model, if available."""
        target = model or self.model
        cache = getattr(self, "_model_digests", None)
        if cache is None:
            cache = {}
            self._model_digests = cache
        if target in cache:
            return cache[target]
        try:
            for item in self.list_models():
                if item.name == target or item.name.split(":")[0] == target.split(":")[0]:
                    if item.digest:
                        cache[target] = str(item.digest)
                        return cache[target]
        except Exception:
            return None
        return None

    def get_model_names(self) -> list[str]:
        """Return installed model names."""

        return [
            model.name
            for model in self.list_models()
        ]

    # ======================================================
    # CLIENT SHUTDOWN
    # ======================================================

    def close(self) -> None:
        """Close the HTTP session safely."""

        if self._closed:
            return

        self.session.close()

        self._closed = True

        self.logger.info(
            "Ollama client session closed."
        )

    # ======================================================
    # CONTEXT MANAGER
    # ======================================================

    def __enter__(self):
        self._ensure_open()
        return self

    def __exit__(
        self,
        exc_type,
        exc_value,
        traceback,
    ) -> bool:

        self.close()

        return False

# ==========================================================
# MODULE TEST
# ==========================================================
if __name__ == "__main__":

    print("\nOASIOS Ollama Client Test")
    print("=" * 55)

    try:

        with OllamaClient() as client:

            if not client.check_connection():
                raise OllamaConnectionError(
                    "Ollama is not running."
                )

            print("\n[OK] Ollama server is available.")

            models = client.list_models()

            print("\nInstalled models:")

            for model in models:
                print(f"- {model.name}")

            client.require_model()

            print(
                f"\n[OK] Default model available: {client.model}"
            )

            print("\nTesting text generation...")

            result = client.generate(
                prompt=(
                    "Explain artificial superintelligence "
                    "in approximately 100 words."
                ),
                experiment_id="TEST-001",
            )

            print("\nGenerated response:")
            print(result)

            print("\nTesting JSON generation...")

            json_result = client.generate_json(
                prompt=(
                    "Create a JSON object with the fields "
                    "topic, development_stage, uncertainty. "
                    "Use short string values."
                ),
                experiment_id="TEST-001",
            )

            print("\nGenerated JSON:")

            print(
                json.dumps(
                    json_result,
                    indent=4,
                    ensure_ascii=False,
                )
            )

            print("\n[OK] Ollama client tests completed.")

    except OllamaClientError as error:

        print(f"\n[ERROR] {error}")
        raise
