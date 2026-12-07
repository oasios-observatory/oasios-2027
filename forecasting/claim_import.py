"""CSV and YAML batch import with dry-run preview and per-row validation for claims."""

from __future__ import annotations

import csv
import io
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from database.repositories.claim_repository import (
    VALID_ASSESSED_BY,
    VALID_BASELINE_METHODS,
    VALID_DIRECTIONS,
    ClaimRepository,
    ClaimValidationError,
    _VAGUE_TOKENS,
)


def _parse_simple_yaml_claims(text: str) -> list[dict[str, Any]]:
    """Minimal stdlib fallback parser for flat YAML claim lists when PyYAML is not installed."""
    items: list[dict[str, Any]] = []
    current: Optional[dict[str, Any]] = None
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        stripped = line.lstrip()
        if stripped == "claims:":
            continue
        if stripped.startswith("- "):
            if current is not None:
                items.append(current)
            current = {}
            rest = stripped[2:].strip()
            if ":" in rest:
                k, v = rest.split(":", 1)
                current[k.strip()] = v.strip().strip("'\"")
        elif ":" in stripped and current is not None:
            k, v = stripped.split(":", 1)
            val = v.strip().strip("'\"")
            current[k.strip()] = None if val in {"null", "~", ""} else val
    if current is not None:
        items.append(current)
    return items


def parse_claims_upload(content: bytes | str, filename: str) -> list[dict[str, Any]]:
    """Parse uploaded CSV or YAML bytes/text into a list of raw claim row dicts."""
    text = (
        content.decode("utf-8", errors="replace")
        if isinstance(content, (bytes, bytearray))
        else str(content)
    )
    suffix = Path(filename or "").suffix.lower()
    if suffix in {".yaml", ".yml"}:
        try:
            import yaml  # type: ignore

            loaded = yaml.safe_load(text)
        except ImportError:
            return _parse_simple_yaml_claims(text)
        if loaded is None:
            return []
        if isinstance(loaded, dict) and isinstance(loaded.get("claims"), list):
            return [dict(r) for r in loaded["claims"] if isinstance(r, dict)]
        if isinstance(loaded, list):
            return [dict(r) for r in loaded if isinstance(r, dict)]
        raise ValueError(
            "YAML claims file must contain a list of claim objects or a 'claims' list."
        )
    if suffix == ".csv":
        reader = csv.DictReader(io.StringIO(text))
        return [dict(r) for r in reader]
    raise ValueError(
        f"Unsupported file type {suffix!r}; expected .csv, .yaml, or .yml."
    )


def _is_vague(value: Any, *, min_len: int = 1) -> bool:
    s = str(value or "").strip()
    return len(s) < min_len or s.lower() in _VAGUE_TOKENS


def validate_claim_import_row(
    row: dict[str, Any],
    *,
    acting_person: Optional[str] = None,
    as_of_date: Optional[date] = None,
) -> tuple[Optional[dict[str, Any]], list[str]]:
    """Validate one claim import row and return (normalized_kwargs, error_messages)."""
    errors: list[str] = []

    title = str(row.get("title") or "").strip()
    if _is_vague(title, min_len=5):
        errors.append("vague claim: title is missing or too short (min 5 chars).")

    indicator = str(row.get("indicator") or "").strip()
    if _is_vague(indicator, min_len=4):
        errors.append(
            "indicator not measurable: provide a concrete, measurable indicator."
        )

    raw_thresh = row.get("threshold_value")
    num_threshold: Optional[float] = None
    if (
        raw_thresh is None
        or str(raw_thresh).strip() == ""
        or isinstance(raw_thresh, bool)
    ):
        errors.append("no threshold: numeric threshold_value is required.")
    else:
        try:
            num_threshold = float(raw_thresh)
            if not math.isfinite(num_threshold):
                errors.append("no threshold: threshold_value must be finite.")
                num_threshold = None
        except (TypeError, ValueError):
            errors.append("no threshold: threshold_value must be numeric.")

    threshold_unit = str(row.get("threshold_unit") or "").strip()
    if _is_vague(threshold_unit, min_len=1):
        errors.append("no threshold unit: threshold_unit is required.")

    threshold_direction = str(row.get("threshold_direction") or "").strip()
    if threshold_direction not in VALID_DIRECTIONS:
        errors.append(
            f"invalid threshold_direction {threshold_direction!r}; expected one of {sorted(VALID_DIRECTIONS)}."
        )

    raw_date = str(row.get("resolution_date") or "").strip()
    iso_date: Optional[str] = None
    if not raw_date:
        errors.append("resolution_date is required (YYYY-MM-DD).")
    else:
        try:
            res_dt = date.fromisoformat(raw_date[:10])
            today = as_of_date or datetime.now(timezone.utc).date()
            if res_dt < today:
                errors.append("date too close: resolution_date is in the past.")
            elif res_dt < today + timedelta(days=7):
                errors.append(
                    "date too close: resolution_date must be at least 7 days ahead."
                )
            else:
                iso_date = res_dt.isoformat()
        except ValueError:
            errors.append(f"invalid resolution_date {raw_date!r}; expected YYYY-MM-DD.")

    resolution_source = str(row.get("resolution_source") or "").strip()
    if _is_vague(resolution_source, min_len=4):
        errors.append("no resolution source: provide a URL or named dataset.")

    predicted_outcome = str(row.get("predicted_outcome") or "").strip()
    if _is_vague(predicted_outcome, min_len=1):
        errors.append("predicted_outcome is required.")

    raw_prob = row.get("predicted_probability")
    prob: Optional[float] = None
    if raw_prob is not None and str(raw_prob).strip() != "":
        try:
            prob = float(raw_prob)
            if not math.isfinite(prob) or not (0.0 <= prob <= 1.0):
                errors.append("predicted_probability must be between 0.0 and 1.0.")
                prob = None
        except (TypeError, ValueError):
            errors.append("predicted_probability must be numeric.")

    baseline_method = str(row.get("baseline_method") or "").strip()
    if baseline_method not in VALID_BASELINE_METHODS:
        errors.append(
            f"invalid baseline_method {baseline_method!r}; expected one of {sorted(VALID_BASELINE_METHODS)}."
        )

    raw_base_val = row.get("baseline_value")
    base_val: Optional[float] = None
    if (
        raw_base_val is None
        or str(raw_base_val).strip() == ""
        or isinstance(raw_base_val, bool)
    ):
        errors.append("baseline_value is required and must be numeric.")
    else:
        try:
            base_val = float(raw_base_val)
            if not math.isfinite(base_val):
                errors.append("baseline_value must be finite.")
                base_val = None
        except (TypeError, ValueError):
            errors.append("baseline_value must be numeric.")

    assessed_by = str(row.get("assessed_by") or "").strip()
    if assessed_by not in VALID_ASSESSED_BY:
        errors.append(
            f"invalid assessed_by {assessed_by!r}; expected one of {sorted(VALID_ASSESSED_BY)}."
        )

    model_digest = str(row.get("model_digest") or "").strip() or None
    prompt_hash = str(row.get("prompt_hash") or "").strip() or None
    if assessed_by == "llm" and (not model_digest or not prompt_hash):
        errors.append("LLM-assessed claims require model_digest and prompt_hash.")

    created_by = str(row.get("created_by") or acting_person or "").strip()
    if not created_by:
        errors.append("created_by (acting person) is required.")

    if errors:
        return None, errors

    assert num_threshold is not None and iso_date is not None and base_val is not None
    normalized = {
        "title": title,
        "indicator": indicator,
        "threshold_value": num_threshold,
        "threshold_unit": threshold_unit,
        "threshold_direction": threshold_direction,
        "resolution_date": iso_date,
        "resolution_source": resolution_source,
        "predicted_outcome": predicted_outcome,
        "predicted_probability": prob,
        "baseline_method": baseline_method,
        "baseline_value": base_val,
        "scenario_id": str(row.get("scenario_id") or "").strip() or None,
        "archetype": str(row.get("archetype") or "").strip() or None,
        "assessed_by": assessed_by,
        "model_digest": model_digest,
        "prompt_hash": prompt_hash,
        "created_by": created_by,
        "as_of_date": as_of_date,
    }
    return normalized, []


def import_claims_records(
    claim_repo: ClaimRepository,
    rows: list[dict[str, Any]],
    *,
    acting_person: str,
    dry_run: bool = True,
    as_of_date: Optional[date] = None,
) -> dict[str, Any]:
    """Validate and optionally persist a batch of claim rows via ClaimRepository."""
    clean_actor = str(acting_person or "").strip()
    if not dry_run and not clean_actor:
        raise ClaimValidationError("Acting person's name is required to import claims.")

    row_results: list[dict[str, Any]] = []
    created_claims: list[dict[str, Any]] = []
    valid_count = 0
    invalid_count = 0

    for idx, raw in enumerate(rows, start=1):
        normalized, errors = validate_claim_import_row(
            raw,
            acting_person=(
                clean_actor or ("preview_pending_actor" if dry_run else None)
            ),
            as_of_date=as_of_date,
        )
        if errors or normalized is None:
            invalid_count += 1
            row_results.append(
                {
                    "row_number": idx,
                    "title": str(raw.get("title") or "").strip(),
                    "valid": False,
                    "errors": errors,
                    "status": "invalid",
                    "claim_id": None,
                }
            )
            continue

        valid_count += 1
        if dry_run:
            row_results.append(
                {
                    "row_number": idx,
                    "title": normalized["title"],
                    "valid": True,
                    "errors": [],
                    "status": "valid (dry-run)",
                    "claim_id": None,
                }
            )
        else:
            try:
                created = claim_repo.create_claim(**normalized)
                created_claims.append(created)
                row_results.append(
                    {
                        "row_number": idx,
                        "title": normalized["title"],
                        "valid": True,
                        "errors": [],
                        "status": "created",
                        "claim_id": str(created["id"]),
                    }
                )
            except Exception as exc:
                invalid_count += 1
                valid_count -= 1
                row_results.append(
                    {
                        "row_number": idx,
                        "title": normalized["title"],
                        "valid": False,
                        "errors": [str(exc)],
                        "status": "rejected",
                        "claim_id": None,
                    }
                )

    return {
        "dry_run": dry_run,
        "total_rows": len(rows),
        "valid_count": valid_count,
        "invalid_count": invalid_count,
        "created_count": len(created_claims),
        "row_results": row_results,
        "created_claims": created_claims,
    }
