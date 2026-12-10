import json
from pathlib import Path

import pytest

from core.config_manager import (
    ConfigManager,
    ConfigurationError,
)


@pytest.fixture
def config_environment(tmp_path, monkeypatch):
    for key in list(ConfigManager.ENVIRONMENT_MAPPING.keys()):
        monkeypatch.delenv(key, raising=False)
    for key in list(__import__("os").environ.keys()):
        if key.startswith("OASIOS_"):
            monkeypatch.delenv(key, raising=False)

    root = tmp_path / "OASIOS"

    config_dir = root / "config"

    config_dir.mkdir(parents=True)

    return root, config_dir


def test_default_configuration(config_environment):

    root, config_dir = config_environment

    manager = ConfigManager(
        root_dir=root,
        config_dir=config_dir,
        load_environment=False,
    )

    assert manager.get("application.name") == "OASIOS"

    assert manager.get("ollama.model") == "Gemma3:4b"

    assert manager.get("database.path") == "data/oasios.db"


def test_load_json_configuration(config_environment):

    root, config_dir = config_environment

    ollama_config = {
        "host": "http://localhost:11434",
        "model": "test-model",
        "timeout": 120,
    }

    with (config_dir / "ollama.json").open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(ollama_config, file)

    manager = ConfigManager(
        root_dir=root,
        config_dir=config_dir,
        load_environment=False,
    )

    assert manager.get("ollama.model") == "test-model"

    assert manager.get("ollama.timeout") == 120


def test_environment_override(
    config_environment,
    monkeypatch,
):

    root, config_dir = config_environment

    monkeypatch.setenv(
        "OLLAMA_MODEL",
        "environment-model",
    )

    manager = ConfigManager(
        root_dir=root,
        config_dir=config_dir,
        load_environment=False,
    )

    assert manager.get("ollama.model") == "environment-model"


def test_generic_nested_environment_override(
    config_environment,
    monkeypatch,
):

    root, config_dir = config_environment

    monkeypatch.setenv(
        "OASIOS_OLLAMA__TIMEOUT",
        "180",
    )

    manager = ConfigManager(
        root_dir=root,
        config_dir=config_dir,
        load_environment=False,
    )

    assert manager.get("ollama.timeout") == 180


def test_nested_configuration_access(config_environment):

    root, config_dir = config_environment

    manager = ConfigManager(
        root_dir=root,
        config_dir=config_dir,
        load_environment=False,
    )

    assert manager.get("ollama.host") == "http://localhost:11434"

    assert manager.get("nonexistent.key") is None

    assert (
        manager.get(
            "nonexistent.key",
            "default",
        )
        == "default"
    )


def test_get_section_returns_copy(config_environment):

    root, config_dir = config_environment

    manager = ConfigManager(
        root_dir=root,
        config_dir=config_dir,
        load_environment=False,
    )

    section = manager.get_section("ollama")

    section["model"] = "modified-model"

    assert manager.get("ollama.model") == "Gemma3:4b"


def test_set_configuration(config_environment):

    root, config_dir = config_environment

    manager = ConfigManager(
        root_dir=root,
        config_dir=config_dir,
        load_environment=False,
    )

    manager.set("ollama.model", "new-model")

    assert manager.get("ollama.model") == "new-model"


def test_required_configuration(config_environment):

    root, config_dir = config_environment

    manager = ConfigManager(
        root_dir=root,
        config_dir=config_dir,
        load_environment=False,
    )

    manager.validate_required(
        [
            "ollama.host",
            "ollama.model",
            "database.path",
        ]
    )


def test_missing_required_configuration(config_environment):

    root, config_dir = config_environment

    manager = ConfigManager(
        root_dir=root,
        config_dir=config_dir,
        load_environment=False,
    )

    with pytest.raises(ConfigurationError):

        manager.validate_required(
            [
                "database.missing_value",
            ]
        )


def test_invalid_json_configuration(config_environment):

    root, config_dir = config_environment

    with (config_dir / "ollama.json").open(
        "w",
        encoding="utf-8",
    ) as file:

        file.write("{ invalid json }")

    with pytest.raises(ConfigurationError):

        ConfigManager(
            root_dir=root,
            config_dir=config_dir,
            load_environment=False,
        )


def test_path_resolution(config_environment):

    root, config_dir = config_environment

    manager = ConfigManager(
        root_dir=root,
        config_dir=config_dir,
        load_environment=False,
    )

    path = manager.get_path("database.path")

    assert path == (root / "data/oasios.db").resolve()


def test_configuration_export(config_environment):

    root, config_dir = config_environment

    manager = ConfigManager(
        root_dir=root,
        config_dir=config_dir,
        load_environment=False,
    )

    exported = manager.to_dict()

    assert isinstance(exported, dict)

    assert "ollama" in exported

    exported["ollama"]["model"] = "modified"

    assert manager.get("ollama.model") == "Gemma3:4b"


def test_models_json_and_ollama_json_agree_on_default_model():
    root = Path(__file__).resolve().parent.parent
    models_cfg = json.loads(
        (root / "config" / "models.json").read_text(encoding="utf-8")
    )
    ollama_cfg = json.loads(
        (root / "config" / "ollama.json").read_text(encoding="utf-8")
    )
    assert models_cfg["default_model"] == ollama_cfg["model"]
