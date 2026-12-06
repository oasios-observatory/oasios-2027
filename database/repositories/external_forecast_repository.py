"""Repository for append-only external_forecasts and human-reviewed claim matching."""

from __future__ import annotations

import uuid
from typing import Any, Optional

from database.database import Database

VALID_MATCH_QUALITIES = frozenset({"exact", "close", "partial"})
_NON_HUMAN_MATCHERS = frozenset({"", "llm", "auto", "system", "unknown", "tbd", "none"})


class ExternalForecastGovernanceError(PermissionError):
    """Raised when attempting to ingest from an unreviewed or EXCLUDED source."""


class ExternalForecastValidationError(ValueError):
    """Raised when an external forecast or claim match violates validation rules."""


class ExternalForecastImmutabilityError(RuntimeError):
    """Raised when attempting to update or delete append-only external_forecasts."""


class ExternalForecastRepository:
    """SQLite repository for external_forecasts and external_forecast_matches."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def assert_source_collectable(self, source_id: str) -> dict[str, Any]:
        """Verify source_id exists, is not EXCLUDED, and has completed human governance review."""
        clean_id = str(source_id or "").strip().lower()
        row = self.database.fetchone(
            "SELECT * FROM source_registry WHERE source_id = ?", (clean_id,)
        )
        if row is None:
            raise ExternalForecastGovernanceError(
                f"Source {source_id!r} is not registered in source_registry."
            )
        entry = dict(row)
        if str(entry.get("access_class") or "").upper() == "EXCLUDED":
            raise ExternalForecastGovernanceError(
                f"Source {source_id!r} is EXCLUDED and cannot be collected."
            )
        if (
            int(entry.get("reviewed") or 0) != 1
            or not str(entry.get("review_date") or "").strip()
            or not str(entry.get("reviewer") or "").strip()
        ):
            raise ExternalForecastGovernanceError(
                f"Source {source_id!r} is unreviewed and cannot be collected."
            )
        return entry

    def ingest_external_forecast(
        self,
        *,
        source_id: str,
        question_text: str,
        probability: float,
        as_of: str,
        url: str,
        licence_note: str,
        matched_claim_id: Optional[str] = None,
        match_quality: Optional[str] = None,
        archetype: Optional[str] = None,
        parameter_name: Optional[str] = None,
        assessed_by: str = "external_forecast",
        forecast_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Persist an append-only external forecast after verifying source governance."""
        self.assert_source_collectable(source_id)

        clean_assessed = str(assessed_by or "").strip()
        if clean_assessed != "external_forecast":
            raise ExternalForecastValidationError(
                "External probabilities must have assessed_by='external_forecast' and are never treated as observed_outcome."
            )

        clean_q = str(question_text or "").strip()
        if len(clean_q) < 4:
            raise ExternalForecastValidationError("question_text is required.")

        if isinstance(probability, bool) or probability is None:
            raise ExternalForecastValidationError("probability must be in [0.0, 1.0].")
        prob = float(probability)
        if not (0.0 <= prob <= 1.0):
            raise ExternalForecastValidationError("probability must be in [0.0, 1.0].")

        clean_as_of = str(as_of or "").strip()
        if not clean_as_of:
            raise ExternalForecastValidationError("as_of timestamp/date is required.")
        clean_url = str(url or "").strip()
        if len(clean_url) < 4:
            raise ExternalForecastValidationError("url is required.")
        clean_lic = str(licence_note or "").strip()
        if not clean_lic:
            raise ExternalForecastValidationError("licence_note is required.")

        clean_claim = str(matched_claim_id).strip() if matched_claim_id else None
        clean_mq = str(match_quality).strip().lower() if match_quality else None
        if clean_claim is not None and clean_mq not in VALID_MATCH_QUALITIES:
            raise ExternalForecastValidationError(
                f"match_quality ({sorted(VALID_MATCH_QUALITIES)}) is required when linking to a claim."
            )
        if clean_mq is not None and clean_mq not in VALID_MATCH_QUALITIES:
            raise ExternalForecastValidationError(
                f"Invalid match_quality {match_quality!r}; expected {sorted(VALID_MATCH_QUALITIES)}."
            )

        fid = str(forecast_id or uuid.uuid4()).strip()
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO external_forecasts (
                    id, source_id, question_text, probability, as_of,
                    url, licence_note, matched_claim_id, match_quality,
                    archetype, parameter_name, assessed_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'external_forecast')
                """,
                (
                    fid,
                    str(source_id).strip().lower(),
                    clean_q,
                    prob,
                    clean_as_of,
                    clean_url,
                    clean_lic,
                    clean_claim,
                    clean_mq,
                    str(archetype).strip() if archetype else None,
                    str(parameter_name).strip() if parameter_name else None,
                ),
            )
        row = self.database.fetchone(
            "SELECT * FROM external_forecasts WHERE id = ?", (fid,)
        )
        assert row is not None
        return dict(row)

    def update_external_forecast(self, forecast_id: str, **kwargs: Any) -> None:
        """Forbidden: external_forecasts is append-only."""
        raise ExternalForecastImmutabilityError(
            "external_forecasts is append-only and cannot be updated."
        )

    def delete_external_forecast(self, forecast_id: str) -> None:
        """Forbidden: external_forecasts is append-only."""
        raise ExternalForecastImmutabilityError(
            "external_forecasts is append-only and cannot be deleted."
        )

    def link_to_claim(
        self,
        *,
        external_forecast_id: str,
        claim_id: str,
        match_quality: str,
        matched_by: str,
        notes: str = "",
    ) -> dict[str, Any]:
        """Manually link an external forecast to a registered claim with explicit match_quality."""
        clean_mq = str(match_quality or "").strip().lower()
        if clean_mq not in VALID_MATCH_QUALITIES:
            raise ExternalForecastValidationError(
                f"match_quality is required and must be one of {sorted(VALID_MATCH_QUALITIES)}."
            )
        clean_matcher = str(matched_by or "").strip()
        if clean_matcher.lower() in _NON_HUMAN_MATCHERS or len(clean_matcher) < 2:
            raise ExternalForecastValidationError(
                "A named human reviewer (matched_by) is required; auto-matching without review is forbidden."
            )
        ef = self.database.fetchone(
            "SELECT id FROM external_forecasts WHERE id = ?", (external_forecast_id,)
        )
        if ef is None:
            raise ExternalForecastValidationError(
                f"Unknown external_forecast_id: {external_forecast_id!r}"
            )
        cl = self.database.fetchone(
            "SELECT id FROM forecast_claims WHERE id = ?", (claim_id,)
        )
        if cl is None:
            raise ExternalForecastValidationError(f"Unknown claim_id: {claim_id!r}")

        mid = str(uuid.uuid4())
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO external_forecast_matches (
                    id, external_forecast_id, claim_id, match_quality, matched_by, notes
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    mid,
                    external_forecast_id,
                    claim_id,
                    clean_mq,
                    clean_matcher,
                    str(notes or "").strip(),
                ),
            )
        row = self.database.fetchone(
            "SELECT * FROM external_forecast_matches WHERE id = ?", (mid,)
        )
        assert row is not None
        return dict(row)

    def list_external_forecasts(
        self, *, source_id: Optional[str] = None
    ) -> list[dict[str, Any]]:
        if source_id:
            rows = self.database.fetchall(
                "SELECT * FROM external_forecasts WHERE source_id = ? ORDER BY retrieved_at DESC",
                (str(source_id).strip().lower(),),
            )
        else:
            rows = self.database.fetchall(
                "SELECT * FROM external_forecasts ORDER BY retrieved_at DESC"
            )
        return [dict(r) for r in rows]

    def get_matched_external_probabilities(self) -> dict[str, dict[str, Any]]:
        """Return latest matched external probability per claim_id (from matches or direct links)."""
        out: dict[str, dict[str, Any]] = {}
        direct_rows = self.database.fetchall(
            """
            SELECT id AS external_forecast_id, source_id, probability, as_of,
                   matched_claim_id AS claim_id, match_quality, licence_note, assessed_by
            FROM external_forecasts
            WHERE matched_claim_id IS NOT NULL
            ORDER BY as_of ASC, retrieved_at ASC
            """
        )
        for r in direct_rows:
            d = dict(r)
            out[str(d["claim_id"])] = d

        match_rows = self.database.fetchall(
            """
            SELECT m.claim_id, m.match_quality, m.matched_by, m.matched_at,
                   ef.id AS external_forecast_id, ef.source_id, ef.probability,
                   ef.as_of, ef.licence_note, ef.assessed_by
            FROM external_forecast_matches m
            JOIN external_forecasts ef ON ef.id = m.external_forecast_id
            ORDER BY m.matched_at ASC, ef.as_of ASC
            """
        )
        for r in match_rows:
            d = dict(r)
            out[str(d["claim_id"])] = d
        return out
