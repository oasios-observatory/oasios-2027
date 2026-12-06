"""Tests for Session 2: immutable forecast claims, append-only resolutions, CLI, and migration 007."""

from __future__ import annotations

import json
import shutil
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from database.database import Database
from database.repositories.claim_repository import (
    ClaimImmutabilityError,
    ClaimRepository,
    ClaimValidationError,
    verify_claim_content_hash,
)
from interface import open_services
from interface.claims_view import load_claims_overview
from main import main as cli_main


def _make_temp_db(tmp_path: Path) -> Database:
    tmp_path.mkdir(parents=True, exist_ok=True)
    db = Database(tmp_path / "claims_test.db")
    db.migrate()
    return db


def _future_date(days: int = 90) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def _create_sample_claim(repo: ClaimRepository, *, days: int = 90) -> dict:
    return repo.create_claim(
        title="arXiv cs.AI monthly submissions exceed 1500",
        indicator="arXiv cs.AI monthly new submissions",
        threshold_value=1500.0,
        threshold_unit="papers/month",
        threshold_direction=">=",
        resolution_date=_future_date(days),
        resolution_source="https://arxiv.org/list/cs.AI/recent",
        predicted_outcome="occurred",
        predicted_probability=0.70,
        baseline_method="naive_extrapolation",
        baseline_value=1320.0,
        assessed_by="human_expert",
        created_by="mike",
    )


def test_resolutions_are_append_only_and_corrections_are_new_rows(
    tmp_path: Path,
) -> None:
    db = _make_temp_db(tmp_path)
    repo = ClaimRepository(db)
    claim = _create_sample_claim(repo)

    r1 = repo.resolve_claim(
        claim_id=claim["id"],
        outcome="did_not_occur",
        observed_value=1480.0,
        source_url="https://arxiv.org/list/cs.AI/recent",
        recorded_by="mike",
        notes="Initial count",
    )

    # Repository-level update/delete forbidden
    upd_blocked = False
    try:
        repo.update_resolution(r1["id"], outcome="occurred")
    except ClaimImmutabilityError:
        upd_blocked = True
    assert upd_blocked

    del_blocked = False
    try:
        repo.delete_resolution(r1["id"])
    except ClaimImmutabilityError:
        del_blocked = True
    assert del_blocked

    # DB-trigger-level update/delete forbidden
    sql_upd_blocked = False
    try:
        db.execute(
            "UPDATE claim_resolutions SET outcome = 'occurred' WHERE id = ?",
            (r1["id"],),
        )
    except Exception as exc:
        if "append-only" in str(exc).lower() or isinstance(exc, sqlite3.DatabaseError):
            sql_upd_blocked = True
    assert sql_upd_blocked

    sql_del_blocked = False
    try:
        db.execute("DELETE FROM claim_resolutions WHERE id = ?", (r1["id"],))
    except Exception as exc:
        if "append-only" in str(exc).lower() or isinstance(exc, sqlite3.DatabaseError):
            sql_del_blocked = True
    assert sql_del_blocked

    # Correction is a new row referencing supersedes_id
    r2 = repo.resolve_claim(
        claim_id=claim["id"],
        outcome="occurred",
        observed_value=1512.0,
        source_url="https://arxiv.org/list/cs.AI/recent",
        recorded_by="mike",
        notes="Updated after late-month indexing",
        supersedes_id=r1["id"],
    )
    assert r2["id"] != r1["id"]
    assert r2["supersedes_id"] == r1["id"]

    fetched = repo.get_claim(claim["id"])
    assert fetched is not None
    assert len(fetched["resolutions"]) == 2
    assert fetched["latest_resolution"]["id"] == r2["id"]
    assert fetched["lifecycle_status"] == "resolved"
    db.close()


def test_vague_claims_are_rejected_with_clear_reasons(tmp_path: Path) -> None:
    db = _make_temp_db(tmp_path)
    repo = ClaimRepository(db)

    bad_cases = [
        # No threshold
        dict(
            title="AI makes progress next quarter",
            indicator="arXiv cs.AI monthly submissions",
            threshold_value=None,
            threshold_unit="papers",
            threshold_direction=">=",
            resolution_date=_future_date(60),
            resolution_source="https://arxiv.org/",
            predicted_outcome="occurred",
            baseline_method="base_rate",
            expected_msg="no threshold",
        ),
        # Past date
        dict(
            title="arXiv cs.AI monthly submissions exceed 1500",
            indicator="arXiv cs.AI monthly submissions",
            threshold_value=1500,
            threshold_unit="papers",
            threshold_direction=">=",
            resolution_date="2020-01-01",
            resolution_source="https://arxiv.org/",
            predicted_outcome="occurred",
            baseline_method="base_rate",
            expected_msg="date too close",
        ),
        # Date < 7 days ahead
        dict(
            title="arXiv cs.AI monthly submissions exceed 1500",
            indicator="arXiv cs.AI monthly submissions",
            threshold_value=1500,
            threshold_unit="papers",
            threshold_direction=">=",
            resolution_date=_future_date(3),
            resolution_source="https://arxiv.org/",
            predicted_outcome="occurred",
            baseline_method="base_rate",
            expected_msg="date too close",
        ),
        # No resolution source
        dict(
            title="arXiv cs.AI monthly submissions exceed 1500",
            indicator="arXiv cs.AI monthly submissions",
            threshold_value=1500,
            threshold_unit="papers",
            threshold_direction=">=",
            resolution_date=_future_date(60),
            resolution_source="tbd",
            predicted_outcome="occurred",
            baseline_method="base_rate",
            expected_msg="no resolution source",
        ),
        # Unmeasurable indicator
        dict(
            title="AI advances substantially next year",
            indicator="AI progress",
            threshold_value=1,
            threshold_unit="level",
            threshold_direction=">=",
            resolution_date=_future_date(60),
            resolution_source="https://arxiv.org/",
            predicted_outcome="occurred",
            baseline_method="base_rate",
            expected_msg="indicator not measurable",
        ),
        # LLM assessed without model_digest and prompt_hash
        dict(
            title="arXiv cs.AI monthly submissions exceed 1500",
            indicator="arXiv cs.AI monthly submissions",
            threshold_value=1500,
            threshold_unit="papers",
            threshold_direction=">=",
            resolution_date=_future_date(60),
            resolution_source="https://arxiv.org/",
            predicted_outcome="occurred",
            baseline_method="base_rate",
            assessed_by="llm",
            expected_msg="model_digest",
        ),
    ]

    for case in bad_cases:
        expected = case.pop("expected_msg")
        err_msg = ""
        try:
            repo.create_claim(**case)  # type: ignore[arg-type]
        except ClaimValidationError as exc:
            err_msg = str(exc)
        assert expected in err_msg, f"Expected {expected!r} in {err_msg!r}"

    db.close()


def test_claim_immutability_and_tamper_detection_via_content_hash(
    tmp_path: Path,
) -> None:
    db = _make_temp_db(tmp_path)
    repo = ClaimRepository(db)
    claim = _create_sample_claim(repo)
    assert claim["integrity_ok"] is True

    upd_failed = False
    try:
        repo.update_claim(claim["id"], threshold_value=9999.0)
    except ClaimImmutabilityError:
        upd_failed = True
    assert upd_failed

    del_failed = False
    try:
        repo.delete_claim(claim["id"])
    except ClaimImmutabilityError:
        del_failed = True
    assert del_failed

    # Tamper detection on content_hash
    tampered = dict(claim)
    tampered["threshold_value"] = 9999.0
    assert verify_claim_content_hash(tampered) is False
    db.close()


def test_migration_007_preserves_scenario_defaults_on_copy_of_real_db(
    tmp_path: Path,
) -> None:
    real_db = Path("data/oasios.db")
    if not real_db.exists():
        return
    tmp_path.mkdir(parents=True, exist_ok=True)
    copy_db = tmp_path / "oasios_copy_007.db"
    shutil.copy2(real_db, copy_db)

    db_before = Database(copy_db)
    before_titles = {
        r["id"]: (r["title"], r["narrative"], r["status"])
        for r in db_before.fetchall(
            "SELECT id, title, narrative, status FROM scenarios"
        )
    }
    db_before.close()

    db = Database(copy_db)
    applied = db.migrate()
    assert (
        7 in applied
        or db.fetchone(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='forecast_claims'"
        )
        is not None
    )

    rows = db.fetchall(
        "SELECT id, title, narrative, status, epistemic_status, assessed_by FROM scenarios"
    )
    assert len(rows) == len(before_titles)
    for r in rows:
        assert r["epistemic_status"] == "imagined"
        assert r["assessed_by"] == "llm"
        assert (r["title"], r["narrative"], r["status"]) == before_titles[r["id"]]
    db.close()


def test_cli_claims_lifecycle_and_dashboard_overview(tmp_path: Path, capsys) -> None:
    tmp_path.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "cli_claims.db"
    res_date = _future_date(30)

    rc_add = cli_main(
        [
            "claims",
            "add",
            "--title",
            "SWE-bench Verified open-weight score >= 75%",
            "--indicator",
            "SWE-bench Verified top open-weight score",
            "--threshold-value",
            "75",
            "--threshold-unit",
            "percent",
            "--threshold-direction",
            ">=",
            "--resolution-date",
            res_date,
            "--resolution-source",
            "https://www.swebench.com/",
            "--predicted-outcome",
            "occurred",
            "--predicted-probability",
            "0.6",
            "--baseline-method",
            "last_value",
            "--baseline-value",
            "62.4",
            "--assessed-by",
            "human_expert",
            "--created-by",
            "mike",
            "--db-path",
            str(db_path),
        ]
    )
    assert rc_add == 0
    added = json.loads(capsys.readouterr().out)
    cid = added["id"]
    assert added["integrity_ok"] is True

    rc_list = cli_main(
        ["claims", "list", "--status", "open", "--db-path", str(db_path)]
    )
    assert rc_list == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["counts"]["open"] == 1

    # Check due with a future as-of date
    rc_due = cli_main(
        ["claims", "due", "--as-of", _future_date(31), "--db-path", str(db_path)]
    )
    assert rc_due == 0
    due_out = json.loads(capsys.readouterr().out)
    assert due_out["count"] == 1

    rc_show = cli_main(["claims", "show", cid, "--db-path", str(db_path)])
    assert rc_show == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["id"] == cid

    rc_res = cli_main(
        [
            "claims",
            "resolve",
            cid,
            "--outcome",
            "occurred",
            "--observed-value",
            "76.2",
            "--source-url",
            "https://www.swebench.com/",
            "--recorded-by",
            "mike",
            "--db-path",
            str(db_path),
        ]
    )
    assert rc_res == 0
    resolved = json.loads(capsys.readouterr().out)
    assert resolved["outcome"] == "occurred"

    ctx = open_services(db_path=str(db_path), with_ollama=False)
    try:
        ov = load_claims_overview(ctx)
        assert ov["counts"] == {"total": 1, "open": 0, "due": 0, "resolved": 1}
    finally:
        ctx.close()
