"""Invariant enforcement tests for AGENTS.md guarantees.

IMPORTANT: Values in ``tests/invariants_pinned.json`` are updated ONLY by a
deliberate human commit. Automated sessions must never modify pinned values
to make these tests pass.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

from parameter_engine.evidence_generator import _CLASSIFICATION_DELTAS

ROOT = Path(__file__).resolve().parent.parent
PINNED_PATH = Path(__file__).resolve().parent / "invariants_pinned.json"


def _load_pinned() -> dict:
    return json.loads(PINNED_PATH.read_text(encoding="utf-8"))


def _canonicalize(obj: Any) -> Any:
    if isinstance(obj, dict):
        return sorted(
            ([_canonicalize(k), _canonicalize(v)] for k, v in obj.items()),
            key=lambda kv: json.dumps(kv[0]),
        )
    if isinstance(obj, (tuple, list)):
        return [_canonicalize(x) for x in obj]
    return obj


def test_migrations_count_and_hashes_match_pinned():
    pinned = _load_pinned()
    migs = sorted((ROOT / "database" / "migrations").glob("*.sql"))
    assert len(migs) == pinned["migrations_count"] == 25
    actual_hashes = {m.name: hashlib.sha256(m.read_bytes()).hexdigest() for m in migs}
    assert actual_hashes == pinned["migration_hashes"]


def test_source_registry_hash_and_decisions_match_pinned():
    pinned = _load_pinned()
    reg_path = ROOT / "config" / "source_registry.json"
    actual_sha = hashlib.sha256(reg_path.read_bytes()).hexdigest()
    assert actual_sha == pinned["source_registry_sha256"]

    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    actual_decisions = {
        sid: {
            "access_class": entry.get("access_class"),
            "reviewed": entry.get("reviewed"),
            "reviewer": entry.get("reviewer"),
        }
        for sid, entry in sorted(reg["sources"].items())
    }
    assert actual_decisions == pinned["source_registry_decisions"]


def test_classification_deltas_hash_matches_pinned():
    pinned = _load_pinned()
    actual_sha = hashlib.sha256(
        json.dumps(_canonicalize(_CLASSIFICATION_DELTAS)).encode("utf-8")
    ).hexdigest()
    assert actual_sha == pinned["classification_deltas_sha256"]


def test_fixture_db_has_no_claims_signposts_or_hypotheses():
    pinned = _load_pinned()
    fixture_db = ROOT / "data" / "fixture_oasios.db"
    assert fixture_db.exists()
    conn = sqlite3.connect(str(fixture_db))
    try:
        for table in pinned["fixture_db_empty_tables"]:
            count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            assert (
                count == 0
            ), f"Expected 0 rows in {table} of fixture_oasios.db, found {count}"
    finally:
        conn.close()
