"""
OASIOS Streaming Tests.

``OllamaClient.stream_callback`` shows generated text live. These tests pin
down that streaming is optional, that the final result is identical to a
non-streamed request, and that display problems or interrupted streams are
handled without breaking or silently corrupting a generation.

Tests use a fake HTTP session; no Ollama is needed.
"""

import json

import pytest
import requests

from core.config_manager import ConfigManager
from core.ollama_client import OllamaClient, OllamaGenerationError


def line(**fields) -> bytes:
    fields.setdefault("model", "m")
    return json.dumps(fields).encode()


class FakeStream:
    """Stands in for a streaming requests.Response."""

    def __init__(self, lines, fail_after=None):
        self.lines = lines
        self.fail_after = fail_after

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def raise_for_status(self):
        return None

    def iter_lines(self):
        for index, item in enumerate(self.lines):
            if self.fail_after is not None and index == self.fail_after:
                raise requests.ConnectionError("connection dropped")
            yield item


class FakePlain:
    """Stands in for a normal (non-streamed) requests.Response."""

    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        return None

    def json(self):
        return self.data


GOOD_STREAM = [
    line(response='{"ti', done=False),
    line(response='tle": "x"}', done=False),
    line(response="", done=True),
]


@pytest.fixture
def client(monkeypatch) -> OllamaClient:
    monkeypatch.setattr("core.ollama_client.time.sleep", lambda seconds: None)
    c = OllamaClient(config=ConfigManager(load_environment=False))
    c.retries = 3
    return c


@pytest.fixture
def calls(client, monkeypatch) -> list:
    """Install a fake session.post that serves GOOD_STREAM and records calls."""
    recorded = []

    def fake_post(url, json=None, timeout=None, stream=False):
        recorded.append({"payload": json, "timeout": timeout, "stream": stream})
        if stream:
            return FakeStream(GOOD_STREAM)
        return FakePlain({"model": "m", "response": '{"title": "x"}', "done": True})

    monkeypatch.setattr(client.session, "post", fake_post)
    return recorded


class TestStreaming:
    def test_chunks_reach_the_callback_in_order_and_the_result_is_unchanged(
        self, client, calls
    ):
        seen = []
        client.stream_callback = seen.append

        result = client.generate_json(prompt="p")

        assert seen == ['{"ti', 'tle": "x"}']
        assert result == {"title": "x"}

    def test_streamed_and_plain_results_are_identical(self, client, calls):
        plain = client.generate_json(prompt="p")
        client.stream_callback = lambda text: None
        streamed = client.generate_json(prompt="p")
        assert streamed == plain

    def test_generate_text_streams_too(self, client, calls):
        seen = []
        client.stream_callback = seen.append
        assert client.generate(prompt="p") == '{"title": "x"}'
        assert "".join(seen) == '{"title": "x"}'

    def test_streaming_requests_a_stream(self, client, calls):
        client.stream_callback = lambda text: None
        client.generate_json(prompt="p")
        assert calls[0]["payload"]["stream"] is True
        assert calls[0]["stream"] is True

    def test_without_a_callback_the_normal_path_is_used(self, client, calls):
        client.generate_json(prompt="p")
        assert calls[0]["payload"]["stream"] is False
        assert calls[0]["stream"] is False

    def test_the_request_timeout_applies_to_streams(self, client, calls):
        client.stream_callback = lambda text: None
        client.generate_json(prompt="p")
        assert calls[0]["timeout"] == client.timeout

    def test_unload_requests_are_never_streamed(self, client, monkeypatch):
        recorded = []

        def fake_post(url, json=None, timeout=None, stream=False):
            recorded.append(stream)
            return FakePlain({"model": "m", "response": "", "done": True})

        monkeypatch.setattr(client.session, "post", fake_post)
        seen = []
        client.stream_callback = seen.append

        client.unload_model()

        assert recorded == [False]
        assert seen == []

    def test_blank_lines_in_the_stream_are_ignored(self, client, monkeypatch):
        monkeypatch.setattr(
            client.session,
            "post",
            lambda *a, **k: FakeStream(
                [
                    b"",
                    line(response='{"a": 1}', done=False),
                    b"",
                    line(response="", done=True),
                ]
            ),
        )
        client.stream_callback = lambda text: None
        assert client.generate_json(prompt="p") == {"a": 1}


class TestStreamingFailures:
    def test_a_failing_callback_does_not_break_the_generation(self, client, calls):
        def broken(text):
            raise RuntimeError("terminal closed")

        client.stream_callback = broken

        result = client.generate_json(prompt="p")

        assert result == {"title": "x"}
        assert client.stream_callback is None  # switched off after the failure

    def test_a_stream_that_never_finishes_is_an_error(self, client, monkeypatch):
        monkeypatch.setattr(
            client.session,
            "post",
            lambda *a, **k: FakeStream([line(response='{"a":', done=False)]),
        )
        client.stream_callback = lambda text: None
        with pytest.raises(OllamaGenerationError):
            client.generate_json(prompt="p")

    def test_an_error_reported_in_the_stream_is_raised(self, client, monkeypatch):
        monkeypatch.setattr(
            client.session,
            "post",
            lambda *a, **k: FakeStream([line(error="model crashed")]),
        )
        client.stream_callback = lambda text: None
        with pytest.raises(OllamaGenerationError, match="model crashed"):
            client.generate_json(prompt="p")

    def test_malformed_stream_data_is_not_retried(self, client, monkeypatch):
        attempts = []

        def fake_post(*args, **kwargs):
            attempts.append(1)
            return FakeStream([b"this is not json"])

        monkeypatch.setattr(client.session, "post", fake_post)
        client.stream_callback = lambda text: None

        with pytest.raises(OllamaGenerationError):
            client.generate_json(prompt="p")

        assert len(attempts) == 1

    def test_an_interrupted_stream_is_retried_and_the_display_is_marked(
        self, client, monkeypatch
    ):
        attempts = []

        def fake_post(*args, **kwargs):
            attempts.append(1)
            if len(attempts) == 1:
                return FakeStream(GOOD_STREAM, fail_after=1)  # one chunk, then drop
            return FakeStream(GOOD_STREAM)

        monkeypatch.setattr(client.session, "post", fake_post)
        seen = []
        client.stream_callback = seen.append

        result = client.generate_json(prompt="p")

        assert result == {"title": "x"}
        assert len(attempts) == 2
        assert any("retrying" in text for text in seen)
        # the discarded partial text is not part of the final result
        assert "".join(t for t in seen if "retrying" not in t).count('"ti') == 2
