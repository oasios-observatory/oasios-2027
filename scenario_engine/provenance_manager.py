"""
OASIOS — Provenance Manager
============================================================
Manages provenance metadata and generation lineage for scenarios.
"""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path
from typing import Any, Optional


class ProvenanceManager:
    """Constructs provenance metadata and propagates signal lineage."""

    def __init__(
        self,
        signal_repository: Any = None,
        parameter_repository: Any = None,
        scenario_repository: Any = None,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        self.signal_repository = (
            signal_repository
            if signal_repository is not None
            else kwargs.get("signal_repository", args[0] if len(args) >= 1 else None)
        )
        self.parameter_repository = (
            parameter_repository
            if parameter_repository is not None
            else kwargs.get("parameter_repository", args[1] if len(args) >= 2 else None)
        )
        self.scenario_repository = (
            scenario_repository
            if scenario_repository is not None
            else kwargs.get("scenario_repository", args[2] if len(args) >= 3 else None)
        )
        self.default_generator_class: Optional[str] = kwargs.get("generator_class")
        self.default_generator_version: str = kwargs.get("generator_version", "0.1.0")
        self.default_random_seed: Optional[int] = kwargs.get("random_seed")

    @staticmethod
    def hash_text(text: str) -> str:
        """Return SHA-256 hex digest of a rendered prompt or artifact."""
        return hashlib.sha256(str(text).encode("utf-8")).hexdigest()

    @staticmethod
    def get_git_commit(repo_root: Optional[Path] = None) -> Optional[str]:
        """Return the current short git commit SHA, or None if unavailable."""
        cwd = str(repo_root or Path(__file__).resolve().parent.parent)
        try:
            res = subprocess.run(
                ["git", "rev-parse", "--short", "HEAD"],
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
            sha = (res.stdout or "").strip()
            return sha if res.returncode == 0 and sha else None
        except Exception:
            return None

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

    def create_metadata(
        self,
        generator_class: Optional[str] = None,
        generator_version: Optional[str] = None,
        random_seed: Optional[int] = None,
        extra: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Instance wrapper around build_metadata using optional instance defaults."""
        return self.build_metadata(
            generator_class=generator_class
            or self.default_generator_class
            or "ScenarioGenerator",
            generator_version=generator_version or self.default_generator_version,
            random_seed=(
                random_seed if random_seed is not None else self.default_random_seed
            ),
            extra=extra,
        )

    def _get_parameter_signal_links(
        self, parameter_set_id: str
    ) -> list[dict[str, Any]]:
        """Retrieve linked signal records for a parameter set if repository supports it."""
        param_repo = self.parameter_repository
        if param_repo is not None:
            for attr in ("get_signals", "get_parameter_signals", "list_signals"):
                fn = getattr(param_repo, attr, None)
                if callable(fn):
                    rows = fn(parameter_set_id)
                    if isinstance(rows, list):
                        return [r if isinstance(r, dict) else dict(r) for r in rows]

            db = getattr(param_repo, "db", None) or getattr(
                param_repo, "database", None
            )
            if db is not None and hasattr(db, "fetchall"):
                rows = db.fetchall(
                    """
                    SELECT signal_id, influence_weight, influence_description
                    FROM parameter_set_signals
                    WHERE parameter_set_id = ?
                    """,
                    (parameter_set_id,),
                )
                return [dict(r) for r in rows]
        return []

    def propagate_from_parameter_set(
        self,
        parameter_set_id: str,
        scenario_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Verify/propagate provenance from a persisted parameter set (and optional scenario)."""
        signal_links = self._get_parameter_signal_links(parameter_set_id)
        linked_count = 0

        if scenario_id and self.scenario_repository is not None:
            scen_repo = self.scenario_repository
            if hasattr(scen_repo, "link_signals_from_parameter_set"):
                scen_repo.link_signals_from_parameter_set(scenario_id, parameter_set_id)
                linked_count = len(signal_links)
            else:
                for link in signal_links:
                    sig_id = link.get("signal_id")
                    if not sig_id:
                        continue
                    for method_name in ("add_signal", "link_signal"):
                        fn = getattr(scen_repo, method_name, None)
                        if callable(fn):
                            fn(
                                scenario_id,
                                sig_id,
                                influence_weight=link.get("influence_weight"),
                                influence_description=link.get("influence_description"),
                            )
                            linked_count += 1
                            break

        return {
            "parameter_set_id": parameter_set_id,
            "scenario_id": scenario_id,
            "parameter_signal_count": len(signal_links),
            "propagated_signal_count": linked_count,
            "signals": signal_links,
        }
