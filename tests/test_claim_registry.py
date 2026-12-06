"""Tests for the OASIOS Claim Registry and confirmatory evidence gates."""

from __future__ import annotations

from pathlib import Path

import pytest

from analysis.claim_registry import (
    ClaimValidationError,
    evaluate_claim_registry,
    load_claim_registry,
    validate_claim_confirmatory_gate,
)

ROOT = Path(__file__).resolve().parents[1]


def test_claim_registry_schema_and_fixture_audit():
    claims = load_claim_registry()
    assert len(claims) >= 5
    for c in claims:
        assert not str(c["status"]).startswith("confirmatory")

    fixture_db = ROOT / "data" / "fixture_oasios.db"
    report = evaluate_claim_registry(db_path=fixture_db)
    assert report["total_claims"] == len(claims)
    assert all(item["eligible_for_confirmatory"] is False for item in report["claims"])


def test_claim_confirmatory_gate_blocks_underpowered_or_unreviewed():
    premature_claim = {
        "claim_id": "CLM-TEST",
        "statement": "Test confirmatory claim.",
        "epistemic_category": "statistical_observation",
        "status": "confirmatory_supported",
        "min_pinned_scenarios_per_condition": 30,
        "requires_reviewed_signals": True,
    }
    with pytest.raises(ClaimValidationError):
        validate_claim_confirmatory_gate(
            premature_claim, pinned_scenarios=16, reviewed_signals=58
        )

    with pytest.raises(ClaimValidationError):
        validate_claim_confirmatory_gate(
            premature_claim, pinned_scenarios=30, reviewed_signals=0
        )

    # Passes when both pinned >= 30 and reviewed > 0
    reasons = validate_claim_confirmatory_gate(
        premature_claim, pinned_scenarios=30, reviewed_signals=10
    )
    assert reasons == []
