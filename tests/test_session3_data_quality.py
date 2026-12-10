"""Session 3 tests: publication_date normalization, backfill, health/mark-abandoned, Next Actions count, and example matrix warnings."""

from __future__ import annotations

import csv
import logging
import shutil
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

from analysis.report_findings import evaluate_report_findings
from interface import open_services
from main import _cmd_health, _cmd_mark_abandoned
from parameter_engine.consistency_matrix import (
    EXAMPLE_MATRIX_LABEL,
    is_example_matrix_version,
)
from signal_intelligence.connectors.base import normalize_publication_date
from signal_intelligence.connectors.feeds import FeedConnector
from tools.backfill_publication_dates import backfill_publication_dates

ROOT = Path(__file__).resolve().parent.parent


def test_normalize_publication_date_iso_rfc822_offsets_empty_garbage(caplog):
    # ISO 8601 UTC / date-only / offsets
    assert (
        normalize_publication_date("2026-10-21T12:00:20Z")
        == "2026-10-21T12:00:20+00:00"
    )
    assert normalize_publication_date("2026-10-21") == "2026-10-21T00:00:00+00:00"
    assert (
        normalize_publication_date("2026-10-21T14:00:20+02:00")
        == "2026-10-21T12:00:20+00:00"
    )
    assert (
        normalize_publication_date("2026-10-21T08:00:20-04:00")
        == "2026-10-21T12:00:20+00:00"
    )

    # RFC-822
    assert (
        normalize_publication_date("Wed, 21 Oct 2026 12:00:20 GMT")
        == "2026-10-21T12:00:20+00:00"
    )
    assert (
        normalize_publication_date("Wed, 21 Oct 2026 14:00:20 +0200")
        == "2026-10-21T12:00:20+00:00"
    )

    # Empty values -> "", no warning
    with caplog.at_level(logging.WARNING):
        assert normalize_publication_date(None) == ""
        assert normalize_publication_date("") == ""
        assert normalize_publication_date("   ") == ""
    assert not caplog.records

    # Garbage -> "", with warning, never guessed
    for bad in ("not-a-date", "yesterday", "2026-13-45"):
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            assert normalize_publication_date(bad, source="test_feed") == ""
        assert any(
            "Unparseable publication_date" in r.getMessage() for r in caplog.records
        )


def test_feed_connector_normalizes_publication_dates(caplog):
    xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>Test</title>
      <item>
        <title>RFC822 Item</title>
        <link>https://example.org/1</link>
        <description>Valid RFC-822 date item.</description>
        <pubDate>Wed, 21 Oct 2026 12:00:20 GMT</pubDate>
      </item>
      <item>
        <title>Garbage Date Item</title>
        <link>https://example.org/2</link>
        <description>Garbage date item.</description>
        <pubDate>sometime last week</pubDate>
      </item>
    </channel></rss>
    """
    feed = FeedConnector(min_request_interval=0.0, respect_robots=False)
    with caplog.at_level(logging.WARNING):
        items = feed.parse_feed_xml(xml, feed_url="https://example.org/rss.xml")
    assert len(items) == 2
    assert items[0].published_at == "2026-10-21T12:00:20+00:00"
    assert items[1].published_at == ""
    assert any("Unparseable publication_date" in r.getMessage() for r in caplog.records)


def test_backfill_publication_dates_dry_run_and_apply_on_fixture_copy(tmp_path):
    fixture_src = ROOT / "data" / "fixture_oasios.db"
    tmp_db = tmp_path / "fixture_copy.db"
    shutil.copy2(fixture_src, tmp_db)

    conn = sqlite3.connect(str(tmp_db))
    conn.execute("""
        INSERT INTO signals (id, title, content, source_name, publication_date, signal_type, classification)
        VALUES
          ('sig-iso', 'ISO', 'content 1', 'arxiv', '2026-10-21T12:00:20+00:00', 'research', 'capability'),
          ('sig-rfc', 'RFC', 'content 2', 'tech_feed', 'Wed, 21 Oct 2026 12:00:20 GMT', 'research', 'capability'),
          ('sig-empty', 'Empty', 'content 3', 'arxiv', '', 'research', 'unclassified'),
          ('sig-bad', 'Bad', 'content 4', 'tech_feed', 'not-a-date', 'research', 'unclassified')
        """)
    conn.commit()
    conn.close()

    # Dry-run by default: no DB writes, no backup
    dry = backfill_publication_dates(tmp_db)
    assert dry["dry_run"] is True
    assert dry["backup_path"] is None
    assert dry["will_update"] == 2
    assert dry["updated"] == 0

    conn = sqlite3.connect(str(tmp_db))
    rfc_before = conn.execute(
        "SELECT publication_date FROM signals WHERE id = 'sig-rfc'"
    ).fetchone()[0]
    conn.close()
    assert rfc_before == "Wed, 21 Oct 2026 12:00:20 GMT"

    # Apply: creates backup + CSV log + normalizes rows
    res = backfill_publication_dates(tmp_db, apply=True)
    assert res["dry_run"] is False
    assert res["updated"] == 2
    assert res["backup_path"] and Path(res["backup_path"]).exists()
    assert res["csv_log_path"] and Path(res["csv_log_path"]).exists()

    with Path(res["csv_log_path"]).open("r", encoding="utf-8", newline="") as fh:
        csv_rows = list(csv.DictReader(fh))
    by_id = {r["id"]: r for r in csv_rows}
    assert by_id["sig-rfc"]["old_publication_date"] == "Wed, 21 Oct 2026 12:00:20 GMT"
    assert by_id["sig-rfc"]["new_publication_date"] == "2026-10-21T12:00:20+00:00"
    assert by_id["sig-bad"]["old_publication_date"] == "not-a-date"
    assert by_id["sig-bad"]["new_publication_date"] == ""

    conn = sqlite3.connect(str(tmp_db))
    rfc_after = conn.execute(
        "SELECT publication_date FROM signals WHERE id = 'sig-rfc'"
    ).fetchone()[0]
    bad_after = conn.execute(
        "SELECT publication_date FROM signals WHERE id = 'sig-bad'"
    ).fetchone()[0]
    conn.close()
    assert rfc_after == "2026-10-21T12:00:20+00:00"
    assert bad_after == ""


def test_health_stale_running_and_mark_abandoned_confirmation(tmp_path, monkeypatch):
    tmp_db = tmp_path / "health.db"
    shutil.copy2(ROOT / "data" / "fixture_oasios.db", tmp_db)

    old_ts = (datetime.now(timezone.utc) - timedelta(hours=72)).isoformat()
    recent_ts = datetime.now(timezone.utc).isoformat()

    conn = sqlite3.connect(str(tmp_db))
    conn.execute(
        """
        INSERT INTO experiments (id, name, generation_method, status, created_at, updated_at, started_at)
        VALUES
          ('exp-stale', 'UI Experiment', 'speculative', 'running', ?, ?, ?),
          ('exp-active', 'Active Experiment', 'speculative', 'running', ?, ?, ?)
        """,
        (old_ts, old_ts, old_ts, recent_ts, recent_ts, recent_ts),
    )
    conn.execute(
        """
        INSERT INTO run_checkpoints (experiment_id, scenario_index, status, updated_at)
        VALUES ('exp-active', 0, 'completed', ?)
        """,
        (recent_ts,),
    )
    conn.commit()
    conn.close()

    report = _cmd_health(str(tmp_db), check_ollama=False, stale_hours=24.0)
    stale_ids = [s["id"] for s in report["stale_running_experiments"]]
    assert "exp-stale" in stale_ids
    assert "exp-active" not in stale_ids
    assert (
        report["stale_running_experiments"][0]["suggested_command"]
        == "python main.py mark-abandoned exp-stale"
    )

    # Health must never auto-change status
    conn = sqlite3.connect(str(tmp_db))
    st_after_health = conn.execute(
        "SELECT status FROM experiments WHERE id = 'exp-stale'"
    ).fetchone()[0]
    conn.close()
    assert st_after_health == "running"

    # Declining confirmation aborts without changing status
    monkeypatch.setattr("builtins.input", lambda _prompt: "n")
    code_abort, payload_abort = _cmd_mark_abandoned(
        "exp-stale", str(tmp_db), assume_yes=False
    )
    assert code_abort == 1
    assert payload_abort["status"] == "aborted"

    # Confirming updates status to cancelled
    monkeypatch.setattr("builtins.input", lambda _prompt: "y")
    code_ok, payload_ok = _cmd_mark_abandoned(
        "exp-stale", str(tmp_db), assume_yes=False
    )
    assert code_ok == 0
    assert payload_ok["new_status"] == "cancelled"


def test_evaluate_report_findings_includes_unclassified_signal_count(tmp_path):
    tmp_db = tmp_path / "findings.db"
    shutil.copy2(ROOT / "data" / "fixture_oasios.db", tmp_db)

    conn = sqlite3.connect(str(tmp_db))
    for i in range(5):
        cls = "unclassified" if i < 2 else "capability"
        conn.execute(
            """
            INSERT INTO signals (id, title, content, source_name, signal_type, classification, review_status_at_collection)
            VALUES (?, ?, 'body', 'arxiv', 'research', ?, 'reviewed')
            """,
            (f"sig-{i}", f"Title {i}", cls),
        )
    conn.commit()
    conn.close()

    ctx = open_services(db_path=str(tmp_db), with_ollama=False)
    try:
        res = evaluate_report_findings(ctx, reviewed_only=True)
    finally:
        ctx.close()

    assert res["metrics_snapshot"]["unclassified_count"] == 2
    actions_text = " ".join(a["action"] for a in res["next_actions"])
    assert "2 unclassified signal(s)" in actions_text


def test_example_matrix_label_in_ui_and_pdf(tmp_path):
    assert is_example_matrix_version("example-0.1") is True
    assert is_example_matrix_version("v2") is False

    tmp_db = tmp_path / "matrix_label.db"
    shutil.copy2(ROOT / "data" / "fixture_oasios.db", tmp_db)

    conn = sqlite3.connect(str(tmp_db))
    conn.execute("""
        INSERT INTO wildcard_runs (
            id, run_id, wildcard_id, scenario_id, archetype_id,
            original_parameters_json, perturbed_parameters_json,
            coherence_status, matrix_version, validator_valid
        )
        VALUES ('wcr-1', 'run-1', 'wc-1', NULL, 'arch-1', '{}', '{}', 'coherent', 'example-0.1', 1)
        """)
    conn.commit()
    conn.close()

    ctx = open_services(db_path=str(tmp_db), with_ollama=False)
    try:
        # 1. Wildcards UI view
        from interface import consistency_view, wildcards_view

        fake_st_wc = MagicMock()
        fake_st_wc.button.return_value = False
        fake_st_wc.checkbox.return_value = False
        fake_st_wc.text_input.return_value = ""
        import sys

        old_st = sys.modules.get("streamlit")
        sys.modules["streamlit"] = fake_st_wc
        try:
            wildcards_view.render(ctx)
            wc_warnings = [
                str(c.args[0]) for c in fake_st_wc.warning.call_args_list if c.args
            ]
            assert any(EXAMPLE_MATRIX_LABEL in w for w in wc_warnings)

            # 2. Consistency UI view (default config/consistency_matrix.yaml has example-0.1)
            fake_st_cm = MagicMock()
            fake_st_cm.columns.side_effect = lambda spec: [
                MagicMock() for _ in range(spec if isinstance(spec, int) else len(spec))
            ]
            fake_st_cm.selectbox.side_effect = lambda _lbl, opts, **_kw: opts[0]
            fake_st_cm.text_input.return_value = ""
            fake_st_cm.button.return_value = False
            sys.modules["streamlit"] = fake_st_cm
            consistency_view.render(ctx)
            cm_warnings = [
                str(c.args[0]) for c in fake_st_cm.warning.call_args_list if c.args
            ]
            assert any(EXAMPLE_MATRIX_LABEL in w for w in cm_warnings)
        finally:
            if old_st is None:
                sys.modules.pop("streamlit", None)
            else:
                sys.modules["streamlit"] = old_st

        # 3. PDF report wildcard section
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph

        from analysis.pdf_report import _build_stress_test_section

        base_styles = getSampleStyleSheet()
        styles = {
            "SectionHeading": base_styles["Heading2"],
            "Body": base_styles["BodyText"],
            "Cell": base_styles["BodyText"],
            "Header": base_styles["BodyText"],
            "TableHeader": base_styles["BodyText"],
            "TableCell": base_styles["BodyText"],
        }
        story = []
        _build_stress_test_section(ctx, story, styles)
        texts = [getattr(el, "text", "") for el in story if isinstance(el, Paragraph)]
        assert any(EXAMPLE_MATRIX_LABEL in t for t in texts)
    finally:
        ctx.close()
