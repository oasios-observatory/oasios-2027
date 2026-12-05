"""OASIOS — Source Access Registry & Governance Gate."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from signal_intelligence.connectors.base import ConnectorError

VALID_ACCESS_CLASSES: frozenset[str] = frozenset({"OPEN", "CONDITIONAL", "EXCLUDED"})
VALID_EVIDENCE_TYPES: frozenset[str] = frozenset({
    "primary_data",
    "official_evaluation",
    "announcement",
    "commentary",
    "speculation",
    "repost",
})

_DEFAULT_REGISTRY_PATH = Path(__file__).resolve().parents[2] / "config" / "source_registry.json"


class SourceAccessError(ConnectorError):
    """Raised when an unreviewed, conditional, or excluded source is invoked."""


@dataclass(frozen=True)
class SourceRegistryEntry:
    """Governance metadata for one external signal source."""

    source_id: str
    display_name: str
    wave: int
    access_class: str
    reviewed: bool
    review_date: Optional[str]
    license: str
    attribution: str
    metadata_allowed: bool
    full_text_allowed: bool
    evidence_type: str
    credibility_score: float
    rate_limit_seconds: float = 1.0

    @classmethod
    def from_dict(cls, source_id: str, data: dict[str, Any]) -> "SourceRegistryEntry":
        access_class = str(data.get("access_class") or "EXCLUDED").upper()
        if access_class not in VALID_ACCESS_CLASSES:
            raise ValueError(f"Invalid access_class {access_class!r} for {source_id!r}")
        ev_type = str(data.get("evidence_type") or "commentary")
        if ev_type not in VALID_EVIDENCE_TYPES:
            ev_type = "commentary"
        return cls(
            source_id=source_id,
            display_name=str(data.get("display_name") or source_id),
            wave=int(data.get("wave", 0)),
            access_class=access_class,
            reviewed=bool(data.get("reviewed", False)),
            review_date=data.get("review_date"),
            license=str(data.get("license") or "Unknown"),
            attribution=str(data.get("attribution") or source_id),
            metadata_allowed=bool(data.get("metadata_allowed", False)),
            full_text_allowed=bool(data.get("full_text_allowed", False)),
            evidence_type=ev_type,
            credibility_score=float(data.get("credibility_score", 0.70)),
            rate_limit_seconds=float(data.get("rate_limit_seconds", 1.0)),
        )


class SourceRegistry:
    """Loads source_registry.json and enforces access & review gates at startup."""

    def __init__(self, registry_path: Optional[Path] = None) -> None:
        self.registry_path = Path(registry_path) if registry_path is not None else _DEFAULT_REGISTRY_PATH
        self._entries: dict[str, SourceRegistryEntry] = {}
        self._load()

    def _load(self) -> None:
        if not self.registry_path.exists():
            return
        raw = json.loads(self.registry_path.read_text(encoding="utf-8"))
        sources = raw.get("sources") or {}
        for sid, payload in sources.items():
            if isinstance(payload, dict):
                self._entries[str(sid)] = SourceRegistryEntry.from_dict(str(sid), payload)

    def get(self, source_id: str) -> Optional[SourceRegistryEntry]:
        return self._entries.get(str(source_id).strip().lower())

    def all_entries(self) -> dict[str, SourceRegistryEntry]:
        return dict(self._entries)

    def assert_allowed(
        self,
        source_id: str,
        *,
        allow_conditional_if_reviewed: bool = False,
    ) -> SourceRegistryEntry:
        """Verify source exists, is reviewed, and has permitted access_class."""
        key = str(source_id).strip().lower()
        entry = self._entries.get(key)
        if entry is None:
            raise SourceAccessError(f"Source {source_id!r} is not registered in source_registry.json.")
        if entry.access_class == "EXCLUDED":
            raise SourceAccessError(
                f"Source {source_id!r} is EXCLUDED ({entry.license}) and cannot run."
            )
        if not entry.reviewed or not entry.review_date:
            raise SourceAccessError(
                f"Source {source_id!r} has not completed governance review (review_date missing)."
            )
        if entry.access_class == "CONDITIONAL" and not allow_conditional_if_reviewed:
            raise SourceAccessError(
                f"Source {source_id!r} is CONDITIONAL ({entry.license}) and blocked by default."
            )
        if not entry.metadata_allowed:
            raise SourceAccessError(
                f"Source {source_id!r} does not permit metadata collection."
            )
        return entry
