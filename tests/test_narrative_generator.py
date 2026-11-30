"""
OASIOS Narrative Generator Tests.

Tests:
    - Prompt template loading from prompts/speculative_narrative.txt
    - Prompt construction (context insertion, brace safety, field guidance)
    - Fail-closed behaviour for missing or malformed templates
    - Request forwarding and error mapping (mocked OllamaClient)
"""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager
from core.ollama_client import OllamaClientError
from scenario_engine.narrative_generator import (
    NarrativeGenerationError,
    NarrativeGenerator,
)

CONTEXT = (
    "ANALYTICAL REGIME TAGS: fast_takeoff_regime\n\n"
    "TRAJECTORY PARAMETERS:\n"
    "- asi_emergence: emergence_mode=single_system_breakout, strategic_decisiveness=0.7"
)


@pytest.fixture
def logger_manager(tmp_path: Path):
    lm = LoggingManager(
        log_directory=tmp_path / "logs", log_level="DEBUG", console_logging=False
    )
    yield lm
    lm.close()


@pytest.fixture
def config() -> ConfigManager:
    return ConfigManager(load_environment=False)


@pytest.fixture
def client() -> MagicMock:
    mock = MagicMock()
    mock.model = "qwen2.5:3b"
    mock.generate_json.return_value = {"title": "x"}
    return mock


@pytest.fixture
def generator(client, config, logger_manager) -> NarrativeGenerator:
    return NarrativeGenerator(
        ollama_client=client, config=config, logger_manager=logger_manager
    )


def sent_prompt(client: MagicMock) -> str:
    return client.generate_json.call_args.kwargs["prompt"]


class TestPromptConstruction:
    def test_prompt_contains_the_specification(self, generator, client):
        generator.generate_narrative(CONTEXT)
        prompt = sent_prompt(client)
        assert CONTEXT in prompt
        assert "{prompt_context}" not in prompt

    def test_prompt_guides_every_narrative_field(self, generator, client):
        generator.generate_narrative(CONTEXT)
        prompt = sent_prompt(client)
        for field in (
            "title",
            "executive_summary",
            "narrative_arcs",
            "catalyst",
            "acceleration",
            "inflection_point",
            "stabilization",
            "implications",
            "economic",
            "geopolitical",
            "societal",
            "alignment",
            "wildcards",
        ):
            assert field in prompt

    def test_prompt_forbids_copying_parameter_text(self, generator, client):
        generator.generate_narrative(CONTEXT)
        prompt = sent_prompt(client).lower()
        assert "snake_case" in prompt
        assert "name=value" in prompt
        assert "plain english" in prompt

    def test_prompt_keeps_structured_fields_copyable(self, generator, client):
        """Parameter-derived fields must still be copied exactly."""
        generator.generate_narrative(CONTEXT)
        prompt = sent_prompt(client)
        for field in ("target_horizon_years", "emergence_profile", "regime_tags"):
            assert field in prompt
        assert "exactly" in prompt

    def test_braces_in_context_are_preserved(self, generator, client):
        generator.generate_narrative("weird {context} with {0} and {prompt_context}")
        assert "weird {context} with {0} and {prompt_context}" in sent_prompt(client)

    def test_context_is_stripped(self, generator, client):
        generator.generate_narrative("\n\n  " + CONTEXT + "  \n")
        assert CONTEXT in sent_prompt(client)

    def test_template_is_cached(self, generator, client):
        generator.generate_narrative(CONTEXT)
        template = generator._prompt_template
        generator.generate_narrative(CONTEXT)
        assert generator._prompt_template is template

    def test_prompt_version_is_declared(self):
        assert isinstance(NarrativeGenerator.PROMPT_VERSION, str)
        assert NarrativeGenerator.PROMPT_VERSION


class TestRequestForwarding:
    def test_schema_experiment_and_temperature_are_forwarded(self, generator, client):
        schema = {"type": "object"}
        generator.generate_narrative(
            CONTEXT, schema=schema, experiment_id="exp-1", temperature=0.2
        )
        kwargs = client.generate_json.call_args.kwargs
        assert kwargs["schema"] == schema
        assert kwargs["experiment_id"] == "exp-1"
        assert kwargs["temperature"] == 0.2
        assert "JSON" in kwargs["system_prompt"]

    def test_seed_is_forwarded_when_given(self, generator, client):
        generator.generate_narrative(CONTEXT, seed=5)
        assert client.generate_json.call_args.kwargs["seed"] == 5

    def test_seed_is_not_sent_when_absent(self, generator, client):
        generator.generate_narrative(CONTEXT)
        assert "seed" not in client.generate_json.call_args.kwargs

    def test_result_is_returned(self, generator, client):
        client.generate_json.return_value = {"title": "Result"}
        assert generator.generate_narrative(CONTEXT) == {"title": "Result"}

    def test_ollama_errors_are_mapped(self, generator, client):
        client.generate_json.side_effect = OllamaClientError("down")
        with pytest.raises(NarrativeGenerationError):
            generator.generate_narrative(CONTEXT)

    @pytest.mark.parametrize("value", ["", "   ", None, 5])
    def test_invalid_context_rejected(self, generator, value):
        with pytest.raises(ValueError):
            generator.generate_narrative(value)


class TestTemplateFailures:
    def _generator(self, tmp_path, client, logger_manager) -> NarrativeGenerator:
        config = ConfigManager(root_dir=tmp_path, load_environment=False)
        return NarrativeGenerator(
            ollama_client=client, config=config, logger_manager=logger_manager
        )

    def test_missing_template_fails_closed(self, tmp_path, client, logger_manager):
        generator = self._generator(tmp_path, client, logger_manager)
        with pytest.raises(NarrativeGenerationError, match="could not be read"):
            generator.generate_narrative(CONTEXT)
        client.generate_json.assert_not_called()

    @pytest.mark.parametrize(
        "template",
        ["No placeholder here.", "{prompt_context} and {prompt_context}"],
    )
    def test_template_must_contain_placeholder_exactly_once(
        self, tmp_path, client, logger_manager, template
    ):
        (tmp_path / "prompts").mkdir()
        (tmp_path / "prompts" / "speculative_narrative.txt").write_text(template)
        generator = self._generator(tmp_path, client, logger_manager)
        with pytest.raises(NarrativeGenerationError, match="exactly once"):
            generator.generate_narrative(CONTEXT)
        client.generate_json.assert_not_called()