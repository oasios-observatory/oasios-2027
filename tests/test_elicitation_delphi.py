"""Tests for Session 15: Expert elicitation, append-only Delphi rounds, and independence tracking."""

from __future__ import annotations

import json
import re
from pathlib import Path

from analysis.elicitation import aggregate_round_question, export_round_results
from database.database import Database, DatabaseError
from database.repositories.elicitation_repository import (
    ElicitationImmutabilityError,
    ElicitationRepository,
    ElicitationValidationError,
)


def _make_db() -> Database:
    db = Database(":memory:")
    db.initialize()
    return db


def test_responses_cannot_be_edited_or_deleted_after_submission() -> None:
    db = _make_db()
    try:
        repo = ElicitationRepository(db)
        panel = repo.create_panel(name="ASI Panel A")
        m1 = repo.add_member(
            panel_id=panel["id"], pseudonymous_id="human_01", member_type="human"
        )
        r1 = repo.start_round(panel_id=panel["id"], round_number=1)
        q1 = repo.add_question(
            panel_id=panel["id"],
            question_text="Likelihood of Coordinated Governance regime by 2030?",
            archetype_id="Coordinated Governance",
        )
        resp = repo.submit_response(
            round_id=r1["id"],
            question_id=q1["id"],
            member_id=m1["id"],
            probability=0.35,
            rationale="Initial Round 1 estimate.",
        )

        # Repository immutability
        try:
            repo.update_response(resp["id"], probability=0.9)
            raise AssertionError("Expected ElicitationImmutabilityError")
        except ElicitationImmutabilityError:
            pass
        try:
            repo.delete_response(resp["id"])
            raise AssertionError("Expected ElicitationImmutabilityError")
        except ElicitationImmutabilityError:
            pass

        # Raw SQLite trigger immutability
        try:
            db.execute(
                "UPDATE responses SET probability = 0.9 WHERE id = ?", (resp["id"],)
            )
            raise AssertionError("Expected DatabaseError")
        except DatabaseError:
            pass
        try:
            db.execute("DELETE FROM responses WHERE id = ?", (resp["id"],))
            raise AssertionError("Expected DatabaseError")
        except DatabaseError:
            pass

        # Duplicate submission in same round rejected; revision goes to Round 2
        try:
            repo.submit_response(
                round_id=r1["id"],
                question_id=q1["id"],
                member_id=m1["id"],
                probability=0.55,
            )
            raise AssertionError("Expected ElicitationValidationError")
        except ElicitationValidationError:
            pass

        r2 = repo.start_round(panel_id=panel["id"], round_number=2)
        resp2 = repo.submit_response(
            round_id=r2["id"],
            question_id=q1["id"],
            member_id=m1["id"],
            probability=0.55,
            rationale="Revised in Round 2 after reading anonymized feedback.",
        )
        assert resp2["probability"] == 0.55
    finally:
        db.close()


def test_llm_and_human_responses_separated_and_independence_flagged() -> None:
    db = _make_db()
    try:
        repo = ElicitationRepository(db)
        panel = repo.create_panel(name="Mixed Panel")

        # Negative test: LLM member requires model_family and model_digest
        try:
            repo.add_member(
                panel_id=panel["id"], pseudonymous_id="bad_llm", member_type="llm"
            )
            raise AssertionError("Expected ElicitationValidationError")
        except ElicitationValidationError:
            pass

        h1 = repo.add_member(
            panel_id=panel["id"], pseudonymous_id="h_alpha", member_type="human"
        )
        h2 = repo.add_member(
            panel_id=panel["id"], pseudonymous_id="h_beta", member_type="human"
        )
        h3 = repo.add_member(
            panel_id=panel["id"], pseudonymous_id="h_gamma", member_type="human"
        )

        l1 = repo.add_member(
            panel_id=panel["id"],
            pseudonymous_id="llm_gemma_1",
            member_type="llm",
            model_family="gemma",
            model_digest="sha256:gemma_a",
        )
        l2 = repo.add_member(
            panel_id=panel["id"],
            pseudonymous_id="llm_gemma_2",
            member_type="llm",
            model_family="gemma",
            model_digest="sha256:gemma_b",
        )
        l3 = repo.add_member(
            panel_id=panel["id"],
            pseudonymous_id="llm_qwen_1",
            member_type="llm",
            model_family="qwen",
            model_digest="sha256:qwen_a",
        )

        rnd = repo.start_round(panel_id=panel["id"])
        q = repo.add_question(
            panel_id=panel["id"],
            question_text="Probability of Accelerated Singularity archetype indicators aligning?",
            archetype_id="Accelerated Singularity",
        )

        for mem, p, rat in [
            (h1, 0.2, "Human rationale A"),
            (h2, 0.4, "Human rationale B"),
            (h3, 0.6, "Human rationale C"),
            (l1, 0.7, "Gemma rationale 1"),
            (l2, 0.8, "Gemma rationale 2"),
            (l3, 0.9, "Qwen rationale 1"),
        ]:
            repo.submit_response(
                round_id=rnd["id"],
                question_id=q["id"],
                member_id=mem["id"],
                probability=p,
                rationale=rat,
            )

        agg = aggregate_round_question(repo, round_id=rnd["id"], question_id=q["id"])
        assert agg["status"] == "ok"
        assert agg["n"] == 6
        assert agg["human_n"] == 3
        assert agg["llm_n"] == 3
        assert agg["llm_independent_confirmation"] is False
        assert agg["llm_family_counts"] == {"gemma": 2, "qwen": 1}
        assert any(
            "gemma" in w and "not independent" in w
            for w in agg["independence_warnings"]
        )

        # Human vs LLM separated
        assert agg["human_summary"]["median"] == 0.4
        assert agg["human_summary"]["spread"] == 0.4
        assert agg["llm_summary"]["median"] == 0.8
        assert agg["llm_summary"]["spread"] == 0.2
        assert agg["combined_summary"]["n"] == 6
        assert agg["combined_summary"]["iqr"] > 0

        # Anonymized rationales must not expose pseudonymous_id or model_digest
        rat_blob = json.dumps(agg["anonymized_rationales"])
        for secret in ("h_alpha", "llm_gemma_1", "sha256:gemma_a"):
            assert secret not in rat_blob
    finally:
        db.close()


def test_aggregation_refuses_fewer_than_3_respondents_and_reports_spread() -> None:
    db = _make_db()
    try:
        repo = ElicitationRepository(db)
        panel = repo.create_panel(name="Small Panel")
        m1 = repo.add_member(
            panel_id=panel["id"], pseudonymous_id="e1", member_type="human"
        )
        m2 = repo.add_member(
            panel_id=panel["id"], pseudonymous_id="e2", member_type="human"
        )
        m3 = repo.add_member(
            panel_id=panel["id"], pseudonymous_id="e3", member_type="human"
        )
        rnd = repo.start_round(panel_id=panel["id"])
        q = repo.add_question(
            panel_id=panel["id"],
            question_text="Will benchmark threshold be reached?",
            archetype_id="Gradual Integration",
        )

        repo.submit_response(
            round_id=rnd["id"], question_id=q["id"], member_id=m1["id"], probability=0.1
        )
        repo.submit_response(
            round_id=rnd["id"], question_id=q["id"], member_id=m2["id"], probability=0.9
        )

        refused = aggregate_round_question(
            repo, round_id=rnd["id"], question_id=q["id"]
        )
        assert refused["status"] == "insufficient_respondents"
        assert "insufficient respondents" in refused["message"]
        assert refused["combined_summary"] is None

        # 3rd respondent (using range) enables aggregation with median, IQR, spread, and n
        repo.submit_response(
            round_id=rnd["id"],
            question_id=q["id"],
            member_id=m3["id"],
            range_low=0.4,
            range_high=0.6,
        )
        ok = aggregate_round_question(repo, round_id=rnd["id"], question_id=q["id"])
        assert ok["status"] == "ok"
        assert ok["combined_summary"]["n"] == 3
        assert ok["combined_summary"]["median"] == 0.5
        assert ok["combined_summary"]["iqr"] == 0.4
        assert ok["combined_summary"]["min"] == 0.1
        assert ok["combined_summary"]["max"] == 0.9
        assert ok["combined_summary"]["spread"] == 0.8
    finally:
        db.close()


def test_end_to_end_delphi_round_and_export(tmp_path: Path) -> None:
    db = _make_db()
    try:
        repo = ElicitationRepository(db)
        panel = repo.create_panel(name="Delphi E2E")
        members = [
            repo.add_member(
                panel_id=panel["id"], pseudonymous_id=f"exp_{i}", member_type="human"
            )
            for i in range(3)
        ]
        r1 = repo.start_round(
            panel_id=panel["id"], round_number=1, instructions="Round 1"
        )
        q = repo.add_question(
            panel_id=panel["id"],
            question_text="Likelihood of compute governance treaty?",
            archetype_id="Coordinated Governance",
        )
        for m, p in zip(members, [0.2, 0.5, 0.8]):
            repo.submit_response(
                round_id=r1["id"], question_id=q["id"], member_id=m["id"], probability=p
            )

        export_file = tmp_path / "round1_export.json"
        exported = export_round_results(
            repo, panel_id=panel["id"], round_id=r1["id"], output_path=export_file
        )
        assert export_file.exists()
        assert len(exported["questions"]) == 1
        assert exported["questions"][0]["combined_summary"]["median"] == 0.5
    finally:
        db.close()


def test_no_banned_terms_in_elicitation_modules() -> None:
    banned = re.compile(r"\b(forecast\w*|predict\w*|validated)\b", re.IGNORECASE)
    for cf in (
        "docs/ELICITATION_PROTOCOL.md",
        "database/migrations/018_elicitation_delphi.sql",
        "database/repositories/elicitation_repository.py",
        "analysis/elicitation.py",
        "interface/elicitation_view.py",
    ):
        text = Path(cf).read_text(encoding="utf-8").replace("forecast_claims", "")
        assert not banned.search(text), f"Banned term found in {cf}"
