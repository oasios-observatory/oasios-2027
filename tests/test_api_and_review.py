"""Tests for Session 18: Read-only REST API, token auth, rate limits, and review workflow."""

from __future__ import annotations

import io
import json
import os
import re
import uuid
from pathlib import Path
from wsgiref.util import setup_testing_defaults

from api.app import OASIOSWsgiApp
from database.database import Database


def _wsgi_call(
    app: OASIOSWsgiApp,
    method: str,
    path: str,
    *,
    query: str = "",
    token: str | None = None,
    body: dict | None = None,
) -> tuple[int, str, bytes]:
    env: dict = {}
    setup_testing_defaults(env)
    env["REQUEST_METHOD"] = method
    env["PATH_INFO"] = path
    env["QUERY_STRING"] = query
    if token is not None:
        env["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    if body is not None:
        raw = json.dumps(body).encode("utf-8")
        env["CONTENT_LENGTH"] = str(len(raw))
        env["wsgi.input"] = io.BytesIO(raw)
    else:
        env["CONTENT_LENGTH"] = "0"
        env["wsgi.input"] = io.BytesIO(b"")

    captured: dict = {}

    def _start_response(status: str, headers: list[tuple[str, str]]) -> None:
        captured["status"] = int(status.split(" ", 1)[0])
        captured["headers"] = {k.lower(): v for k, v in headers}

    chunks = app(env, _start_response)
    return (
        captured["status"],
        captured["headers"].get("content-type", ""),
        b"".join(chunks),
    )


def _seed_api_db(tmp_path: Path) -> Database:
    db_path = tmp_path / "api_test.db"
    db = Database(str(db_path))
    db.initialize()
    exp_id = str(uuid.uuid4())
    ps_id = str(uuid.uuid4())
    with db.transaction():
        db.execute(
            """
            INSERT OR IGNORE INTO source_registry (
                source_id, display_name, access_class, reviewed, review_date, reviewer,
                metadata_allowed, full_text_allowed
            ) VALUES
                ('src_open', 'Open Source', 'OPEN', 1, '2026-12-06', 'Mike', 1, 1),
                ('src_restricted', 'Restricted Source', 'CONDITIONAL', 1, '2026-12-06', 'Mike', 1, 0)
            """
        )
        db.execute(
            "INSERT INTO experiments (id, name, generation_method, random_seed, status) VALUES (?, 'api-exp', 'speculative', 42, 'completed')",
            (exp_id,),
        )
        db.execute(
            "INSERT INTO parameter_sets (id, experiment_id, generation_method, parameters_json) VALUES (?, ?, 'speculative', '{}')",
            (ps_id, exp_id),
        )
        db.execute(
            """
            INSERT INTO scenarios (
                id, experiment_id, parameter_set_id, title, summary, narrative,
                structured_data_json, generation_method, model_name, model_version,
                prompt_version, schema_version, random_seed, status, epistemic_status, assessed_by
            ) VALUES (
                'scen-1', ?, ?, 'Scenario Alpha', 'Summary', 'Narrative', '{}',
                'speculative', 'Gemma3:4b', 'sha256:abc', 'v1.1', '1.0', 42, 'validated', 'imagined', 'llm'
            )
            """,
            (exp_id, ps_id),
        )
        db.execute(
            """
            INSERT INTO signals (
                id, title, description, source_name, source_url, signal_type,
                classification, relevance_score, classification_confidence,
                content, content_hash, review_status_at_collection, excluded
            ) VALUES
                ('sig-open', 'Open Signal', 'Open desc', 'src_open', 'https://open.org/1', 'weak_signal', 'ai_capability', 0.8, 0.9, 'Full open text', 'h_open', 'reviewed', 0),
                ('sig-restr', 'Restricted Signal', 'Secret desc', 'src_restricted', 'https://restr.org/1', 'weak_signal', 'ai_capability', 0.8, 0.9, 'Restricted full text', 'h_restr', 'reviewed', 0),
                ('sig-excl', 'Excluded Signal', 'Excluded desc', 'src_open', 'https://open.org/2', 'weak_signal', 'ai_capability', 0.8, 0.9, 'Excluded', 'h_excl', 'reviewed', 1)
            """
        )
        db.execute(
            """
            INSERT INTO corpus_snapshots (
                id, label, signal_count, registry_state_hash, taxonomy_version,
                classifier_version, influence_model_version, schema_version, content_hash, file_path
            ) VALUES ('snap-1', 'v1', 2, 'rhash', 'v1', 'v1', 'v1', '1.0', 'chash', 'data/snapshots/snap1.json')
            """
        )
    return db


def test_reader_cannot_write_and_reviewer_writes_only_through_review(
    tmp_path: Path,
) -> None:
    os.environ["OASIOS_API_READER_TOKENS"] = "reader-tok-1"
    os.environ["OASIOS_API_REVIEWER_TOKENS"] = "reviewer-tok-1"
    db = _seed_api_db(tmp_path)
    try:
        app = OASIOSWsgiApp(db, rate_limit_per_min=100)

        # Unauthenticated -> 401
        code, _, _ = _wsgi_call(app, "GET", "/api/v1/scenarios")
        assert code == 401

        # Reader cannot access review queue or submit reviews -> 403
        code, _, _ = _wsgi_call(
            app, "GET", "/api/v1/review/queue", token="reader-tok-1"
        )
        assert code == 403
        code, _, _ = _wsgi_call(
            app,
            "POST",
            "/api/v1/review/scenario/scen-1",
            token="reader-tok-1",
            body={"decision": "approved", "reviewer": "Alice"},
        )
        assert code == 403

        # Neither reader nor reviewer can write to data endpoints -> 405
        code, _, _ = _wsgi_call(
            app, "POST", "/api/v1/scenarios", token="reviewer-tok-1", body={}
        )
        assert code == 405

        # Reviewer can write through review endpoints -> 200
        code, _, raw = _wsgi_call(
            app,
            "POST",
            "/api/v1/review/scenario/scen-1",
            token="reviewer-tok-1",
            body={"decision": "approved", "reviewer": "Alice", "annotation": "Checked"},
        )
        assert code == 200
        data = json.loads(raw.decode("utf-8"))
        assert data["review_decision"]["decision"] == "approved"
        assert data["review_decision"]["reviewer"] == "Alice"
    finally:
        db.close()


def test_restricted_source_fulltext_redacted(tmp_path: Path) -> None:
    os.environ["OASIOS_API_READER_TOKENS"] = "reader-tok-1"
    db = _seed_api_db(tmp_path)
    try:
        app = OASIOSWsgiApp(db, rate_limit_per_min=100)
        code, _, raw = _wsgi_call(app, "GET", "/api/v1/signals", token="reader-tok-1")
        assert code == 200
        items = {it["id"]: it for it in json.loads(raw.decode("utf-8"))["items"]}
        assert "sig-excl" not in items
        assert items["sig-open"]["content"] == "Full open text"
        assert items["sig-open"]["full_text_redacted"] is False
        assert items["sig-restr"]["content"] is None
        assert items["sig-restr"]["description"] is None
        assert items["sig-restr"]["full_text_redacted"] is True
    finally:
        db.close()


def test_every_response_includes_epistemic_status_and_snapshot_id(
    tmp_path: Path,
) -> None:
    os.environ["OASIOS_API_READER_TOKENS"] = "reader-tok-1"
    db = _seed_api_db(tmp_path)
    try:
        app = OASIOSWsgiApp(db, rate_limit_per_min=100)
        for ep in (
            "/api/v1/scenarios",
            "/api/v1/signals",
            "/api/v1/indicators",
            "/api/v1/hypotheses",
            "/api/v1/claims",
            "/api/v1/signposts",
            "/api/v1/snapshots",
        ):
            code, _, raw = _wsgi_call(app, "GET", ep, token="reader-tok-1")
            assert code == 200, f"{ep} returned {code}"
            body = json.loads(raw.decode("utf-8"))
            assert "epistemic_status" in body
            assert body["snapshot_id"] == "snap-1"
            assert "provenance" in body
            assert "pagination" in body
    finally:
        db.close()


def test_rejected_items_hidden_by_default_and_still_stored(tmp_path: Path) -> None:
    os.environ["OASIOS_API_READER_TOKENS"] = "reader-tok-1"
    os.environ["OASIOS_API_REVIEWER_TOKENS"] = "reviewer-tok-1"
    db = _seed_api_db(tmp_path)
    try:
        app = OASIOSWsgiApp(db, rate_limit_per_min=100)
        code, _, _ = _wsgi_call(
            app,
            "POST",
            "/api/v1/review/scenario/scen-1",
            token="reviewer-tok-1",
            body={
                "decision": "rejected",
                "reviewer": "Alice",
                "annotation": "Off-scope",
            },
        )
        assert code == 200

        # Default read hides rejected scenario
        code, _, raw = _wsgi_call(app, "GET", "/api/v1/scenarios", token="reader-tok-1")
        assert code == 200
        assert json.loads(raw.decode("utf-8"))["items"] == []

        # include_rejected=true shows it is still stored, not deleted
        code, _, raw2 = _wsgi_call(
            app,
            "GET",
            "/api/v1/scenarios",
            query="include_rejected=true",
            token="reader-tok-1",
        )
        assert code == 200
        assert len(json.loads(raw2.decode("utf-8"))["items"]) == 1
    finally:
        db.close()


def test_no_alignment_probability_label_exports_and_rate_limit(tmp_path: Path) -> None:
    os.environ["OASIOS_API_READER_TOKENS"] = "reader-tok-1"
    db = _seed_api_db(tmp_path)
    try:
        app = OASIOSWsgiApp(db, rate_limit_per_min=4)
        code, _, raw = _wsgi_call(app, "GET", "/api/v1/signposts", token="reader-tok-1")
        assert code == 200
        txt = raw.decode("utf-8")
        assert "indicator_alignment" in txt
        assert "probability" not in txt.lower()
        assert "likelihood" not in txt.lower()

        code, ctype, csv_bytes = _wsgi_call(
            app, "GET", "/api/v1/exports/scenarios.csv", token="reader-tok-1"
        )
        assert code == 200 and "text/csv" in ctype
        assert b"Scenario Alpha" in csv_bytes

        code, ctype, sp_bytes = _wsgi_call(
            app, "GET", "/api/v1/exports/signposts.csv", token="reader-tok-1"
        )
        assert code == 200 and "text/csv" in ctype
        assert b"indicator_alignment" in sp_bytes

        code, ctype, pdf_bytes = _wsgi_call(
            app, "GET", "/api/v1/exports/report.pdf", token="reader-tok-1"
        )
        assert code == 200 and ctype == "application/pdf"
        assert pdf_bytes.startswith(b"%PDF-")

        # 6th request within minute exceeds rate_limit_per_min=4 -> 429
        code, _, _ = _wsgi_call(app, "GET", "/api/v1/snapshots", token="reader-tok-1")
        assert code == 429
    finally:
        db.close()


def test_no_banned_terms_in_api_modules() -> None:
    banned = re.compile(r"\b(forecast\w*|predict\w*|validated)\b", re.IGNORECASE)
    for cf in (
        "api/__init__.py",
        "api/security.py",
        "api/service.py",
        "api/app.py",
        "docs/API.md",
        "database/migrations/021_review_workflow.sql",
        "database/repositories/review_repository.py",
    ):
        text = Path(cf).read_text(encoding="utf-8")
        assert not banned.search(text), f"Banned term found in {cf}"
