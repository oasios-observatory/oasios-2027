"""
OASIOS Seed Propagation Tests.

The scenario seed must reach Ollama so that the same seed, model, prompt
version and temperature reproduce the same narrative. The seed is sent only
when one exists, so unseeded callers behave exactly as before.

Tests:
    - OllamaClient: option construction and request forwarding
    - OllamaClient keep_alive and cold start (needed for dependable replay:
      a seed reproduces text only from the same model state, and a freshly
      loaded model is a state that can be recreated at will)
    - ScenarioCorrector: forwarding
(Narrative generator, validation manager, generator and orchestration
seed forwarding are tested next to those components.)
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from core.config_manager import ConfigManager
from core.ollama_client import OllamaClient
from scenario_engine.scenario_corrector import ScenarioCorrector


@pytest.fixture
def client() -> OllamaClient:
    return OllamaClient(config=ConfigManager(load_environment=False))


@pytest.fixture
def captured(client, monkeypatch) -> dict:
    """Capture the payload that would be sent to Ollama."""
    sent = {}

    def fake_request(payload, model, experiment_id=None, timeout=None):
        sent["payload"] = payload
        return SimpleNamespace(response='{"ok": "yes"}')

    monkeypatch.setattr(client, "_generate_request", fake_request)
    return sent


class TestOllamaClientSeed:
    def test_no_seed_means_no_seed_option(self, client):
        assert "seed" not in client._build_options()

    def test_seed_is_included_when_given(self, client):
        assert client._build_options(seed=42)["seed"] == 42

    def test_seed_zero_is_a_valid_seed(self, client):
        assert client._build_options(seed=0)["seed"] == 0

    def test_other_options_are_unchanged_by_a_seed(self, client):
        without = client._build_options()
        with_seed = client._build_options(seed=7)
        assert {k: v for k, v in with_seed.items() if k != "seed"} == without

    @pytest.mark.parametrize(
        "seed,expected",
        [
            (2**31 + 5, 5),
            (2**31 - 1, 2**31 - 1),
            (-1, 2**31 - 1),
            (10**12, 10**12 % 2**31),
        ],
    )
    def test_seed_is_reduced_to_32_bits(self, client, seed, expected):
        assert client._build_options(seed=seed)["seed"] == expected

    def test_same_seed_gives_same_option(self, client):
        assert client._build_options(seed=123) == client._build_options(seed=123)

    @pytest.mark.parametrize("seed", [True, False, "5", 1.5, [1]])
    def test_invalid_seed_rejected(self, client, seed):
        with pytest.raises(ValueError, match="Seed"):
            client._build_options(seed=seed)

    def test_generate_json_forwards_seed(self, client, captured):
        client.generate_json(prompt="p", seed=99)
        assert captured["payload"]["options"]["seed"] == 99

    def test_generate_json_without_seed_sends_none(self, client, captured):
        client.generate_json(prompt="p")
        assert "seed" not in captured["payload"]["options"]

    def test_generate_forwards_seed(self, client, monkeypatch):
        sent = {}

        def fake_request(payload, model, experiment_id=None, timeout=None):
            sent["payload"] = payload
            return SimpleNamespace(response="some text")

        monkeypatch.setattr(client, "_generate_request", fake_request)
        client.generate(prompt="p", seed=11)
        assert sent["payload"]["options"]["seed"] == 11

    def test_invalid_seed_fails_before_any_request(self, client, captured):
        with pytest.raises(ValueError):
            client.generate_json(prompt="p", seed="x")
        assert "payload" not in captured


class TestCorrectorSeed:
    @pytest.fixture
    def ollama(self) -> MagicMock:
        mock = MagicMock()
        mock.generate_json.return_value = {"title": "fixed"}
        return mock

    def test_seed_is_forwarded(self, ollama):
        ScenarioCorrector(ollama_client=ollama).correct_scenario(
            invalid_output={"title": "x"}, validation_errors=["e"], seed=9
        )
        assert ollama.generate_json.call_args.kwargs["seed"] == 9

    def test_no_seed_is_not_sent(self, ollama):
        ScenarioCorrector(ollama_client=ollama).correct_scenario(
            invalid_output={"title": "x"}, validation_errors=["e"]
        )
        assert "seed" not in ollama.generate_json.call_args.kwargs


class TestKeepAlive:
    @pytest.fixture
    def config(self) -> ConfigManager:
        return ConfigManager(load_environment=False)

    def _capture(self, client, monkeypatch) -> dict:
        sent = {}

        def fake_request(payload, model, experiment_id=None, timeout=None):
            sent["payload"] = payload
            return SimpleNamespace(response='{"ok": "yes"}')

        monkeypatch.setattr(client, "_generate_request", fake_request)
        return sent

    def test_nothing_is_sent_by_default(self, config, monkeypatch):
        client = OllamaClient(config=config)
        client.keep_alive = None
        sent = self._capture(client, monkeypatch)

        client.generate_json(prompt="p")

        assert "keep_alive" not in sent["payload"]

    def test_zero_is_sent_by_generate_json(self, config, monkeypatch):
        client = OllamaClient(config=config, keep_alive=0)
        sent = self._capture(client, monkeypatch)

        client.generate_json(prompt="p")

        assert sent["payload"]["keep_alive"] == 0

    def test_zero_is_sent_by_generate(self, config, monkeypatch):
        client = OllamaClient(config=config, keep_alive=0)
        sent = self._capture(client, monkeypatch)

        client.generate(prompt="p")

        assert sent["payload"]["keep_alive"] == 0

    def test_duration_string_is_sent(self, config, monkeypatch):
        client = OllamaClient(config=config, keep_alive="10m")
        sent = self._capture(client, monkeypatch)

        client.generate_json(prompt="p")

        assert sent["payload"]["keep_alive"] == "10m"

    def test_setting_can_come_from_configuration(self, config):
        config.set("ollama.keep_alive", 0)
        assert OllamaClient(config=config).keep_alive == 0

    def test_explicit_argument_overrides_configuration(self, config):
        config.set("ollama.keep_alive", 0)
        assert OllamaClient(config=config, keep_alive="5m").keep_alive == "5m"

    @pytest.mark.parametrize("value", [True, False, 1.5, "", "   ", ["5m"]])
    def test_invalid_values_rejected(self, config, value):
        with pytest.raises(ValueError, match="keep_alive"):
            OllamaClient(config=config, keep_alive=value)

    def test_unload_model_sends_a_prompt_free_unload_request(self, config, monkeypatch):
        client = OllamaClient(config=config)
        sent = {}

        def fake_request(payload, model, experiment_id=None, timeout=None):
            sent.update(payload=payload, model=model)
            return SimpleNamespace(response="")

        monkeypatch.setattr(client, "_generate_request", fake_request)

        client.unload_model()

        assert sent["payload"] == {
            "model": client.model,
            "keep_alive": 0,
            "stream": False,
        }
        assert sent["model"] == client.model

    def test_ensure_cold_start_unloads_only_when_keep_alive_is_zero(
        self, config, monkeypatch
    ):
        client = OllamaClient(config=config, keep_alive=0)
        unloaded = []
        monkeypatch.setattr(client, "unload_model", lambda *a, **k: unloaded.append(1))

        assert client.ensure_cold_start() is True
        assert unloaded == [1]

    @pytest.mark.parametrize("keep_alive", [None, 300, "10m", -1])
    def test_ensure_cold_start_does_nothing_otherwise(
        self, config, monkeypatch, keep_alive
    ):
        client = OllamaClient(config=config)
        client.keep_alive = keep_alive
        unloaded = []
        monkeypatch.setattr(client, "unload_model", lambda *a, **k: unloaded.append(1))

        assert client.ensure_cold_start() is False
        assert unloaded == []
