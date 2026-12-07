"""OASIOS — Source Access Registry & Governance Gate."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from signal_intelligence.connectors.base import ConnectorError

VALID_ACCESS_CLASSES: frozenset[str] = frozenset({"OPEN", "CONDITIONAL", "EXCLUDED"})
VALID_EVIDENCE_TYPES: frozenset[str] = frozenset(
    {
        "primary_data",
        "official_evaluation",
        "announcement",
        "commentary",
        "speculation",
        "repost",
    }
)

_DEFAULT_REGISTRY_PATH = (
    Path(__file__).resolve().parents[2] / "config" / "source_registry.json"
)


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
    terms_url: Optional[str] = None
    notes: Optional[str] = None
    reviewer: Optional[str] = None

    @classmethod
    def from_dict(cls, source_id: str, data: dict[str, Any]) -> "SourceRegistryEntry":
        access_class = str(data.get("access_class") or "EXCLUDED").upper()
        if access_class not in VALID_ACCESS_CLASSES:
            raise ValueError(f"Invalid access_class {access_class!r} for {source_id!r}")
        ev_type = str(data.get("evidence_type") or "commentary")
        if ev_type not in VALID_EVIDENCE_TYPES:
            ev_type = "commentary"
        raw_reviewer = data.get("reviewer")
        reviewer = (
            str(raw_reviewer).strip()
            if isinstance(raw_reviewer, str) and raw_reviewer.strip()
            else None
        )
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
            terms_url=data.get("terms_url"),
            notes=data.get("notes"),
            reviewer=reviewer,
        )


class SourceRegistry:
    """Loads source_registry.json and enforces access & review gates at startup."""

    def __init__(self, registry_path: Optional[Path] = None) -> None:
        self.registry_path = (
            Path(registry_path) if registry_path is not None else _DEFAULT_REGISTRY_PATH
        )
        self._entries: dict[str, SourceRegistryEntry] = {}
        self._load()

    def _load(self) -> None:
        if not self.registry_path.exists():
            return
        raw = json.loads(self.registry_path.read_text(encoding="utf-8"))
        sources = raw.get("sources") or {}
        for sid, payload in sources.items():
            if isinstance(payload, dict):
                self._entries[str(sid)] = SourceRegistryEntry.from_dict(
                    str(sid), payload
                )

    def get(self, source_id: str) -> Optional[SourceRegistryEntry]:
        return self._entries.get(str(source_id).strip().lower())

    def all_entries(self) -> dict[str, SourceRegistryEntry]:
        return dict(self._entries)

    def review_status_for(self, source_id: str) -> str:
        """Return 'reviewed', 'excluded', or 'unreviewed' for a source_id."""
        entry = self.get(source_id)
        if entry is None:
            return "unreviewed"
        if entry.access_class == "EXCLUDED":
            return "excluded"
        if (
            entry.reviewed
            and entry.review_date
            and entry.reviewer
            and entry.access_class in {"OPEN", "CONDITIONAL"}
        ):
            return "reviewed"
        return "unreviewed"

    def assert_allowed(
        self,
        source_id: str,
        *,
        allow_conditional_if_reviewed: bool = False,
        allow_unreviewed: bool = False,
    ) -> SourceRegistryEntry:
        """Verify source exists, is reviewed (unless allow_unreviewed=True), and is not EXCLUDED."""
        key = str(source_id).strip().lower()
        entry = self._entries.get(key)
        if entry is None:
            raise SourceAccessError(
                f"Source {source_id!r} is not registered in source_registry.json."
            )
        if entry.access_class == "EXCLUDED":
            raise SourceAccessError(
                f"Source {source_id!r} is EXCLUDED ({entry.license}) and cannot run."
            )
        has_valid_review = bool(entry.reviewed and entry.review_date and entry.reviewer)
        if not has_valid_review and not allow_unreviewed:
            raise SourceAccessError(
                f"Source {source_id!r} has not completed governance review (review_date or reviewer missing)."
            )
        if (
            entry.access_class == "CONDITIONAL"
            and not allow_conditional_if_reviewed
            and not allow_unreviewed
        ):
            raise SourceAccessError(
                f"Source {source_id!r} is CONDITIONAL ({entry.license}) and blocked by default."
            )
        if not entry.metadata_allowed:
            raise SourceAccessError(
                f"Source {source_id!r} does not permit metadata collection."
            )
        return entry

    def sync_to_database(self, database: Any) -> int:
        """Upsert all registry entries into the SQLite source_registry table."""
        count = 0
        for sid, entry in sorted(self._entries.items()):
            database.execute(
                """
                INSERT INTO source_registry (
                    source_id, display_name, access_class, reviewed, review_date,
                    reviewer, license, attribution, terms_url, metadata_allowed,
                    full_text_allowed, rate_limit_seconds, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET
                    display_name=excluded.display_name,
                    access_class=excluded.access_class,
                    reviewed=excluded.reviewed,
                    review_date=excluded.review_date,
                    reviewer=excluded.reviewer,
                    license=excluded.license,
                    attribution=excluded.attribution,
                    terms_url=excluded.terms_url,
                    metadata_allowed=excluded.metadata_allowed,
                    full_text_allowed=excluded.full_text_allowed,
                    rate_limit_seconds=excluded.rate_limit_seconds,
                    notes=excluded.notes
                """,
                (
                    sid,
                    entry.display_name,
                    entry.access_class,
                    1 if entry.reviewed else 0,
                    entry.review_date,
                    entry.reviewer,
                    entry.license,
                    entry.attribution,
                    entry.terms_url,
                    1 if entry.metadata_allowed else 0,
                    1 if entry.full_text_allowed else 0,
                    entry.rate_limit_seconds,
                    entry.notes,
                ),
            )
            count += 1
        return count


def audit_source_registry_warnings(
    registry_path: Path | str | None = None,
) -> list[dict[str, str]]:
    """
    Flag registry inconsistencies without mutating reviewed flags:
      - reviewed source with missing/empty terms_url
      - access_class == 'OPEN' with license == 'Conditional-Terms-Review'
    """
    reg = SourceRegistry(registry_path=Path(registry_path) if registry_path else None)
    warnings: list[dict[str, str]] = []
    for entry in sorted(reg.all_entries().values(), key=lambda e: e.source_id):
        if entry.reviewed and not str(entry.terms_url or "").strip():
            warnings.append(
                {
                    "source_id": entry.source_id,
                    "code": "REVIEWED_MISSING_TERMS_URL",
                    "message": f"Reviewed source {entry.source_id!r} has no terms_url.",
                }
            )
        if (
            entry.access_class == "OPEN"
            and str(entry.license or "").strip() == "Conditional-Terms-Review"
        ):
            warnings.append(
                {
                    "source_id": entry.source_id,
                    "code": "OPEN_CONDITIONAL_LICENSE",
                    "message": (
                        f"Source {entry.source_id!r} has access_class='OPEN' "
                        "but license='Conditional-Terms-Review'."
                    ),
                }
            )
    return warnings
