"""Repository for append-only causal hypotheses, links, and association test records."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from database.database import Database

VALID_NODE_TYPES = frozenset({"indicator", "signal_category", "parameter", "event"})
VALID_DIRECTIONS = frozenset({"increases", "decreases", "shifts", "unclear"})
VALID_EVIDENCE_BASIS = frozenset({"assumption", "literature", "empirical_association"})
VALID_HYPOTHESIS_STATUSES = frozenset({"proposed", "active", "retired", "refuted"})
VALID_LINK_TYPES = frozenset(
    {"influence_delta", "signpost", "claim", "simulation_parameter"}
)
VALID_RESULT_LABELS = frozenset({"consistent", "not_consistent", "insufficient_data"})

_NON_HUMAN_AUTHORS = frozenset(
    {"", "unreviewed_import", "llm", "auto", "system", "unknown", "tbd"}
)


class HypothesisValidationError(ValueError):
    """Raised when a hypothesis fails governance or validation rules."""


class HypothesisImmutabilityError(RuntimeError):
    """Raised when attempting to mutate or delete append-only hypotheses or test records."""


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _validate_active_requirements(
    *, author: str, mechanism: str, rationale: str
) -> None:
    clean_author = str(author or "").strip()
    if clean_author.lower() in _NON_HUMAN_AUTHORS or len(clean_author) < 2:
        raise HypothesisValidationError(
            "An active hypothesis requires a named human author (cannot be empty or 'unreviewed_import')."
        )
    if len(str(mechanism or "").strip()) < 5:
        raise HypothesisValidationError(
            "An active hypothesis requires a non-empty mechanism explanation."
        )
    if len(str(rationale or "").strip()) < 5:
        raise HypothesisValidationError(
            "An active hypothesis requires a non-empty rationale."
        )


class HypothesisRepository:
    """SQLite repository for versioned causal hypotheses, links, and association tests."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def create_hypothesis(
        self,
        *,
        hypothesis_key: str,
        title: str,
        cause_type: str,
        cause_ref: str,
        effect_type: str,
        effect_ref: str,
        direction: str,
        evidence_basis: str,
        author: str,
        status: str = "proposed",
        mechanism: str = "",
        rationale: str = "",
        expected_lag_value: Optional[float] = None,
        expected_lag_unit: Optional[str] = None,
        source_citation: Optional[str] = None,
        supersedes_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Insert a new hypothesis version row (append-only)."""
        clean_key = str(hypothesis_key or "").strip()
        if not clean_key:
            raise HypothesisValidationError("hypothesis_key is required.")
        if cause_type not in VALID_NODE_TYPES or effect_type not in VALID_NODE_TYPES:
            raise HypothesisValidationError("Invalid cause_type or effect_type.")
        if direction not in VALID_DIRECTIONS:
            raise HypothesisValidationError(f"Invalid direction {direction!r}.")
        if evidence_basis not in VALID_EVIDENCE_BASIS:
            raise HypothesisValidationError(
                f"Invalid evidence_basis {evidence_basis!r}."
            )
        if status not in VALID_HYPOTHESIS_STATUSES:
            raise HypothesisValidationError(f"Invalid status {status!r}.")

        if status == "active":
            _validate_active_requirements(
                author=author, mechanism=mechanism, rationale=rationale
            )

        version = 1
        if supersedes_id is not None:
            prev = self.database.fetchone(
                "SELECT * FROM causal_hypotheses WHERE id = ?", (supersedes_id,)
            )
            if prev is None:
                raise HypothesisValidationError(
                    f"Unknown supersedes_id: {supersedes_id!r}"
                )
            clean_key = str(prev["hypothesis_key"])
            max_row = self.database.fetchone(
                "SELECT MAX(version) AS max_v FROM causal_hypotheses WHERE hypothesis_key = ?",
                (clean_key,),
            )
            version = (
                int(
                    (
                        max_row["max_v"]
                        if max_row and max_row["max_v"] is not None
                        else 0
                    )
                )
                + 1
            )
        else:
            existing = self.database.fetchone(
                "SELECT MAX(version) AS max_v FROM causal_hypotheses WHERE hypothesis_key = ?",
                (clean_key,),
            )
            if existing and existing["max_v"] is not None:
                version = int(existing["max_v"]) + 1

        hid = str(uuid.uuid4())
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO causal_hypotheses (
                    id, hypothesis_key, version, title,
                    cause_type, cause_ref, effect_type, effect_ref,
                    direction, expected_lag_value, expected_lag_unit,
                    mechanism, rationale, evidence_basis, source_citation,
                    author, status, supersedes_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    hid,
                    clean_key,
                    version,
                    str(title).strip(),
                    cause_type,
                    str(cause_ref).strip(),
                    effect_type,
                    str(effect_ref).strip(),
                    direction,
                    expected_lag_value,
                    expected_lag_unit,
                    str(mechanism or "").strip(),
                    str(rationale or "").strip(),
                    evidence_basis,
                    source_citation,
                    str(author or "").strip(),
                    status,
                    supersedes_id,
                    _utc_now_iso(),
                ),
            )
        row = self.database.fetchone(
            "SELECT * FROM causal_hypotheses WHERE id = ?", (hid,)
        )
        assert row is not None
        return dict(row)

    def activate_hypothesis(
        self,
        key_or_id: str,
        *,
        author: str,
        mechanism: Optional[str] = None,
        rationale: Optional[str] = None,
    ) -> dict[str, Any]:
        """Append a new active version of an existing hypothesis after validating human author, mechanism, and rationale."""
        current = self.get_latest_version(key_or_id)
        if current is None:
            raise HypothesisValidationError(f"Unknown hypothesis: {key_or_id!r}")

        new_mech = (
            mechanism if mechanism is not None else str(current.get("mechanism") or "")
        )
        new_rat = (
            rationale if rationale is not None else str(current.get("rationale") or "")
        )
        _validate_active_requirements(
            author=author, mechanism=new_mech, rationale=new_rat
        )

        new_row = self.create_hypothesis(
            hypothesis_key=str(current["hypothesis_key"]),
            title=str(current["title"]),
            cause_type=str(current["cause_type"]),
            cause_ref=str(current["cause_ref"]),
            effect_type=str(current["effect_type"]),
            effect_ref=str(current["effect_ref"]),
            direction=str(current["direction"]),
            evidence_basis=str(current["evidence_basis"]),
            author=author,
            status="active",
            mechanism=new_mech,
            rationale=new_rat,
            expected_lag_value=current.get("expected_lag_value"),
            expected_lag_unit=current.get("expected_lag_unit"),
            source_citation=current.get("source_citation"),
            supersedes_id=str(current["id"]),
        )
        # Carry forward links onto the new version
        for lnk in self.get_links(str(current["id"])):
            self.add_link(
                hypothesis_id=str(new_row["id"]),
                linked_type=str(lnk["linked_type"]),
                linked_ref=str(lnk["linked_ref"]),
                note=lnk.get("note"),
            )
        return new_row

    def retire_hypothesis(
        self, key_or_id: str, *, author: str, rationale: Optional[str] = None
    ) -> dict[str, Any]:
        current = self.get_latest_version(key_or_id)
        if current is None:
            raise HypothesisValidationError(f"Unknown hypothesis: {key_or_id!r}")
        new_row = self.create_hypothesis(
            hypothesis_key=str(current["hypothesis_key"]),
            title=str(current["title"]),
            cause_type=str(current["cause_type"]),
            cause_ref=str(current["cause_ref"]),
            effect_type=str(current["effect_type"]),
            effect_ref=str(current["effect_ref"]),
            direction=str(current["direction"]),
            evidence_basis=str(current["evidence_basis"]),
            author=author or str(current["author"]),
            status="retired",
            mechanism=str(current.get("mechanism") or ""),
            rationale=(
                rationale
                if rationale is not None
                else str(current.get("rationale") or "")
            ),
            expected_lag_value=current.get("expected_lag_value"),
            expected_lag_unit=current.get("expected_lag_unit"),
            source_citation=current.get("source_citation"),
            supersedes_id=str(current["id"]),
        )
        for lnk in self.get_links(str(current["id"])):
            self.add_link(
                hypothesis_id=str(new_row["id"]),
                linked_type=str(lnk["linked_type"]),
                linked_ref=str(lnk["linked_ref"]),
                note=lnk.get("note"),
            )
        return new_row

    def update_hypothesis(self, hypothesis_id: str, **kwargs: Any) -> None:
        raise HypothesisImmutabilityError(
            "causal_hypotheses is append-only; create a new version row instead."
        )

    def delete_hypothesis(self, hypothesis_id: str) -> None:
        raise HypothesisImmutabilityError(
            "causal_hypotheses is append-only; rows cannot be deleted."
        )

    def add_link(
        self,
        *,
        hypothesis_id: str,
        linked_type: str,
        linked_ref: str,
        note: Optional[str] = None,
    ) -> dict[str, Any]:
        if linked_type not in VALID_LINK_TYPES:
            raise HypothesisValidationError(f"Invalid linked_type: {linked_type!r}")
        lid = str(uuid.uuid4())
        with self.database.transaction():
            self.database.execute(
                """
                INSERT OR IGNORE INTO hypothesis_links (id, hypothesis_id, linked_type, linked_ref, note)
                VALUES (?, ?, ?, ?, ?)
                """,
                (lid, hypothesis_id, linked_type, str(linked_ref).strip(), note),
            )
        row = self.database.fetchone(
            "SELECT * FROM hypothesis_links WHERE hypothesis_id = ? AND linked_type = ? AND linked_ref = ?",
            (hypothesis_id, linked_type, str(linked_ref).strip()),
        )
        return dict(row) if row is not None else {"id": lid}

    def get_links(self, hypothesis_id: str) -> list[dict[str, Any]]:
        rows = self.database.fetchall(
            "SELECT * FROM hypothesis_links WHERE hypothesis_id = ? ORDER BY created_at ASC",
            (hypothesis_id,),
        )
        return [dict(r) for r in rows]

    def record_test_result(
        self,
        *,
        hypothesis_id: str,
        method: str,
        lag: int,
        n: int,
        statistic: Optional[float],
        interval_low: Optional[float],
        interval_high: Optional[float],
        p_value_raw: Optional[float],
        p_value_adjusted: Optional[float],
        null_model: str,
        adequacy_cause_status: Optional[str],
        adequacy_effect_status: Optional[str],
        result_label: str,
        notes: Optional[str] = None,
        snapshot_id: Optional[str] = None,
    ) -> dict[str, Any]:
        if result_label not in VALID_RESULT_LABELS:
            raise HypothesisValidationError(f"Invalid result_label {result_label!r}.")
        tid = str(uuid.uuid4())
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO hypothesis_tests (
                    id, hypothesis_id, tested_at, snapshot_id, method, lag, n,
                    statistic, interval_low, interval_high, p_value_raw, p_value_adjusted,
                    null_model, adequacy_cause_status, adequacy_effect_status, result_label, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tid,
                    hypothesis_id,
                    _utc_now_iso(),
                    snapshot_id,
                    method,
                    int(lag),
                    int(n),
                    statistic,
                    interval_low,
                    interval_high,
                    p_value_raw,
                    p_value_adjusted,
                    null_model,
                    adequacy_cause_status,
                    adequacy_effect_status,
                    result_label,
                    notes,
                ),
            )
        row = self.database.fetchone(
            "SELECT * FROM hypothesis_tests WHERE id = ?", (tid,)
        )
        assert row is not None
        return dict(row)

    def update_test_result(self, test_id: str, **kwargs: Any) -> None:
        raise HypothesisImmutabilityError(
            "hypothesis_tests is append-only; updates are forbidden."
        )

    def delete_test_result(self, test_id: str) -> None:
        raise HypothesisImmutabilityError(
            "hypothesis_tests is append-only; deletes are forbidden."
        )

    def get_tests(self, hypothesis_id: str) -> list[dict[str, Any]]:
        rows = self.database.fetchall(
            "SELECT * FROM hypothesis_tests WHERE hypothesis_id = ? ORDER BY tested_at ASC, rowid ASC",
            (hypothesis_id,),
        )
        return [dict(r) for r in rows]

    def get_latest_version(self, key_or_id: str) -> Optional[dict[str, Any]]:
        row = self.database.fetchone(
            "SELECT * FROM causal_hypotheses WHERE id = ?", (key_or_id,)
        )
        if row is not None:
            key = str(row["hypothesis_key"])
        else:
            key = str(key_or_id)
        latest = self.database.fetchone(
            "SELECT * FROM causal_hypotheses WHERE hypothesis_key = ? ORDER BY version DESC LIMIT 1",
            (key,),
        )
        return dict(latest) if latest is not None else None

    def get_hypothesis(self, key_or_id: str) -> Optional[dict[str, Any]]:
        latest = self.get_latest_version(key_or_id)
        if latest is None:
            return None
        key = str(latest["hypothesis_key"])
        versions = [
            dict(r)
            for r in self.database.fetchall(
                "SELECT * FROM causal_hypotheses WHERE hypothesis_key = ? ORDER BY version ASC",
                (key,),
            )
        ]
        all_ids = [str(v["id"]) for v in versions]
        tests: list[dict[str, Any]] = []
        for vid in all_ids:
            tests.extend(self.get_tests(vid))
        links = self.get_links(str(latest["id"]))
        return {
            **latest,
            "versions": versions,
            "links": links,
            "tests": tests,
            "latest_test": tests[-1] if tests else None,
        }

    def list_hypotheses(
        self, *, status: Optional[str] = None, latest_only: bool = True
    ) -> list[dict[str, Any]]:
        if latest_only:
            rows = self.database.fetchall(
                """
                SELECT h.*
                FROM causal_hypotheses h
                INNER JOIN (
                    SELECT hypothesis_key, MAX(version) AS max_v
                    FROM causal_hypotheses
                    GROUP BY hypothesis_key
                ) m ON h.hypothesis_key = m.hypothesis_key AND h.version = m.max_v
                ORDER BY h.hypothesis_key ASC
                """
            )
        else:
            rows = self.database.fetchall(
                "SELECT * FROM causal_hypotheses ORDER BY hypothesis_key ASC, version ASC"
            )
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            if status and status != "all" and d["status"] != status:
                continue
            d["links"] = self.get_links(str(d["id"]))
            tests = self.get_tests(str(d["id"]))
            d["latest_test"] = tests[-1] if tests else None
            out.append(d)
        return out

    def get_active_linked_refs(self, linked_type: str) -> set[str]:
        rows = self.database.fetchall(
            """
            SELECT DISTINCT l.linked_ref
            FROM hypothesis_links l
            INNER JOIN causal_hypotheses h ON l.hypothesis_id = h.id
            INNER JOIN (
                SELECT hypothesis_key, MAX(version) AS max_v
                FROM causal_hypotheses
                GROUP BY hypothesis_key
            ) m ON h.hypothesis_key = m.hypothesis_key AND h.version = m.max_v
            WHERE l.linked_type = ? AND h.status = 'active'
            """,
            (linked_type,),
        )
        return {str(r["linked_ref"]) for r in rows}

    def get_unlinked_claims(self) -> list[dict[str, Any]]:
        """Return forecast_claims that have no hypothesis_links row (linked_type='claim')."""
        try:
            rows = self.database.fetchall(
                """
                SELECT c.id, c.title, c.indicator, c.resolution_date
                FROM forecast_claims c
                WHERE NOT EXISTS (
                    SELECT 1 FROM hypothesis_links l
                    WHERE l.linked_type = 'claim' AND l.linked_ref = c.id
                )
                ORDER BY c.resolution_date ASC
                """
            )
            return [dict(r) for r in rows]
        except Exception:
            return []
