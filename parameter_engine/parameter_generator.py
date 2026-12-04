"""
OASIOS — Base Parameter Generator
============================================================

Defines the common abstract interface and shared utilities for
OASIOS parameter generators (speculative, evidence-based, genetic).

Responsibilities:
    - Provide a uniform parameter generation contract
    - Manage deterministic random number generation via seeds
    - Validate generated parameter configurations via ParameterValidator
    - Optionally persist validated parameter sets via ParameterRepository
    - Record generation events via LoggingManager
"""

from __future__ import annotations

import random
from abc import ABC, abstractmethod
from typing import Any, Optional

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager, logging_manager
from database.repositories.parameter_repository import ParameterRepository
from parameter_engine.parameter_validator import ParameterValidator


class ParameterGenerationError(Exception):
    """Raised when parameter generation fails."""


class BaseParameterGenerator(ABC):
    """
    Abstract base class for all OASIOS parameter generators.
    """

    GENERATION_METHOD: str = "speculative"
    GENERATOR_VERSION: str = "0.1.0"

    def __init__(
        self,
        config: Optional[ConfigManager] = None,
        logger_manager: Optional[LoggingManager] = None,
        validator: Optional[ParameterValidator] = None,
        parameter_repository: Optional[ParameterRepository] = None,
    ) -> None:
        self.config = config if config is not None else ConfigManager()
        self.logger_manager = (
            logger_manager if logger_manager is not None else logging_manager
        )
        self.validator = (
            validator
            if validator is not None
            else ParameterValidator(config=self.config)
        )
        self.parameter_repository = parameter_repository
        self.logger = self.logger_manager.get_logger("application")

    # ========================================================
    # SEED & RNG UTILITIES
    # ========================================================

    @staticmethod
    def _create_rng(random_seed: Optional[int] = None) -> random.Random:
        """Create an isolated, deterministic Random instance."""
        if random_seed is not None and (
            isinstance(random_seed, bool) or not isinstance(random_seed, int)
        ):
            raise TypeError("random_seed must be an integer or None.")
        return random.Random(random_seed)

    @staticmethod
    def _derive_seed(base_seed: Optional[int], index: int) -> Optional[int]:
        """Derive a reproducible item seed from a base experiment seed."""
        if base_seed is None:
            return None
        return base_seed + index

    # ========================================================
    # ABSTRACT INTERFACE
    # ========================================================

    @abstractmethod
    def generate_parameters(
        self,
        random_seed: Optional[int] = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """
        Generate a single validated parameter configuration dictionary.
        """

    def build_generation_metadata(
        self,
        random_seed: Optional[int] = None,
        extra: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Construct standardized provenance metadata for a parameter set."""
        metadata: dict[str, Any] = {
            "generator_class": self.__class__.__name__,
            "generator_version": self.GENERATOR_VERSION,
            "generation_method": self.GENERATION_METHOD,
            "schema_version": self.config.get(
                "experiments.schema_version",
                "0.1.0",
            ),
            "random_seed": random_seed,
        }
        if extra:
            metadata.update(extra)
        return metadata

    # ========================================================
    # GENERATION + PERSISTENCE WORKFLOW
    # ========================================================

    def generate_and_persist(
        self,
        experiment_id: str,
        random_seed: Optional[int] = None,
        metadata: Optional[dict[str, Any]] = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """
        Generate a parameter set, validate it, and persist it to SQLite.

        Requires `parameter_repository` to be injected.
        """
        if self.parameter_repository is None:
            raise ParameterGenerationError(
                "ParameterRepository is required to persist parameter sets."
            )

        if not isinstance(experiment_id, str) or not experiment_id.strip():
            raise ValueError("experiment_id must be a non-empty string.")

        parameters = self.generate_parameters(
            random_seed=random_seed,
            **kwargs,
        )
        self.validator.validate_or_raise(parameters)

        generation_metadata = self.build_generation_metadata(
            random_seed=random_seed,
            extra=metadata,
        )

        record = self.parameter_repository.create(
            experiment_id=experiment_id,
            generation_method=self.GENERATION_METHOD,
            parameters=parameters,
            generation_metadata=generation_metadata,
            random_seed=random_seed,
        )

        self.logger.info(
            "Generated parameter set | ID=%s | EXPERIMENT=%s | METHOD=%s | SEED=%s",
            record["id"],
            experiment_id,
            self.GENERATION_METHOD,
            random_seed,
        )

        return record

    def generate_batch(
        self,
        experiment_id: str,
        count: int,
        base_seed: Optional[int] = None,
        **kwargs: Any,
    ) -> list[dict[str, Any]]:
        """
        Generate and persist `count` deterministic parameter sets for an experiment.
        """
        if isinstance(count, bool) or not isinstance(count, int) or count <= 0:
            raise ValueError("count must be a positive integer.")

        results: list[dict[str, Any]] = []
        for idx in range(count):
            item_seed = self._derive_seed(base_seed, idx)
            record = self.generate_and_persist(
                experiment_id=experiment_id,
                random_seed=item_seed,
                metadata={"batch_index": idx, "batch_size": count},
                **kwargs,
            )
            results.append(record)

        return results
