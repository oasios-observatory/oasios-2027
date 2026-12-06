"""Repository for OASIOS Expert Elicitation & Append-Only Delphi Rounds."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from database.database import Database

VALID_MEMBER_TYPES = frozenset({"human", "llm"})
VALID_ROUND_STATUSES = frozenset({"open", "closed"})


class ElicitationValidationError(ValueError):
    """Raised when an elicitation panel, member, question, or response is invalid."""


class ElicitationImmutabilityError(RuntimeError):
    """Raised when attempting to modify or delete append-only responses."""


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


class ElicitationRepository:
    """SQLite repository for panels, members, rounds, questions, and append-only responses."""

    def __init__(self, database: Database) -> None:
        self.database = database

    # --------------------------------------------------------
    # PANELS & MEMBERS
    # --------------------------------------------------------

    def create_panel(
        self, *, name: str, description: str = "", panel_id: Optional[str] = None
    ) -> dict[str, Any]:
        clean_name = str(name or "").strip()
        if not clean_name:
            raise ElicitationValidationError("Panel name must not be empty.")
        existing = self.database.fetchone(
            "SELECT * FROM panels WHERE name = ?", (clean_name,)
        )
        if existing is not None:
            return dict(existing)
        pid = str(panel_id or uuid.uuid4()).strip()
        with self.database.transaction():
            self.database.execute(
                "INSERT INTO panels (id, name, description) VALUES (?, ?, ?)",
                (pid, clean_name, str(description or "").strip()),
            )
        row = self.database.fetchone("SELECT * FROM panels WHERE id = ?", (pid,))
        assert row is not None
        return dict(row)

    def get_panel(self, identifier: str) -> Optional[dict[str, Any]]:
        clean = str(identifier or "").strip()
        if not clean:
            return None
        row = self.database.fetchone(
            "SELECT * FROM panels WHERE id = ? OR name = ?", (clean, clean)
        )
        return dict(row) if row is not None else None

    def list_panels(self) -> list[dict[str, Any]]:
        rows = self.database.fetchall(
            "SELECT * FROM panels ORDER BY created_at DESC, name"
        )
        return [dict(r) for r in rows]

    def add_member(
        self,
        *,
        panel_id: str,
        pseudonymous_id: str,
        member_type: str,
        model_family: Optional[str] = None,
        model_digest: Optional[str] = None,
        member_id: Optional[str] = None,
    ) -> dict[str, Any]:
        clean_pseudo = str(pseudonymous_id or "").strip()
        if not clean_pseudo:
            raise ElicitationValidationError("pseudonymous_id is required.")
        clean_type = str(member_type or "").strip().lower()
        if clean_type not in VALID_MEMBER_TYPES:
            raise ElicitationValidationError(
                f"Invalid member_type {member_type!r}; expected 'human' or 'llm'."
            )
        clean_family = str(model_family).strip() if model_family else None
        clean_digest = str(model_digest).strip() if model_digest else None
        if clean_type == "llm" and (not clean_family or not clean_digest):
            raise ElicitationValidationError(
                "LLM panel members require both model_family and model_digest."
            )

        mid = str(member_id or uuid.uuid4()).strip()
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO panel_members (
                    id, panel_id, pseudonymous_id, member_type, model_family, model_digest
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (mid, panel_id, clean_pseudo, clean_type, clean_family, clean_digest),
            )
        row = self.database.fetchone("SELECT * FROM panel_members WHERE id = ?", (mid,))
        assert row is not None
        return dict(row)

    def list_members(self, panel_id: str) -> list[dict[str, Any]]:
        rows = self.database.fetchall(
            "SELECT * FROM panel_members WHERE panel_id = ? ORDER BY created_at ASC, pseudonymous_id",
            (panel_id,),
        )
        return [dict(r) for r in rows]

    # --------------------------------------------------------
    # ROUNDS & QUESTIONS
    # --------------------------------------------------------

    def start_round(
        self,
        *,
        panel_id: str,
        round_number: Optional[int] = None,
        instructions: str = "",
        round_id: Optional[str] = None,
    ) -> dict[str, Any]:
        if round_number is None:
            row = self.database.fetchone(
                "SELECT COALESCE(MAX(round_number), 0) AS max_r FROM elicitation_rounds WHERE panel_id = ?",
                (panel_id,),
            )
            num = int(row["max_r"]) + 1 if row is not None else 1
        else:
            num = int(round_number)
        if num < 1:
            raise ElicitationValidationError("round_number must be >= 1.")

        rid = str(round_id or uuid.uuid4()).strip()
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO elicitation_rounds (id, panel_id, round_number, status, instructions)
                VALUES (?, ?, ?, 'open', ?)
                """,
                (rid, panel_id, num, str(instructions or "").strip()),
            )
        created = self.database.fetchone(
            "SELECT * FROM elicitation_rounds WHERE id = ?", (rid,)
        )
        assert created is not None
        return dict(created)

    def close_round(self, round_id: str) -> dict[str, Any]:
        with self.database.transaction():
            self.database.execute(
                "UPDATE elicitation_rounds SET status = 'closed', closed_at = ? WHERE id = ?",
                (_utc_now_iso(), round_id),
            )
        row = self.database.fetchone(
            "SELECT * FROM elicitation_rounds WHERE id = ?", (round_id,)
        )
        if row is None:
            raise ElicitationValidationError(f"Round not found: {round_id!r}")
        return dict(row)

    def list_rounds(self, panel_id: str) -> list[dict[str, Any]]:
        rows = self.database.fetchall(
            "SELECT * FROM elicitation_rounds WHERE panel_id = ? ORDER BY round_number ASC",
            (panel_id,),
        )
        return [dict(r) for r in rows]

    def add_question(
        self,
        *,
        panel_id: str,
        question_text: str,
        claim_id: Optional[str] = None,
        archetype_id: Optional[str] = None,
        question_id: Optional[str] = None,
    ) -> dict[str, Any]:
        clean_q = str(question_text or "").strip()
        if len(clean_q) < 5:
            raise ElicitationValidationError(
                "question_text must be at least 5 characters."
            )
        clean_claim = str(claim_id).strip() if claim_id else None
        clean_arch = str(archetype_id).strip() if archetype_id else None
        if not clean_claim and not clean_arch:
            raise ElicitationValidationError(
                "Question must link to either claim_id or archetype_id."
            )

        qid = str(question_id or uuid.uuid4()).strip()
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO elicitation_questions (
                    id, panel_id, question_text, claim_id, archetype_id
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (qid, panel_id, clean_q, clean_claim, clean_arch),
            )
        row = self.database.fetchone(
            "SELECT * FROM elicitation_questions WHERE id = ?", (qid,)
        )
        assert row is not None
        return dict(row)

    def list_questions(self, panel_id: str) -> list[dict[str, Any]]:
        rows = self.database.fetchall(
            "SELECT * FROM elicitation_questions WHERE panel_id = ? ORDER BY created_at ASC",
            (panel_id,),
        )
        return [dict(r) for r in rows]

    # --------------------------------------------------------
    # APPEND-ONLY RESPONSES
    # --------------------------------------------------------

    def submit_response(
        self,
        *,
        round_id: str,
        question_id: str,
        member_id: str,
        probability: Optional[float] = None,
        range_low: Optional[float] = None,
        range_high: Optional[float] = None,
        rationale: str = "",
        response_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Append a panel member's response for a question in an open round."""
        rnd = self.database.fetchone(
            "SELECT * FROM elicitation_rounds WHERE id = ?", (round_id,)
        )
        if rnd is None:
            raise ElicitationValidationError(f"Unknown round_id: {round_id!r}")
        if str(rnd["status"]) != "open":
            raise ElicitationValidationError(
                f"Round {round_id!r} is closed; revisions must be submitted in a new round."
            )

        prob_val: Optional[float] = None
        if probability is not None:
            prob_val = float(probability)
            if not (0.0 <= prob_val <= 1.0):
                raise ElicitationValidationError("probability must be in [0.0, 1.0].")

        lo_val: Optional[float] = None
        hi_val: Optional[float] = None
        if range_low is not None or range_high is not None:
            if range_low is None or range_high is None:
                raise ElicitationValidationError(
                    "Both range_low and range_high are required when giving a range."
                )
            lo_val = float(range_low)
            hi_val = float(range_high)
            if not (0.0 <= lo_val <= 1.0) or not (0.0 <= hi_val <= 1.0):
                raise ElicitationValidationError("Range bounds must be in [0.0, 1.0].")
            if lo_val > hi_val:
                raise ElicitationValidationError("range_low cannot exceed range_high.")

        if prob_val is None and lo_val is None:
            raise ElicitationValidationError(
                "Either probability or (range_low, range_high) must be provided."
            )

        existing = self.database.fetchone(
            "SELECT id FROM responses WHERE round_id = ? AND question_id = ? AND member_id = ?",
            (round_id, question_id, member_id),
        )
        if existing is not None:
            raise ElicitationValidationError(
                "Member already submitted a response in this round; submit revisions in a new round."
            )

        rid = str(response_id or uuid.uuid4()).strip()
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO responses (
                    id, round_id, question_id, member_id,
                    probability, range_low, range_high, rationale
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid,
                    round_id,
                    question_id,
                    member_id,
                    prob_val,
                    lo_val,
                    hi_val,
                    str(rationale or "").strip(),
                ),
            )
        row = self.database.fetchone("SELECT * FROM responses WHERE id = ?", (rid,))
        assert row is not None
        return dict(row)

    def update_response(self, response_id: str, **kwargs: Any) -> None:
        """Forbidden: responses are append-only; a revision is a new round."""
        raise ElicitationImmutabilityError(
            "responses are append-only and cannot be edited; submit revisions in a new round."
        )

    def delete_response(self, response_id: str) -> None:
        """Forbidden: responses are append-only and cannot be deleted."""
        raise ElicitationImmutabilityError(
            "responses are append-only and cannot be deleted."
        )

    def list_responses(
        self,
        *,
        round_id: Optional[str] = None,
        question_id: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """List responses joined with member type and model family (preserving pseudonymity)."""
        clauses: list[str] = []
        params: list[Any] = []
        if round_id:
            clauses.append("r.round_id = ?")
            params.append(round_id)
        if question_id:
            clauses.append("r.question_id = ?")
            params.append(question_id)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.database.fetchall(
            f"""
            SELECT r.*, m.pseudonymous_id, m.member_type, m.model_family, m.model_digest
            FROM responses r
            JOIN panel_members m ON m.id = r.member_id
            {where_sql}
            ORDER BY r.submitted_at ASC, r.id ASC
            """,
            tuple(params),
        )
        return [dict(r) for r in rows]
