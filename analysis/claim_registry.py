"""OASIOS — Epistemic Claim Registry & Confirmatory Gate Auditor."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.model_filter import partition_scenarios_by_model
from database.database import Database
from database.repositories.scenario_repository import ScenarioRepository
from database.repositories.signal_repository import SignalRepository

VALID_EPISTEMIC_CATEGORIES: frozenset[str] = frozenset(
    {
        "model_generated_speculation",
        "evidence_supported_interpretation",
        "statistical_observation",
        "researcher_assumption",
    }
)

VALID_CLAIM_STATUSES: frozenset[str] = frozenset(
    {
        "untested",
        "exploratory",
        "confirmatory_supported",
        "confirmatory_refuted",
        "retired",
    }
)

_DEFAULT_CLAIM_REGISTRY_PATH = ROOT / "config" / "claim_registry.json"


class ClaimValidationError(ValueError):
    """Raised when a claim violates epistemic taxonomy or confirmatory evidence gates."""


def load_claim_registry(registry_path: Optional[Path] = None) -> list[dict[str, Any]]:
    """Load and validate structural invariants of config/claim_registry.json."""
    path = (
        Path(registry_path)
        if registry_path is not None
        else _DEFAULT_CLAIM_REGISTRY_PATH
    )
    if not path.exists():
        raise FileNotFoundError(f"Claim registry not found: {path}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    claims = raw.get("claims")
    if not isinstance(claims, list):
        raise ClaimValidationError("Claim registry must contain a 'claims' list.")

    seen_ids: set[str] = set()
    validated: list[dict[str, Any]] = []
    for item in claims:
        if not isinstance(item, dict):
            raise ClaimValidationError("Each claim entry must be a JSON object.")
        cid = str(item.get("claim_id") or "").strip()
        if not cid or cid in seen_ids:
            raise ClaimValidationError(f"Duplicate or empty claim_id: {cid!r}")
        seen_ids.add(cid)

        ep_cat = str(item.get("epistemic_category") or "").strip()
        if ep_cat not in VALID_EPISTEMIC_CATEGORIES:
            raise ClaimValidationError(
                f"Claim {cid}: invalid epistemic_category {ep_cat!r}. Allowed: {sorted(VALID_EPISTEMIC_CATEGORIES)}"
            )
        status = str(item.get("status") or "").strip()
        if status not in VALID_CLAIM_STATUSES:
            raise ClaimValidationError(
                f"Claim {cid}: invalid status {status!r}. Allowed: {sorted(VALID_CLAIM_STATUSES)}"
            )
        if not str(item.get("statement") or "").strip():
            raise ClaimValidationError(f"Claim {cid}: statement must be non-empty.")
        validated.append(dict(item))
    return validated


def validate_claim_confirmatory_gate(
    claim: dict[str, Any],
    *,
    pinned_scenarios: int,
    reviewed_signals: int,
) -> list[str]:
    """Return blocking reasons for confirmatory status; raise if a claim asserts confirmatory prematurely."""
    reasons: list[str] = []
    min_n = int(claim.get("min_pinned_scenarios_per_condition") or 30)
    if pinned_scenarios < min_n:
        reasons.append(f"pinned_scenarios={pinned_scenarios} < required {min_n}")
    if bool(claim.get("requires_reviewed_signals", True)) and reviewed_signals <= 0:
        reasons.append("reviewed_signals=0 (no human-reviewed signals)")

    status = str(claim.get("status") or "")
    if status.startswith("confirmatory") and reasons:
        raise ClaimValidationError(
            f"Claim {claim.get('claim_id')!r} cannot be {status!r}: {'; '.join(reasons)}"
        )
    return reasons


def evaluate_claim_registry(
    db_path: Path = Path("data/oasios.db"),
    *,
    registry_path: Optional[Path] = None,
    target_model: str = "Gemma3:4b",
) -> dict[str, Any]:
    """Audit all registered claims against live database scenario/signal governance state."""
    claims = load_claim_registry(registry_path)
    db = Database(db_path)
    db.initialize()
    try:
        scenarios = ScenarioRepository(db).get_all(include_excluded=False)
        all_signals = SignalRepository(db).get_all(
            include_excluded=False, reviewed_only=False
        )
        rev_signals = SignalRepository(db).get_all(
            include_excluded=False, reviewed_only=True
        )
    finally:
        db.close()

    model_parts = partition_scenarios_by_model(scenarios, target_model=target_model)
    pinned_n = len(model_parts["pinned_target"])
    unpinned_n = len(model_parts["unpinned_target_latest"])

    evaluated: list[dict[str, Any]] = []
    for c in claims:
        reasons = validate_claim_confirmatory_gate(
            c,
            pinned_scenarios=pinned_n,
            reviewed_signals=len(rev_signals),
        )
        evaluated.append(
            {
                "claim_id": c["claim_id"],
                "epistemic_category": c["epistemic_category"],
                "status": c["status"],
                "hypothesis_ref": c.get("hypothesis_ref"),
                "eligible_for_confirmatory": len(reasons) == 0,
                "blocking_reasons": reasons,
                "reviewed_by": c.get("reviewed_by"),
            }
        )

    return {
        "db_path": str(db_path),
        "target_model": target_model,
        "pinned_target_scenarios": pinned_n,
        "unpinned_latest_scenarios": unpinned_n,
        "total_active_signals": len(all_signals),
        "reviewed_signals": len(rev_signals),
        "total_claims": len(evaluated),
        "claims": evaluated,
    }


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit OASIOS Claim Registry against SQLite state."
    )
    parser.add_argument("--db", type=Path, default=Path("data/oasios.db"))
    parser.add_argument("--registry", type=Path, default=None)
    parser.add_argument("--model", default="Gemma3:4b")
    args = parser.parse_args(argv)
    report = evaluate_claim_registry(
        args.db, registry_path=args.registry, target_model=args.model
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
