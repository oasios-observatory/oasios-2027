"""
OASIOS Configuration Manager

Centralized configuration management for the OASIOS application.

Configuration sources, in order of precedence:

1. Built-in defaults
2. JSON configuration files
3. Environment variables

Supports:
- Environment variable loading through .env
- JSON configuration loading
- Nested configuration access
- Environment variable overrides
- Recursive configuration merging
- Filesystem path resolution
- Configuration validation
- Runtime configuration modification
- Configuration export
"""

from __future__ import annotations

import json
import os
from copy import deepcopy
from pathlib import Path
from typing import Any, Optional

import yaml
from dotenv import load_dotenv

# =============================================================
# EXCEPTIONS
# =============================================================


class ConfigurationError(Exception):
    """Raised when configuration loading or validation fails."""


# =============================================================
# CONFIGURATION MANAGER
# =============================================================


class ConfigManager:
    """
    Centralized application configuration manager.
    """

    # ---------------------------------------------------------
    # DEFAULT CONFIGURATION
    # ---------------------------------------------------------

    DEFAULT_CONFIG = {
        "application": {
            "name": "OASIOS",
            "version": "0.1.0",
            "debug": False,
        },
        "ollama": {
            "host": "http://localhost:11434",
            "model": "Gemma3:4b",
            "timeout": 600,
            "retries": 3,
            "temperature": 0.7,
            "top_p": 0.9,
            "context_length": 4096,
        },
        "database": {
            "path": "data/oasios.db",
            "timeout": 30,
            "foreign_keys": True,
        },
        "logging": {
            "level": "INFO",
            "directory": "logs",
            "rotation": True,
            "max_bytes": 5242880,
            "backup_count": 5,
        },
    }

    # ---------------------------------------------------------
    # CONFIGURATION FILES
    # ---------------------------------------------------------

    CONFIG_FILES = [
        "settings.json",
        "models.json",
        "ollama.json",
        "database.json",
        "experiments.json",
        "logging.json",
    ]

    # ---------------------------------------------------------
    # ENVIRONMENT VARIABLE MAPPING
    # ---------------------------------------------------------

    ENVIRONMENT_MAPPING = {
        "OLLAMA_HOST": "ollama.host",
        "OLLAMA_MODEL": "ollama.model",
        "OLLAMA_TIMEOUT": "ollama.timeout",
        "OLLAMA_RETRIES": "ollama.retries",
        "DATABASE_PATH": "database.path",
        "LOG_LEVEL": "logging.level",
    }

    # ---------------------------------------------------------
    # INITIALIZATION
    # ---------------------------------------------------------

    def __init__(
        self,
        root_dir: Optional[str | Path] = None,
        config_dir: Optional[str | Path] = None,
        env_file: Optional[str | Path] = None,
        load_environment: bool = True,
        defaults: Optional[dict] = None,
    ):
        """
        Initialize the configuration manager.

        Args:
            root_dir:
                Project root directory.

            config_dir:
                Configuration directory.

            env_file:
                Environment file location.

            load_environment:
                Whether to load the .env file.

            defaults:
                Optional custom default configuration.
        """

        # Resolve project root.

        self.root_dir = (
            Path(root_dir).resolve()
            if root_dir
            else Path(__file__).resolve().parent.parent
        )

        # Resolve configuration directory.

        self.config_dir = Path(config_dir) if config_dir else self.root_dir / "config"

        if not self.config_dir.is_absolute():
            self.config_dir = self.root_dir / self.config_dir

        self.config_dir = self.config_dir.resolve()

        # Resolve environment file.

        self.env_file = Path(env_file) if env_file else self.root_dir / ".env"

        if not self.env_file.is_absolute():
            self.env_file = self.root_dir / self.env_file

        self.env_file = self.env_file.resolve()

        # Initialize defaults.

        self._defaults = deepcopy(
            defaults if defaults is not None else self.DEFAULT_CONFIG
        )

        self._config = {}

        # Load environment variables.

        if load_environment:
            self.load_environment()

        # Load complete configuration.

        self.reload()

    # =========================================================
    # ENVIRONMENT MANAGEMENT
    # =========================================================

    def load_environment(self) -> None:
        """
        Load environment variables from the .env file.

        Existing system environment variables are not overwritten.
        """

        if self.env_file.exists():

            load_dotenv(
                dotenv_path=self.env_file,
                override=False,
            )

    # =========================================================
    # CONFIGURATION LOADING
    # =========================================================

    def reload(self) -> None:
        """
        Reload all configuration sources.

        Precedence:

        Defaults < JSON files < Environment variables
        """

        self._config = deepcopy(self._defaults)

        self._load_json_files()

        self._apply_environment_overrides()

    def _load_json_files(self) -> None:
        """
        Load recognized JSON configuration files.

        Each file is loaded into a namespace corresponding
        to its filename.

        Example:

            ollama.json -> ollama
            database.json -> database
        """

        for filename in self.CONFIG_FILES:

            file_path = self.config_dir / filename

            if not file_path.exists():
                continue

            try:

                with file_path.open(
                    "r",
                    encoding="utf-8",
                ) as file:

                    data = json.load(file)

            except json.JSONDecodeError as exc:

                raise ConfigurationError(
                    f"Invalid JSON configuration: {file_path}. " f"Details: {exc}"
                ) from exc

            except OSError as exc:

                raise ConfigurationError(
                    f"Unable to read configuration file: {file_path}. "
                    f"Details: {exc}"
                ) from exc

            if not isinstance(data, dict):

                raise ConfigurationError(
                    f"Configuration file must contain a JSON object: " f"{file_path}"
                )

            namespace = file_path.stem

            self._deep_merge(
                self._config,
                {
                    namespace: data,
                },
            )

    # =========================================================
    # CONFIGURATION MERGING
    # =========================================================

    @staticmethod
    def _deep_merge(
        target: dict,
        source: dict,
    ) -> None:
        """
        Recursively merge configuration dictionaries.

        Existing nested dictionaries are preserved.

        Values from source take precedence over target values.
        """

        for key, value in source.items():

            if (
                key in target
                and isinstance(target[key], dict)
                and isinstance(value, dict)
            ):

                ConfigManager._deep_merge(
                    target[key],
                    value,
                )

            else:

                target[key] = deepcopy(value)

    # =========================================================
    # ENVIRONMENT OVERRIDES
    # =========================================================

    def _apply_environment_overrides(self) -> None:
        """
        Apply environment variable overrides.

        Legacy variables:

            OLLAMA_HOST
            OLLAMA_MODEL
            OLLAMA_TIMEOUT
            OLLAMA_RETRIES
            DATABASE_PATH
            LOG_LEVEL

        Generic nested variables:

            OASIOS_OLLAMA__HOST
            OASIOS_OLLAMA__MODEL
            OASIOS_DATABASE__PATH
            OASIOS_LOGGING__LEVEL

        Double underscores represent nested configuration keys.
        """

        # Apply explicitly mapped environment variables.

        for env_name, config_path in self.ENVIRONMENT_MAPPING.items():

            value = os.getenv(env_name)

            if value is not None:

                self._set_nested_value(
                    config_path,
                    self._parse_environment_value(value),
                )

        # Apply generic OASIOS environment variables.

        prefix = "OASIOS_"

        for env_name, value in os.environ.items():

            if not env_name.startswith(prefix):
                continue

            config_path = env_name[len(prefix) :].lower().replace("__", ".")

            if not config_path:
                continue

            self._set_nested_value(
                config_path,
                self._parse_environment_value(value),
            )

    @staticmethod
    def _parse_environment_value(
        value: str,
    ) -> Any:
        """
        Convert environment variable strings into Python values.

        Examples:

            "300"   -> 300
            "true"  -> True
            "false" -> False
            "0.75"  -> 0.75
            "hello" -> "hello"
        """

        try:

            return json.loads(value)

        except (json.JSONDecodeError, TypeError):

            return value

    # =========================================================
    # CONFIGURATION ACCESS
    # =========================================================

    def get(
        self,
        key: str,
        default: Any = None,
    ) -> Any:
        """
        Retrieve a configuration value.

        Supports nested keys through dot notation.

        Examples:

            config.get("ollama.host")
            config.get("database.path")
            config.get("logging.level")
        """

        if not isinstance(key, str) or not key:

            raise ValueError("Configuration key must be a non-empty string.")

        current = self._config

        for part in key.split("."):

            if not isinstance(current, dict):
                return default

            if part not in current:
                return default

            current = current[part]

        return current

    def require(
        self,
        key: str,
    ) -> Any:
        """
        Retrieve a required configuration value.

        Raises ConfigurationError if the value is missing or None.
        """

        value = self.get(key)

        if value is None:

            raise ConfigurationError(f"Required configuration value is missing: {key}")

        return value

    def get_section(
        self,
        section: str,
    ) -> dict:
        """
        Retrieve an entire configuration section.

        Returns a copy to prevent accidental external modification.
        """

        value = self.get(section)

        if not isinstance(value, dict):
            return {}

        return deepcopy(value)

    # =========================================================
    # CONFIGURATION MODIFICATION
    # =========================================================

    def set(
        self,
        key: str,
        value: Any,
    ) -> None:
        """
        Set a configuration value at runtime.

        Changes remain in memory and are not automatically
        written to configuration files.
        """

        if not isinstance(key, str) or not key:

            raise ValueError("Configuration key must be a non-empty string.")

        self._set_nested_value(
            key,
            value,
        )

    def _set_nested_value(
        self,
        key: str,
        value: Any,
    ) -> None:
        """
        Set a nested configuration value.

        Creates intermediate dictionaries when necessary.
        """

        parts = key.split(".")

        if not all(parts):

            raise ValueError("Configuration key contains an empty section.")

        current = self._config

        for part in parts[:-1]:

            if not isinstance(current.get(part), dict):

                current[part] = {}

            current = current[part]

        current[parts[-1]] = value

    # =========================================================
    # PATH MANAGEMENT
    # =========================================================

    def resolve_path(
        self,
        path: str | Path,
    ) -> Path:
        """
        Resolve a filesystem path.

        Relative paths are resolved against the project root.

        Absolute paths remain absolute.
        """

        path = Path(path)

        if path.is_absolute():

            return path.resolve()

        return (self.root_dir / path).resolve()

    def get_path(
        self,
        key: str,
        default: Optional[str] = None,
    ) -> Optional[Path]:
        """
        Retrieve and resolve a filesystem path from configuration.
        """

        value = self.get(
            key,
            default,
        )

        if value is None:
            return None

        if not isinstance(value, (str, Path)):

            raise ConfigurationError(f"Configuration value is not a valid path: {key}")

        return self.resolve_path(value)

    # =========================================================
    # CONFIGURATION VALIDATION
    # =========================================================

    def validate_required(
        self,
        required_keys: list[str],
    ) -> None:
        """
        Validate required configuration values.

        Args:
            required_keys:
                List of required dot-notation configuration keys.
        """

        missing = []

        for key in required_keys:

            value = self.get(key)

            if value is None:

                missing.append(key)

        if missing:

            raise ConfigurationError(
                "Missing required configuration values: " + ", ".join(missing)
            )

    def load_taxonomy(self, path: Optional[str | Path] = None) -> dict[str, Any]:
        """Load the canonical signal taxonomy configuration from config/taxonomy.yaml."""
        tax_path = Path(path) if path is not None else self.config_dir / "taxonomy.yaml"
        if not tax_path.exists():
            fallback_path = (
                Path(__file__).resolve().parent.parent / "config" / "taxonomy.yaml"
            )
            if fallback_path.exists():
                tax_path = fallback_path
            else:
                raise ConfigurationError(
                    f"Taxonomy configuration not found: {tax_path}"
                )
        raw = yaml.safe_load(tax_path.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict) or not isinstance(raw.get("categories"), dict):
            raise ConfigurationError(f"Invalid taxonomy configuration in {tax_path}")
        categories: dict[str, tuple[str, ...]] = {
            str(cat).strip(): tuple(
                str(t).lower().strip() for t in (terms or ()) if str(t).strip()
            )
            for cat, terms in raw["categories"].items()
        }
        aliases = {
            str(k).strip().lower(): str(v).strip().lower()
            for k, v in (raw.get("legacy_aliases") or {}).items()
            if str(k).strip() and str(v).strip()
        }
        return {
            "version": str(raw.get("version") or "1.0"),
            "fallback_category": str(
                raw.get("fallback_category") or "unclassified"
            ).strip(),
            "categories": categories,
            "legacy_aliases": aliases,
        }

    # =========================================================
    # CONFIGURATION EXPORT
    # =========================================================

    def to_dict(self) -> dict:
        """
        Return a defensive copy of the complete configuration.
        """

        return deepcopy(self._config)

    # =========================================================
    # REPRESENTATION
    # =========================================================

    def __repr__(self) -> str:

        return (
            f"ConfigManager("
            f"root_dir='{self.root_dir}', "
            f"config_dir='{self.config_dir}')"
        )
