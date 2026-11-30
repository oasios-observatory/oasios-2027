"""
OASIOS — Provenance Manager
============================================================
Manages provenance metadata and generation lineage for scenarios.
"""

from __future__ import annotations

from typing import Any, Optional


class ProvenanceManager:
    """Constructs provenance metadata for scenario records."""

    @staticmethod
    def build_metadata(
        generator_class: str,
        generator_version: str = "0.1.0",
        random_seed: Optional[int] = None,
        extra: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Build standardized generation provenance dictionary."""
        metadata: dict[str, Any] = {
            "generator_class": generator_class,
            "generator_version": generator_version,
            "random_seed": random_seed,
        }
        if extra:
            metadata.update(extra)
        return metadata