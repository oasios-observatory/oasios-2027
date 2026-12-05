"""Tests for modular single-page and full PDF report generation."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.pdf_report import REPORT_SECTIONS, generate_pdf_report
import main as oasios_main


def test_generate_single_section_and_full_pdf_reports(tmp_path):
    fixture_db = ROOT / "data" / "fixture_oasios.db"
    assert fixture_db.exists()

    # 1. Single-page PDFs for each section
    for sec in ("scenarios", "signals"):
        out_pdf = tmp_path / f"{sec}.pdf"
        res = generate_pdf_report(out_pdf, db_path=fixture_db, sections=[sec])
        assert res.exists()
        raw = res.read_bytes()
        assert raw.startswith(b"%PDF-")
        assert len(raw) > 2000

    # 2. Full Observatory PDF via main.py CLI
    full_pdf = tmp_path / "full_report.pdf"
    rc = oasios_main.main([
        "report",
        "--section",
        "full",
        "--output",
        str(full_pdf),
        "--db-path",
        str(fixture_db),
    ])
    assert rc == 0
    assert full_pdf.exists()
    raw_full = full_pdf.read_bytes()
    assert raw_full.startswith(b"%PDF-")
    assert len(raw_full) > 5000
    assert len(REPORT_SECTIONS) == 6
