"""Repository for immutable short-horizon forecast claims and append-only resolutions."""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from database.database import Database

VALID_DIRECTIONS = frozenset({">=", ">", "<=", "<", "==", "!="})
VALID_BASELINE_METHODS = frozenset({"base_rate", "naive_extrapolation", "last_value"})
VALID_EPISTEMIC_STATUSES = frozenset(
    {"imagined", "evidence_supported", "predicted", "resolved"}
)
VALID_ASSESSED_BY = frozenset(
    {"llm", "human_expert", "external_forecast", "observed_outcome"}
)
VALID_RESOLUTION_OUTCOMES = frozenset(
    {"occurred", "did_not_occur", "ambiguous", "unresolvable"}
)

_VAGUE_TOKENS = frozenset(
    {
        "",
        "tbd",
        "todo",
        "na",
        "n/a",
        "none",
        "unknown",
        "various",
        "general",
        "ai progress",
        "progress",
        "something",
    }
)


class ClaimValidationError(ValueError):
    """Raised when a forecast claim or resolution fails validation."""


class ClaimImmutabilityError(RuntimeError):
    """Raised when attempting to mutate or delete immutable claims or append-only resolutions."""


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _parse_iso_date(value: str) -> date:
    raw = str(value or "").strip()
    if not raw:
        raise ClaimValidationError("resolution_date is required.")
    try:
        return date.fromisoformat(raw[:10])
    except ValueError as exc:
        raise ClaimValidationError(
            f"Invalid resolution_date {raw!r}; expected YYYY-MM-DD."
        ) from exc


def compute_claim_content_hash(payload: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 hash over immutable claim fields."""
    canonical = {
        "title": str(payload.get("title") or "").strip(),
        "indicator": str(payload.get("indicator") or "").strip(),
        "threshold_value": float(payload["threshold_value"]),
        "threshold_unit": str(payload.get("threshold_unit") or "").strip(),
        "threshold_direction": str(payload.get("threshold_direction") or "").strip(),
        "resolution_date": str(payload.get("resolution_date") or "").strip()[:10],
        "resolution_source": str(payload.get("resolution_source") or "").strip(),
        "predicted_outcome": str(payload.get("predicted_outcome") or "").strip(),
        "predicted_probability": (
            float(payload["predicted_probability"])
            if payload.get("predicted_probability") is not None
            else None
        ),
        "baseline_method": str(payload.get("baseline_method") or "").strip(),
        "baseline_value": (
            float(payload["baseline_value"])
            if payload.get("baseline_value") is not None
            else None
        ),
        "scenario_id": payload.get("scenario_id"),
        "archetype": payload.get("archetype"),
        "assessed_by": str(payload.get("assessed_by") or "").strip(),
        "created_by": str(payload.get("created_by") or "").strip(),
    }
    encoded = json.dumps(
        canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def verify_claim_content_hash(claim: dict[str, Any]) -> bool:
    """Verify whether a claim row matches its stored SHA-256 content_hash."""
    try:
        expected = compute_claim_content_hash(claim)
    except (KeyError, TypeError, ValueError):
        return False
    return str(claim.get("content_hash") or "") == expected


class ClaimRepository:
    """SQLite repository for forecast_claims and append-only claim_resolutions."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def create_claim(
        self,
        *,
        title: str,
        indicator: str,
        threshold_value: float,
        threshold_unit: str,
        threshold_direction: str,
        resolution_date: str,
        resolution_source: str,
        predicted_outcome: str,
        baseline_method: str,
        baseline_value: Optional[float] = None,
        predicted_probability: Optional[float] = None,
        scenario_id: Optional[str] = None,
        archetype: Optional[str] = None,
        epistemic_status: str = "predicted",
        assessed_by: str = "human_expert",
        model_digest: Optional[str] = None,
        prompt_hash: Optional[str] = None,
        created_by: str = "human_researcher",
        as_of_date: Optional[date] = None,
    ) -> dict[str, Any]:
        """Validate and insert a new immutable forecast claim."""
        clean_title = str(title or "").strip()
        if len(clean_title) < 5 or clean_title.lower() in _VAGUE_TOKENS:
            raise ClaimValidationError("vague claim: title is missing or too short.")

        clean_indicator = str(indicator or "").strip()
        if len(clean_indicator) < 4 or clean_indicator.lower() in _VAGUE_TOKENS:
            raise ClaimValidationError(
                "indicator not measurable: provide a concrete, measurable indicator."
            )

        if isinstance(threshold_value, bool) or threshold_value is None:
            raise ClaimValidationError(
                "no threshold: numeric threshold_value is required."
            )
        try:
            num_threshold = float(threshold_value)
        except (TypeError, ValueError) as exc:
            raise ClaimValidationError(
                "no threshold: threshold_value must be numeric."
            ) from exc
        if not math.isfinite(num_threshold):
            raise ClaimValidationError("no threshold: threshold_value must be finite.")

        clean_unit = str(threshold_unit or "").strip()
        if not clean_unit or clean_unit.lower() in _VAGUE_TOKENS:
            raise ClaimValidationError("no threshold unit: threshold_unit is required.")

        clean_dir = str(threshold_direction or "").strip()
        if clean_dir not in VALID_DIRECTIONS:
            raise ClaimValidationError(
                f"invalid threshold direction {clean_dir!r}; expected one of {sorted(VALID_DIRECTIONS)}."
            )

        res_dt = _parse_iso_date(resolution_date)
        today = as_of_date or datetime.now(timezone.utc).date()
        if res_dt < today:
            raise ClaimValidationError(
                "date too close: resolution_date is in the past."
            )
        if res_dt < today + timedelta(days=7):
            raise ClaimValidationError(
                "date too close: resolution_date must be at least 7 days ahead."
            )

        clean_source = str(resolution_source or "").strip()
        if len(clean_source) < 4 or clean_source.lower() in _VAGUE_TOKENS:
            raise ClaimValidationError(
                "no resolution source: provide a URL or named dataset."
            )

        clean_outcome = str(predicted_outcome or "").strip()
        if not clean_outcome or clean_outcome.lower() in _VAGUE_TOKENS:
            raise ClaimValidationError("predicted_outcome is required.")

        prob: Optional[float] = None
        if predicted_probability is not None:
            prob = float(predicted_probability)
            if not (0.0 <= prob <= 1.0):
                raise ClaimValidationError(
                    "predicted_probability must be between 0.0 and 1.0."
                )

        clean_base_method = str(baseline_method or "").strip()
        if clean_base_method not in VALID_BASELINE_METHODS:
            raise ClaimValidationError(
                f"invalid baseline_method {clean_base_method!r}; expected one of {sorted(VALID_BASELINE_METHODS)}."
            )

        clean_ep = str(epistemic_status or "predicted").strip()
        if clean_ep not in VALID_EPISTEMIC_STATUSES:
            raise ClaimValidationError(f"invalid epistemic_status {clean_ep!r}.")

        clean_assessed_by = str(assessed_by or "human_expert").strip()
        if clean_assessed_by not in VALID_ASSESSED_BY:
            raise ClaimValidationError(f"invalid assessed_by {clean_assessed_by!r}.")
        if clean_assessed_by == "llm" and (
            not str(model_digest or "").strip() or not str(prompt_hash or "").strip()
        ):
            raise ClaimValidationError(
                "LLM-assessed claims require model_digest and prompt_hash."
            )

        clean_created_by = str(created_by or "").strip()
        if not clean_created_by:
            raise ClaimValidationError("created_by is required.")

        cid = str(uuid.uuid4())
        iso_res_date = res_dt.isoformat()
        payload = {
            "title": clean_title,
            "indicator": clean_indicator,
            "threshold_value": num_threshold,
            "threshold_unit": clean_unit,
            "threshold_direction": clean_dir,
            "resolution_date": iso_res_date,
            "resolution_source": clean_source,
            "predicted_outcome": clean_outcome,
            "predicted_probability": prob,
            "baseline_method": clean_base_method,
            "baseline_value": (
                float(baseline_value) if baseline_value is not None else None
            ),
            "scenario_id": scenario_id,
            "archetype": archetype,
            "assessed_by": clean_assessed_by,
            "created_by": clean_created_by,
        }
        content_hash = compute_claim_content_hash(payload)

        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO forecast_claims (
                    id, title, indicator, threshold_value, threshold_unit, threshold_direction,
                    resolution_date, resolution_source, predicted_outcome, predicted_probability,
                    baseline_method, baseline_value, scenario_id, archetype,
                    epistemic_status, assessed_by, model_digest, prompt_hash,
                    created_by, content_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cid,
                    clean_title,
                    clean_indicator,
                    num_threshold,
                    clean_unit,
                    clean_dir,
                    iso_res_date,
                    clean_source,
                    clean_outcome,
                    prob,
                    clean_base_method,
                    payload["baseline_value"],
                    scenario_id,
                    archetype,
                    clean_ep,
                    clean_assessed_by,
                    model_digest,
                    prompt_hash,
                    clean_created_by,
                    content_hash,
                ),
            )
        claim = self.get_claim(cid)
        assert claim is not None
        return claim

    def update_claim(self, claim_id: str, **kwargs: Any) -> None:
        """Forbidden: forecast_claims are immutable after creation."""
        raise ClaimImmutabilityError(
            "forecast_claims are immutable after creation and cannot be updated."
        )

    def delete_claim(self, claim_id: str) -> None:
        """Forbidden: forecast_claims cannot be deleted."""
        raise ClaimImmutabilityError(
            "forecast_claims are immutable and cannot be deleted."
        )

    def resolve_claim(
        self,
        *,
        claim_id: str,
        outcome: str,
        source_url: str,
        recorded_by: str,
        observed_value: Optional[float] = None,
        notes: Optional[str] = None,
        supersedes_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Append a resolution (or correction referencing supersedes_id) to claim_resolutions."""
        existing_claim = self.database.fetchone(
            "SELECT id FROM forecast_claims WHERE id = ?", (claim_id,)
        )
        if existing_claim is None:
            raise ClaimValidationError(f"Unknown claim_id: {claim_id!r}")

        clean_outcome = str(outcome or "").strip()
        if clean_outcome not in VALID_RESOLUTION_OUTCOMES:
            raise ClaimValidationError(
                f"invalid outcome {clean_outcome!r}; expected one of {sorted(VALID_RESOLUTION_OUTCOMES)}."
            )
        clean_url = str(source_url or "").strip()
        if len(clean_url) < 4 or clean_url.lower() in _VAGUE_TOKENS:
            raise ClaimValidationError("source_url is required to resolve a claim.")
        clean_by = str(recorded_by or "").strip()
        if not clean_by:
            raise ClaimValidationError("recorded_by is required.")

        if supersedes_id is not None:
            prev = self.database.fetchone(
                "SELECT id, claim_id FROM claim_resolutions WHERE id = ?",
                (supersedes_id,),
            )
            if prev is None or str(prev["claim_id"]) != str(claim_id):
                raise ClaimValidationError(
                    f"supersedes_id {supersedes_id!r} does not reference an existing resolution for claim {claim_id!r}."
                )

        rid = str(uuid.uuid4())
        obs_val = float(observed_value) if observed_value is not None else None
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO claim_resolutions (
                    id, claim_id, outcome, observed_value, resolved_at,
                    source_url, recorded_by, notes, supersedes_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid,
                    claim_id,
                    clean_outcome,
                    obs_val,
                    _utc_now_iso(),
                    clean_url,
                    clean_by,
                    notes,
                    supersedes_id,
                ),
            )
        row = self.database.fetchone(
            "SELECT * FROM claim_resolutions WHERE id = ?", (rid,)
        )
        return dict(row) if row else {"id": rid}

    def update_resolution(self, resolution_id: str, **kwargs: Any) -> None:
        """Forbidden: claim_resolutions is append-only."""
        raise ClaimImmutabilityError(
            "claim_resolutions is append-only; use resolve_claim(..., supersedes_id=...) for corrections."
        )

    def delete_resolution(self, resolution_id: str) -> None:
        """Forbidden: claim_resolutions is append-only."""
        raise ClaimImmutabilityError(
            "claim_resolutions is append-only; resolutions cannot be deleted."
        )

    def get_resolutions(self, claim_id: str) -> list[dict[str, Any]]:
        rows = self.database.fetchall(
            "SELECT * FROM claim_resolutions WHERE claim_id = ? ORDER BY resolved_at ASC, rowid ASC",
            (claim_id,),
        )
        return [dict(r) for r in rows]

    def _enrich_claim(
        self, row: dict[str, Any], *, as_of_date: Optional[date] = None
    ) -> dict[str, Any]:
        d = dict(row)
        resolutions = self.get_resolutions(str(d["id"]))
        latest_res = resolutions[-1] if resolutions else None
        today = as_of_date or datetime.now(timezone.utc).date()
        res_date = _parse_iso_date(str(d["resolution_date"]))
        if latest_res is not None:
            lifecycle = "resolved"
        elif res_date <= today:
            lifecycle = "due"
        else:
            lifecycle = "open"
        d["resolutions"] = resolutions
        d["latest_resolution"] = latest_res
        d["lifecycle_status"] = lifecycle
        d["integrity_ok"] = verify_claim_content_hash(d)
        return d

    def get_claim(
        self, claim_id: str, *, as_of_date: Optional[date] = None
    ) -> Optional[dict[str, Any]]:
        row = self.database.fetchone(
            "SELECT * FROM forecast_claims WHERE id = ?", (claim_id,)
        )
        if row is None:
            return None
        return self._enrich_claim(dict(row), as_of_date=as_of_date)

    def list_claims(
        self,
        *,
        status: str = "all",
        as_of_date: Optional[date] = None,
    ) -> list[dict[str, Any]]:
        rows = self.database.fetchall(
            "SELECT * FROM forecast_claims ORDER BY resolution_date ASC, created_at ASC"
        )
        enriched = [self._enrich_claim(dict(r), as_of_date=as_of_date) for r in rows]
        if status and status != "all":
            enriched = [c for c in enriched if c["lifecycle_status"] == status]
        return enriched

    def get_due_claims(
        self, *, as_of_date: Optional[date] = None
    ) -> list[dict[str, Any]]:
        return self.list_claims(status="due", as_of_date=as_of_date)

    def get_claim_counts(self, *, as_of_date: Optional[date] = None) -> dict[str, int]:
        claims = self.list_claims(status="all", as_of_date=as_of_date)
        return {
            "total": len(claims),
            "open": sum(1 for c in claims if c["lifecycle_status"] == "open"),
            "due": sum(1 for c in claims if c["lifecycle_status"] == "due"),
            "resolved": sum(1 for c in claims if c["lifecycle_status"] == "resolved"),
        }
