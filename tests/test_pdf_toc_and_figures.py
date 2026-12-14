"""Tests for PDF TOC page alignment, sequential figure numbering, tornado parity, and stress-test scheme labeling."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from pypdf import PdfReader

from analysis.evidence_sensitivity import compare_reviewed_vs_full_sensitivity
from analysis.pdf_report import generate_pdf_report
from analysis.report_findings import evaluate_report_findings
from interface import open_services


def _copy_fixture_db(tmp_path: Path, name: str = "fixture_copy.db") -> Path:
    src = Path("data/fixture_oasios.db")
    assert src.exists(), "data/fixture_oasios.db is required for fixture PDF tests"
    dst = tmp_path / name
    shutil.copy2(src, dst)
    return dst


def _parse_toc_entries(reader: PdfReader) -> list[tuple[str, str, int]]:
    entries: list[tuple[str, str, int]] = []
    in_toc = False
    for page in reader.pages:
        txt = page.extract_text() or ""
        lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
        for ln in lines:
            if ln == "Table of Contents":
                in_toc = True
                continue
            if not in_toc:
                continue
            if ln.startswith("How to Read This Report"):
                in_toc = False
                break
            m = re.match(r"^(Section|Table|Figure)\s+(.+?)\s+(\d+)$", ln)
            if m:
                entries.append((m.group(1), m.group(2).strip(), int(m.group(3))))
    return entries


def test_pdf_toc_pages_and_sequential_figures_on_fixture_db(tmp_path: Path) -> None:
    db_path = _copy_fixture_db(tmp_path, "fixture_toc.db")
    out_pdf = tmp_path / "fixture_report.pdf"
    ctx = open_services(str(db_path), with_ollama=False)
    try:
        generate_pdf_report(out_pdf, ctx=ctx, allow_dirty=True)
    finally:
        ctx.close()

    reader = PdfReader(str(out_pdf))
    toc_entries = _parse_toc_entries(reader)
    assert len(toc_entries) >= 10

    page_texts = [(i + 1, p.extract_text() or "") for i, p in enumerate(reader.pages)]

    # Assert every TOC entry's page matches the page where its heading appears
    for kind, title, toc_page in toc_entries:
        assert 1 <= toc_page <= len(page_texts)
        target_text = page_texts[toc_page - 1][1]
        if kind == "Section":
            if title.startswith("Appendix "):
                needle = title.split(":", 1)[0]
            elif title == "Not Yet Available":
                needle = "Not Yet Available"
            elif title == "How to Read This Report":
                needle = "How to Read This Report"
            elif title == "Executive Summary & Data-Quality Findings":
                needle = "Executive Summary"
            else:
                needle = f"Section: {title}"
            assert (
                needle in target_text
            ), f"TOC Section '{title}' expected on p.{toc_page}, not found in page text"
        elif kind == "Table":
            t_num = title.split(".", 1)[0].strip()
            assert (
                f"Table {t_num}:" in target_text
            ), f"TOC Table '{title}' expected on p.{toc_page}"
        elif kind == "Figure":
            f_num = title.split(".", 1)[0].strip()
            assert (
                f"Figure {f_num}:" in target_text
            ), f"TOC Figure '{title}' expected on p.{toc_page}"

    # Assert figure numbers in TOC and body are unique and strictly sequential 1..N
    toc_fig_nums = [
        int(title.split(".", 1)[0].strip())
        for kind, title, _ in toc_entries
        if kind == "Figure"
    ]
    assert toc_fig_nums == list(range(1, len(toc_fig_nums) + 1))

    body_fig_nums: list[int] = []
    for pnum, txt in page_texts:
        for ln in txt.splitlines():
            s = ln.strip()
            assert not s.startswith(
                "Visualization"
            ), f"Unconverted Visualization heading on p.{pnum}: {s}"
            m = re.match(r"^Figure\s+(\d+):\s*(.+)$", s)
            if m:
                assert not m.group(2).startswith(
                    "Visualization"
                ), f"Double prefix in figure caption on p.{pnum}: {s}"
                body_fig_nums.append(int(m.group(1)))

    assert body_fig_nums == list(range(1, len(body_fig_nums) + 1))
    assert body_fig_nums == toc_fig_nums


def test_tornado_chart_and_table_share_exact_rows_and_caption(tmp_path: Path) -> None:
    db_path = _copy_fixture_db(tmp_path, "fixture_tornado.db")
    out_pdf = tmp_path / "fixture_tornado.pdf"
    ctx = open_services(str(db_path), with_ollama=False)
    try:
        sens = compare_reviewed_vs_full_sensitivity(
            ctx.signals.get_all(include_excluded=False, reviewed_only=False),
            ctx.scenarios.get_all(include_excluded=False),
            target_model="Gemma3:4b",
        )["full_corpus"]
        tornado = sens.get("tornado_rows") or []

        def _norm_d(r: dict) -> float:
            if r.get("normalized_delta") is not None:
                return float(r["normalized_delta"])
            span = float(r.get("parameter_range") or 1.0)
            return float(r.get("mean_delta") or 0.0) / (span if span > 0 else 1.0)

        expected_top = sorted(tornado, key=lambda r: abs(_norm_d(r)), reverse=True)[:10]
        assert len(expected_top) == 10

        generate_pdf_report(out_pdf, ctx=ctx, reviewed_only=False, allow_dirty=True)
    finally:
        ctx.close()

    reader = PdfReader(str(out_pdf))
    full_text = "\n".join((p.extract_text() or "") for p in reader.pages)
    assert "deterministic normalized influence-model deltas" in full_text

    # Every plotted bar in expected_top must appear as a row in the tornado table
    for r in expected_top:
        cat_prefix = str(r["classification"])[:20]
        param_leaf = str(r["parameter"]).split(".")[-1]
        assert cat_prefix in full_text, f"Missing tornado table category {cat_prefix}"
        assert param_leaf in full_text, f"Missing tornado table parameter {param_leaf}"


def test_stress_test_latest_run_and_scheme_mismatch_finding(tmp_path: Path) -> None:
    db_path = _copy_fixture_db(tmp_path, "fixture_stress.db")
    out_pdf = tmp_path / "fixture_stress.pdf"
    ctx = open_services(str(db_path), with_ollama=False)
    try:
        # Insert an older k=3 run and a newer k=5 run; analysis k on fixture is != 5
        for rid, ts, k in [
            ("old-run-11111111", "2026-12-01T10:00:00Z", 3),
            ("new-run-22222222", "2026-12-07T17:06:18Z", 5),
        ]:
            for idx in range(k):
                ctx.wildcards.record_wildcard_run(
                    {
                        "run_id": rid,
                        "archetype_id": f"archetype_{idx}",
                        "wildcard_id": f"wc_{idx}",
                        "original_parameters": {"horizon_years": 10},
                        "perturbed_parameters": {"horizon_years": 12},
                        "coherence_status": "coherent",
                        "validator_valid": True,
                        "validator_errors": [],
                        "matrix_version": "example-0.1",
                        "created_at": ts,
                    }
                )

        f_res = evaluate_report_findings(ctx, reviewed_only=True)
        fids = {f["id"] for f in f_res["findings"]}
        assert "stress_test_archetype_scheme_mismatch" in fids

        generate_pdf_report(out_pdf, ctx=ctx, allow_dirty=True)
    finally:
        ctx.close()

    reader = PdfReader(str(out_pdf))
    full_text = "\n".join((p.extract_text() or "") for p in reader.pages)
    assert "run_id=new-run-" in full_text
    assert "old-run-" not in full_text
    assert "archetype scheme: k=5" in full_text
    assert "archetype_4" in full_text


def test_pdf_report_cover_and_appendix_include_provenance_versions(
    tmp_path: Path,
) -> None:
    from core.version import APP_VERSION

    db_path = _copy_fixture_db(tmp_path, "fixture_prov.db")
    out_pdf = tmp_path / "fixture_prov.pdf"
    ctx = open_services(str(db_path), with_ollama=False)
    try:
        generate_pdf_report(out_pdf, ctx=ctx, allow_dirty=True)
    finally:
        ctx.close()

    reader = PdfReader(str(out_pdf))
    cover_text = reader.pages[0].extract_text() or ""
    assert f"v{APP_VERSION}" in cover_text
    assert "Influence Model" in cover_text
    assert "Consistency Matrix" in cover_text
    assert "Prompt Version(s)" in cover_text
    assert "migration 025" in cover_text

    appendix_c_pages = [
        p.extract_text() or ""
        for p in reader.pages
        if "Appendix C: Versions & Provenance" in (p.extract_text() or "")
        and "Component" in (p.extract_text() or "")
    ]
    assert len(appendix_c_pages) == 1
    app_c_text = appendix_c_pages[0]
    assert f"v{APP_VERSION}" in app_c_text
    assert "Influence Model" in app_c_text
    assert "Consistency Matrix" in app_c_text
    assert "Prompt Version(s)" in app_c_text
    assert "migration 025" in app_c_text
