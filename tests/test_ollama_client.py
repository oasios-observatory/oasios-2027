"""Unit test suite for OASIOS OllamaClient."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent


# Adjust import path according to your project structure
from core.ollama_client import (
    OllamaClient,
    OllamaClientError,
    OllamaConnectionError,
    OllamaGenerationError,
    OllamaModel,
    OllamaModelError,
    OllamaResponseError,
)


@pytest.fixture
def mock_config():
    """Provides a mocked ConfigManager with deterministic defaults."""
    config = MagicMock()
    defaults = {
        "core.ollama.host": "http://localhost:11434",
        "core.ollama.model": "Gemma3:4b",
        "core.ollama.timeout": 30,
        "core.ollama.retries": 3,
        "core.ollama.temperature": 0.7,
        "core.ollama.top_p": 0.9,
        "core.ollama.context_length": 4096,
    }
    config.get.side_effect = lambda key, default=None: defaults.get(key, default)
    return config


@pytest.fixture
def mock_logger_manager():
    """Provides a mocked LoggingManager."""
    manager = MagicMock()
    manager.get_logger.return_value = MagicMock()
    return manager


@pytest.fixture
def client(mock_config, mock_logger_manager):
    """Instantiates an OllamaClient with mocked dependencies and HTTP session."""
    with patch("core.ollama_client.requests.Session") as mock_session_cls:
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        instance = OllamaClient(
            config=mock_config,
            logger_manager=mock_logger_manager,
        )
        yield instance
        instance.close()


# ==========================================================
# INITIALIZATION & VALIDATION TESTS
# ==========================================================


def test_init_success_with_explicit_overrides(mock_config, mock_logger_manager):
    client = OllamaClient(
        host="http://127.0.0.1:8080/",
        model="llama3:8b",
        timeout=60,
        retries=5,
        temperature=0.2,
        top_p=0.5,
        context_length=8192,
        config=mock_config,
        logger_manager=mock_logger_manager,
    )
    assert client.host == "http://127.0.0.1:8080"  # Trailing slash stripped
    assert client.model == "llama3:8b"
    assert client.timeout == 60
    assert client.retries == 5
    assert client.temperature == 0.2
    assert client.top_p == 0.5
    assert client.context_length == 8192
    client.close()


@pytest.mark.parametrize(
    "kwargs, expected_msg",
    [
        ({"host": "   "}, "Ollama host must be a non-empty string."),
        ({"model": ""}, "Ollama model must be a non-empty string."),
        ({"timeout": 0}, "Timeout must be a positive integer."),
        ({"timeout": -5}, "Timeout must be a positive integer."),
        ({"retries": 0}, "Retries must be at least 1."),
        ({"temperature": -0.1}, "Temperature must be between 0 and 2."),
        ({"temperature": 2.1}, "Temperature must be between 0 and 2."),
        ({"top_p": -0.1}, "Top_p must be between 0 and 1."),
        ({"top_p": 1.1}, "Top_p must be between 0 and 1."),
        ({"context_length": 0}, "Context length must be positive."),
    ],
)
def test_init_validation_errors(mock_config, mock_logger_manager, kwargs, expected_msg):
    with pytest.raises(ValueError, match=expected_msg):
        OllamaClient(
            config=mock_config,
            logger_manager=mock_logger_manager,
            **kwargs,
        )


# ==========================================================
# LIFECYCLE & CONTEXT MANAGER TESTS
# ==========================================================


def test_context_manager_closes_session(mock_config, mock_logger_manager):
    with patch("core.ollama_client.requests.Session") as mock_session_cls:
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session

        with OllamaClient(config=mock_config, logger_manager=mock_logger_manager) as c:
            assert not c._closed

        assert c._closed
        mock_session.close.assert_called_once()


def test_operations_on_closed_client_raise_error(client):
    client.close()
    with pytest.raises(OllamaClientError, match="has been closed"):
        client.check_connection()


# ==========================================================
# CONNECTION & MODEL MANAGEMENT TESTS
# ==========================================================


def test_check_connection_success(client):
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    client.session.get.return_value = mock_resp

    assert client.check_connection() is True
    client.session.get.assert_called_once_with(client.host, timeout=5)


def test_check_connection_failure(client):
    client.session.get.side_effect = requests.ConnectionError("Connection refused")
    assert client.check_connection() is False


def test_require_connection_raises(client):
    client.session.get.side_effect = requests.Timeout("Timed out")
    with pytest.raises(OllamaConnectionError, match="Cannot connect to Ollama"):
        client.require_connection()


def test_list_models_success(client):
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "models": [
            {"name": "Gemma3:4b", "size": 1024, "modified_at": "2026-01-01T00:00:00Z"},
            {"name": "mistral:latest"},
        ]
    }
    client.session.get.return_value = mock_resp

    models = client.list_models()
    assert len(models) == 2
    assert isinstance(models[0], OllamaModel)
    assert models[0].name == "Gemma3:4b"
    assert client.get_model_names() == ["Gemma3:4b", "mistral:latest"]


def test_list_models_malformed_response(client):
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"models": "not-a-list"}
    client.session.get.return_value = mock_resp

    with pytest.raises(OllamaResponseError, match="models field must be a list"):
        client.list_models()


def test_model_availability_and_requirement(client):
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"models": [{"name": "Gemma3:4b"}]}
    client.session.get.return_value = mock_resp

    assert client.model_available("Gemma3:4b") is True
    assert client.model_available("nonexistent:latest") is False

    client.require_model("Gemma3:4b")  # Should not raise

    with pytest.raises(OllamaModelError, match="ollama pull nonexistent:latest"):
        client.require_model("nonexistent:latest")


# ==========================================================
# TEXT & JSON GENERATION TESTS
# ==========================================================


def test_generate_text_success(client, mock_logger_manager):
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "model": "Gemma3:4b",
        "response": "  Artificial superintelligence refers to...  ",
        "done": True,
    }
    client.session.post.return_value = mock_resp

    output = client.generate(
        prompt="Explain ASI",
        system_prompt="Be concise.",
        temperature=0.3,
        experiment_id="EXP-42",
    )

    assert output == "Artificial superintelligence refers to..."
    mock_logger_manager.log_inference.assert_called_once()
    call_kwargs = mock_logger_manager.log_inference.call_args.kwargs
    assert call_kwargs["status"] == "SUCCESS"
    assert call_kwargs["experiment_id"] == "EXP-42"


def test_generate_empty_response_raises_error(client):
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "model": "Gemma3:4b",
        "response": "   \n  ",
        "done": True,
    }
    client.session.post.return_value = mock_resp

    with pytest.raises(OllamaResponseError, match="empty response"):
        client.generate(prompt="Hello")


def test_generate_json_success(client):
    payload_data = {"topic": "ASI", "uncertainty": "high"}
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "model": "Gemma3:4b",
        "response": json.dumps(payload_data),
        "done": True,
    }
    client.session.post.return_value = mock_resp

    schema = {"type": "object", "properties": {"topic": {"type": "string"}}}
    result = client.generate_json(prompt="Give JSON", schema=schema)

    assert result == payload_data
    sent_payload = client.session.post.call_args.kwargs["json"]
    assert sent_payload["format"] == schema


def test_generate_json_invalid_json_raises_error(client):
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "model": "Gemma3:4b",
        "response": "```json\n{invalid_json}\n```",
        "done": True,
    }
    client.session.post.return_value = mock_resp

    with pytest.raises(OllamaResponseError, match="Invalid JSON returned"):
        client.generate_json(prompt="Give JSON")


# ==========================================================
# RETRY & HTTP ERROR HANDLING TESTS
# ==========================================================


@patch("core.ollama_client.time.sleep")
def test_retry_on_transient_errors_then_succeed(mock_sleep, client):
    fail_resp = MagicMock()
    http_err = requests.HTTPError("503 Service Unavailable")
    http_err.response = MagicMock(status_code=503)
    fail_resp.raise_for_status.side_effect = http_err

    success_resp = MagicMock()
    success_resp.raise_for_status.return_value = None
    success_resp.json.return_value = {
        "model": "Gemma3:4b",
        "response": "Recovered response",
        "done": True,
    }

    client.session.post.side_effect = [
        requests.ConnectionError("Reset by peer"),
        fail_resp,
        success_resp,
    ]

    result = client.generate(prompt="Test retry")
    assert result == "Recovered response"
    assert client.session.post.call_count == 3
    assert mock_sleep.call_count == 2  # Backoff sleeps between 3 attempts


@patch("core.ollama_client.time.sleep")
def test_no_retry_on_4xx_client_error(mock_sleep, client):
    bad_req_resp = MagicMock()
    http_err = requests.HTTPError("400 Bad Request")
    http_err.response = MagicMock(status_code=400)
    bad_req_resp.raise_for_status.side_effect = http_err

    client.session.post.return_value = bad_req_resp

    with pytest.raises(
        OllamaGenerationError, match="Generation failed after 1 attempts"
    ):
        client.generate(prompt="Bad payload")

    assert client.session.post.call_count == 1
    mock_sleep.assert_not_called()
