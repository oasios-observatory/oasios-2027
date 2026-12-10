"""Tests for Session 27: Stronger PDF report, metric registry, findings engine, deltas, and determinism."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import main as oasios_main
from analysis import chart_builders as cb
from analysis.metric_registry import (
    find_pending_definitions,
    format_how_to_read_box,
    load_metric_registry,
)
from analysis.pdf_charts import render_chart_to_matplotlib
from analysis.pdf_report import REPORT_TYPES, generate_pdf_report
from analysis.report_findings import FINDINGS_FOOTER, evaluate_report_findings
from interface import open_services


def _extract_pdf_text(pdf_path: Path) -> str:
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(pdf_path))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    except ImportError:
        pass
    try:
        import pdfplumber  # type: ignore

        with pdfplumber.open(str(pdf_path)) as pdf:
            return "\n".join((page.extract_text() or "") for page in pdf.pages)
    except ImportError:
        pass
    try:
        import pypdfium2 as pdfium  # type: ignore

        doc = pdfium.PdfDocument(str(pdf_path))
        return "\n".join(
            doc[i].get_textpage().get_text_range() for i in range(len(doc))
        )
    except ImportError:
        pass
    try:
        import shutil
        import subprocess

        if shutil.which("pdftotext"):
            return subprocess.check_output(
                ["pdftotext", str(pdf_path), "-"],
                text=True,
                stderr=subprocess.DEVNULL,
            )
    except Exception:
        pass
    pytest.skip(
        "No PDF text extractor (pypdf, pdfplumber, pypdfium2, pdftotext) installed"
    )


def test_metric_registry_pending_definitions_and_how_to_read() -> None:
    reg = load_metric_registry()
    assert "signals_count" in reg
    todo_reg = {
        **reg,
        "synthetic_todo": {
            "id": "synthetic_todo",
            "name": "Synthetic TODO",
            "definition": "TODO",
            "how_to_read": "TODO",
        },
    }
    pending = find_pending_definitions(
        ["signals_count", "synthetic_todo", "nonexistent_metric"], registry=todo_reg
    )
    assert "signals_count" not in pending
    assert "synthetic_todo" in pending
    assert "nonexistent_metric" in pending

    box = format_how_to_read_box(
        ["signals_count", "synthetic_todo", "nonexistent_metric"], registry=todo_reg
    )
    assert "Definition pending" in box["text"]
    assert "synthetic_todo" in box["pending_definitions"]


def test_chart_builders_return_spec_and_matplotlib_empty_state() -> None:
    res = cb.build_collection_coverage_heatmap({}, {"scope": "reviewed-only"})
    assert res["status"] == "insufficient_data"
    assert isinstance(res.get("spec"), dict)
    assert res["spec"]["chart_type"] == "insufficient_data"
    fig, alt = render_chart_to_matplotlib(res)
    assert fig is not None
    assert "insufficient data" in alt.lower()
    import matplotlib.pyplot as plt

    plt.close(fig)


def test_report_types_cli_and_api_and_structure(tmp_path: Path) -> None:
    fixture_db = Path(__file__).resolve().parents[1] / "data" / "fixture_oasios.db"
    assert fixture_db.exists()

    for rtype in ("monitoring", "study", "full"):
        out_pdf = tmp_path / f"report_{rtype}.pdf"
        rc = oasios_main.main(
            [
                "report",
                "--type",
                rtype,
                "--output",
                str(out_pdf),
                "--db-path",
                str(fixture_db),
                "--allow-dirty",
                "--allow-pending-definitions",
            ]
        )
        assert rc == 0
        assert out_pdf.exists()
        txt = _extract_pdf_text(out_pdf)
        assert "Table of Contents" in txt
        assert "How to Read This Report" in txt
        assert "Executive Summary & Data-Quality Findings" in txt
        assert FINDINGS_FOOTER in txt
        assert "Appendix A: Metric Dictionary" in txt
        assert "Appendix D: Glossary Excerpt" in txt
        assert "Definition pending" in txt
        assert "Not Yet Available" in txt or "How to read this:" in txt
        assert "Page 1 of " in txt
        assert "validated" not in txt.lower()
        assert len(REPORT_TYPES[rtype]) >= 7

    # Also test full-corpus scope via API
    out_all = tmp_path / "report_all.pdf"
    generate_pdf_report(
        out_all,
        db_path=fixture_db,
        report_type="monitoring",
        reviewed_only=False,
        allow_dirty=True,
        allow_pending_definitions=True,
    )
    assert "full_corpus" in _extract_pdf_text(out_all)


def test_determinism_same_snapshot_and_commit(tmp_path: Path) -> None:
    db_path = tmp_path / "det.db"
    ctx = open_services(db_path=db_path, with_ollama=False)
    try:
        ctx.signals.create(
            title="Deterministic Signal",
            source_name="arxiv",
            classification="capability_scaling",
            relevance_score=0.9,
            classification_confidence=0.9,
            review_status_at_collection="reviewed",
        )
        snap = ctx.snapshots.create_snapshot(
            label="det-snap",
            snapshots_dir=tmp_path / "snaps",
        )
        snap_id = str(snap["id"])
    finally:
        ctx.close()

    pdf1 = tmp_path / "run1.pdf"
    pdf2 = tmp_path / "run2.pdf"
    generate_pdf_report(
        pdf1,
        db_path=db_path,
        report_type="monitoring",
        snapshot_id=snap_id,
        allow_dirty=True,
        allow_pending_definitions=True,
    )
    generate_pdf_report(
        pdf2,
        db_path=db_path,
        report_type="monitoring",
        snapshot_id=snap_id,
        allow_dirty=True,
        allow_pending_definitions=True,
    )
    assert _extract_pdf_text(pdf1) == _extract_pdf_text(pdf2)


def test_findings_engine_planted_vs_clean_and_delta_tracking(tmp_path: Path) -> None:
    db_path = tmp_path / "findings.db"
    ctx = open_services(db_path=db_path, with_ollama=False)
    try:
        # Plant 22% unclassified (2 of 9)
        for i in range(9):
            ctx.signals.create(
                title=f"Sig {i}",
                source_name="arxiv" if i % 2 == 0 else "github",
                classification="unclassified" if i < 2 else "capability_scaling",
                relevance_score=0.8,
                classification_confidence=0.8,
                review_status_at_collection="reviewed",
            )
        # Plant 9-day stale collection gap and missing terms_url on a reviewed source
        old_ts = (datetime.now(timezone.utc) - timedelta(days=9)).isoformat()
        with ctx.database.transaction():
            ctx.database.execute("""
                INSERT OR REPLACE INTO source_registry (
                    source_id, display_name, access_class, reviewed, terms_url, notes
                ) VALUES ('planted_src', 'Planted', 'OPEN', 1, '', '')
                """)
            ctx.database.execute(
                """
                INSERT INTO collection_runs (
                    run_id, source_id, started_at, ended_at, items_fetched, items_kept,
                    review_status_at_run, access_class_at_run
                ) VALUES ('run_old', 'planted_src', ?, ?, 5, 5, 'reviewed', 'OPEN')
                """,
                (old_ts, old_ts),
            )

        res = evaluate_report_findings(ctx, reviewed_only=True)
        fids = {f["id"] for f in res["findings"]}
        assert "unclassified_share_high" in fids
        assert "collection_stale" in fids
        assert "registry_missing_terms_url" in fids

        # Generate first monitoring report -> baseline
        p1 = tmp_path / "m1.pdf"
        generate_pdf_report(
            p1,
            ctx=ctx,
            report_type="monitoring",
            allow_dirty=True,
            allow_pending_definitions=True,
        )
        txt1 = _extract_pdf_text(p1)
        assert "No previous report found for this scope; baseline established." in txt1

        # Clean the planted issues and generate second report -> resolved findings appear in delta
        with ctx.database.transaction():
            ctx.database.execute(
                "UPDATE signals SET classification = 'capability_scaling' WHERE classification = 'unclassified'"
            )
            ctx.database.execute(
                "UPDATE source_registry SET terms_url = 'https://example.org/terms', notes = 'ok' WHERE reviewed = 1"
            )
            now_ts = datetime.now(timezone.utc).isoformat()
            ctx.database.execute(
                "UPDATE collection_runs SET started_at = ?, ended_at = ? WHERE run_id = 'run_old'",
                (now_ts, now_ts),
            )

        res_clean = evaluate_report_findings(ctx, reviewed_only=True)
        clean_fids = {f["id"] for f in res_clean["findings"]}
        assert "unclassified_share_high" not in clean_fids
        assert "collection_stale" not in clean_fids
        assert "registry_missing_terms_url" not in clean_fids

        p2 = tmp_path / "m2.pdf"
        generate_pdf_report(
            p2,
            ctx=ctx,
            report_type="monitoring",
            allow_dirty=True,
            allow_pending_definitions=True,
        )
        txt2 = _extract_pdf_text(p2)
        assert "Compared against previous report" in txt2
        assert "unclassified_share_high" in txt2
    finally:
        ctx.close()


def test_no_llm_calls_in_report_modules() -> None:
    report_files = [
        "analysis/pdf_report.py",
        "analysis/pdf_report_sections.py",
        "analysis/pdf_charts.py",
        "analysis/report_findings.py",
        "analysis/metric_registry.py",
    ]
    llm_pat = re.compile(r"\b(OllamaClient|generate_narrative|ollama_client)\b")
    for rel in report_files:
        text = Path(rel).read_text(encoding="utf-8")
        assert not llm_pat.search(text), f"Unexpected LLM reference in {rel}"
