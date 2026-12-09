"""Import OASIOS EvidenceParameterGenerator deltas & overrides into causal_hypotheses (dry-run by default)."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.database import Database
from database.repositories.hypothesis_repository import HypothesisRepository
from parameter_engine.evidence_generator import (
    _ALIGNMENT_DELTAS,
    _CAPABILITY_DELTAS,
    _COMPUTE_DELTAS,
    _ECONOMIC_DELTAS,
    _GEOPOLITICS_DELTAS,
    _GOVERNANCE_DELTAS,
)

_CANONICAL_DOMAIN_DELTAS: tuple[tuple[str, dict[tuple[str, str], float]], ...] = (
    ("alignment_and_safety", _ALIGNMENT_DELTAS),
    ("compute_and_hardware", _COMPUTE_DELTAS),
    ("governance_and_policy", _GOVERNANCE_DELTAS),
    ("geopolitics_and_security", _GEOPOLITICS_DELTAS),
    ("economic_and_labor", _ECONOMIC_DELTAS),
    ("ai_capability", _CAPABILITY_DELTAS),
)

_CATEGORICAL_OVERRIDES: tuple[tuple[str, str, str, str], ...] = (
    ("ai_capability", "ai_capability_progression", "pace", "rapid"),
    (
        "compute_and_hardware",
        "technological_development",
        "compute_scaling",
        "exponential",
    ),
    (
        "governance_policy",
        "governance_regime",
        "regulatory_model",
        "international_treaty",
    ),
    (
        "governance_policy",
        "governance_regime",
        "international_coordination",
        "global_consensus",
    ),
    (
        "alignment_safety",
        "alignment_and_control",
        "corrigibility",
        "verified_corrigible",
    ),
    ("geopolitics_and_security", "geopolitical_competition", "polarity", "bipolar"),
    (
        "economic_labor",
        "technological_concentration",
        "market_structure",
        "competitive_ecosystem",
    ),
)


def extract_influence_model_assumptions() -> list[dict[str, Any]]:
    """Return the exact list of numeric deltas and categorical overrides from EvidenceParameterGenerator."""
    items: list[dict[str, Any]] = []
    for domain, delta_map in _CANONICAL_DOMAIN_DELTAS:
        for (section, field_name), delta in delta_map.items():
            param_path = f"{section}.{field_name}"
            direction = (
                "increases" if delta > 0 else ("decreases" if delta < 0 else "shifts")
            )
            items.append(
                {
                    "hypothesis_key": f"inf_delta_{domain}_{section}_{field_name}",
                    "title": f"Signal '{domain}' {direction} {param_path} (delta={delta:+.2f})",
                    "cause_type": "signal_category",
                    "cause_ref": domain,
                    "effect_type": "parameter",
                    "effect_ref": param_path,
                    "direction": direction,
                    "linked_ref": f"{domain}:{param_path}",
                    "note": f"Numeric delta {delta:+.4f} from parameter_engine/evidence_generator.py",
                }
            )
    for domain, section, field_name, target_val in _CATEGORICAL_OVERRIDES:
        param_path = f"{section}.{field_name}"
        items.append(
            {
                "hypothesis_key": f"inf_override_{domain}_{section}_{field_name}",
                "title": f"Dominant '{domain}' shifts {param_path} to '{target_val}'",
                "cause_type": "signal_category",
                "cause_ref": domain,
                "effect_type": "parameter",
                "effect_ref": param_path,
                "direction": "shifts",
                "linked_ref": f"{domain}:{param_path}={target_val}",
                "note": f"Categorical override '{target_val}' from parameter_engine/evidence_generator.py",
            }
        )
    return items


def import_influence_hypotheses(
    db_path: str | Path = Path("data/oasios.db"),
    *,
    apply: bool = False,
) -> dict[str, Any]:
    """Import influence-model deltas & overrides as proposed unreviewed hypotheses (dry-run by default)."""
    db_file = Path(db_path)
    assumptions = extract_influence_model_assumptions()

    db = Database(db_file)
    db.migrate()
    try:
        repo = HypothesisRepository(db)
        existing_keys = {
            str(h["hypothesis_key"]) for h in repo.list_hypotheses(latest_only=True)
        }
        pending = [a for a in assumptions if a["hypothesis_key"] not in existing_keys]
    finally:
        db.close()

    backup_path: str | None = None
    inserted = 0
    if apply and pending:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        bak = db_file.with_name(f"{db_file.name}.bak-{ts}")
        shutil.copy2(db_file, bak)
        backup_path = str(bak)

        db_w = Database(db_file)
        try:
            repo_w = HypothesisRepository(db_w)
            for item in pending:
                created = repo_w.create_hypothesis(
                    hypothesis_key=item["hypothesis_key"],
                    title=item["title"],
                    cause_type=item["cause_type"],
                    cause_ref=item["cause_ref"],
                    effect_type=item["effect_type"],
                    effect_ref=item["effect_ref"],
                    direction=item["direction"],
                    evidence_basis="assumption",
                    author="unreviewed_import",
                    status="proposed",
                    mechanism="",
                    rationale="",
                )
                repo_w.add_link(
                    hypothesis_id=str(created["id"]),
                    linked_type="influence_delta",
                    linked_ref=item["linked_ref"],
                    note=item["note"],
                )
                inserted += 1
        finally:
            db_w.close()

    return {
        "dry_run": not apply,
        "db_path": str(db_file),
        "backup_path": backup_path,
        "total_assumptions": len(assumptions),
        "already_present": len(assumptions) - len(pending),
        "to_insert": len(pending),
        "inserted": inserted,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Import influence-model deltas into causal_hypotheses."
    )
    parser.add_argument(
        "--db-path", default="data/oasios.db", help="Path to SQLite database."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Preview counts only (default).",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        default=False,
        help="Apply inserts after backing up DB.",
    )
    args = parser.parse_args(argv)
    res = import_influence_hypotheses(args.db_path, apply=bool(args.apply))
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
