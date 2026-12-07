"""Repository for API Review Workflow (scenarios, entity_mentions, hypotheses, triggers)."""

from __future__ import annotations

import uuid
from typing import Any, Optional

from database.database import Database

VALID_REVIEW_ITEM_TYPES = frozenset(
    {"scenario", "entity_mention", "hypothesis", "trigger"}
)
VALID_REVIEW_DECISIONS = frozenset({"approved", "annotated", "rejected"})
_NON_HUMAN_REVIEWERS = frozenset(
    {"", "llm", "auto", "system", "unknown", "tbd", "none"}
)


class ReviewValidationError(ValueError):
    """Raised when a review decision violates governance or input rules."""


class ReviewRepository:
    """SQLite repository for review_decisions and restricted-source lookup."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def record_decision(
        self,
        *,
        item_type: str,
        item_id: str,
        decision: str,
        reviewer: str,
        annotation: str = "",
    ) -> dict[str, Any]:
        clean_type = str(item_type or "").strip().lower()
        if clean_type not in VALID_REVIEW_ITEM_TYPES:
            raise ReviewValidationError(
                f"Invalid item_type {item_type!r}; expected one of {sorted(VALID_REVIEW_ITEM_TYPES)}."
            )
        clean_decision = str(decision or "").strip().lower()
        if clean_decision not in VALID_REVIEW_DECISIONS:
            raise ReviewValidationError(
                f"Invalid decision {decision!r}; expected one of {sorted(VALID_REVIEW_DECISIONS)}."
            )
        clean_reviewer = str(reviewer or "").strip()
        if clean_reviewer.lower() in _NON_HUMAN_REVIEWERS or len(clean_reviewer) < 2:
            raise ReviewValidationError(
                "A named human reviewer is required for review decisions."
            )
        clean_id = str(item_id or "").strip()
        if not clean_id:
            raise ReviewValidationError("item_id is required.")

        rid = str(uuid.uuid4())
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO review_decisions (
                    id, item_type, item_id, decision, reviewer, annotation
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    rid,
                    clean_type,
                    clean_id,
                    clean_decision,
                    clean_reviewer,
                    str(annotation or "").strip(),
                ),
            )
            # Keep entity_mentions resolution_status synchronized on approve/reject
            if clean_type == "entity_mention" and clean_decision in (
                "approved",
                "rejected",
            ):
                new_status = "resolved" if clean_decision == "approved" else "rejected"
                self.database.execute(
                    """
                    UPDATE entity_mentions
                    SET resolution_status = ?, assessed_by = 'human_expert'
                    WHERE id = ?
                    """,
                    (new_status, clean_id),
                )

        row = self.database.fetchone(
            "SELECT * FROM review_decisions WHERE id = ?", (rid,)
        )
        assert row is not None
        return dict(row)

    def get_latest_decisions(
        self, *, item_type: Optional[str] = None
    ) -> dict[tuple[str, str], dict[str, Any]]:
        if item_type:
            rows = self.database.fetchall(
                "SELECT * FROM review_decisions WHERE item_type = ? ORDER BY created_at ASC, rowid ASC",
                (str(item_type).strip().lower(),),
            )
        else:
            rows = self.database.fetchall(
                "SELECT * FROM review_decisions ORDER BY created_at ASC, rowid ASC"
            )
        latest: dict[tuple[str, str], dict[str, Any]] = {}
        for r in rows:
            d = dict(r)
            latest[(str(d["item_type"]), str(d["item_id"]))] = d
        return latest

    def get_rejected_ids(self, item_type: str) -> set[str]:
        latest = self.get_latest_decisions(item_type=item_type)
        return {
            iid
            for (_itype, iid), dec in latest.items()
            if dec.get("decision") == "rejected"
        }

    def get_fulltext_allowed_map(self) -> dict[str, bool]:
        """Return {source_id: bool(full_text_allowed)} from source_registry."""
        rows = self.database.fetchall(
            "SELECT source_id, full_text_allowed FROM source_registry"
        )
        return {
            str(r["source_id"]).strip().lower(): bool(r["full_text_allowed"])
            for r in rows
        }

    def list_review_queue(
        self,
        *,
        item_type: Optional[str] = None,
        include_rejected: bool = False,
    ) -> list[dict[str, Any]]:
        """Collect reviewable items across scenarios, entity_mentions, hypotheses, and triggers."""
        latest = self.get_latest_decisions()
        queue: list[dict[str, Any]] = []

        def _append(
            itype: str, iid: str, title: str, status: str, extra: dict[str, Any]
        ) -> None:
            dec = latest.get((itype, iid))
            if not include_rejected and dec and dec.get("decision") == "rejected":
                return
            queue.append(
                {
                    "item_type": itype,
                    "item_id": iid,
                    "title": title,
                    "status": status,
                    "latest_review": dec,
                    **extra,
                }
            )

        if item_type in (None, "scenario"):
            rows = self.database.fetchall(
                "SELECT id, title, status, epistemic_status, assessed_by FROM scenarios WHERE COALESCE(excluded, 0) = 0 ORDER BY created_at DESC LIMIT 100"
            )
            for r in rows:
                _append(
                    "scenario",
                    str(r["id"]),
                    str(r["title"] or ""),
                    str(r["status"] or ""),
                    {
                        "epistemic_status": r["epistemic_status"],
                        "assessed_by": r["assessed_by"],
                    },
                )

        if item_type in (None, "entity_mention"):
            has_em = self.database.fetchone(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='entity_mentions'"
            )
            if has_em is not None:
                rows = self.database.fetchall(
                    """
                    SELECT m.id, e.canonical_name, m.matched_text, m.resolution_status, m.assessed_by
                    FROM entity_mentions m
                    JOIN entities e ON e.id = m.entity_id
                    ORDER BY m.created_at DESC LIMIT 100
                    """
                )
                for r in rows:
                    _append(
                        "entity_mention",
                        str(r["id"]),
                        f"{r['canonical_name']} ({r['matched_text']})",
                        str(r["resolution_status"]),
                        {"assessed_by": r["assessed_by"]},
                    )

        if item_type in (None, "hypothesis"):
            rows = self.database.fetchall(
                "SELECT id, hypothesis_key, title, status, author FROM causal_hypotheses ORDER BY created_at DESC LIMIT 100"
            )
            for r in rows:
                _append(
                    "hypothesis",
                    str(r["id"]),
                    str(r["title"] or r["hypothesis_key"]),
                    str(r["status"]),
                    {"author": r["author"]},
                )

        if item_type in (None, "trigger"):
            rows = self.database.fetchall(
                "SELECT id, source_type, source_id, summary, status FROM review_triggers ORDER BY created_at DESC LIMIT 100"
            )
            for r in rows:
                _append(
                    "trigger",
                    str(r["id"]),
                    f"{r['source_type']} ({r['source_id']}): {r['summary']}",
                    str(r["status"]),
                    {},
                )

        return queue
