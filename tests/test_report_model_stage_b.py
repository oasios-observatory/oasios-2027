"""Tests for ReportModel Stage B (models, Steps 1-3 extraction, and layout validators)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from analysis.report_model import (
    REPORT_TYPE_PRESETS,
    Column,
    Figure,
    Finding,
    Kpi,
    ReportMeta,
    ReportModel,
    Section,
    Table,
    assemble_report_model,
    validate_report_model,
)
from interface import open_services
from tools.report_parity import normalize_page_text

FIXTURE_DB = Path(__file__).resolve().parents[1] / "data" / "fixture_oasios.db"


def test_assemble_report_model_from_fixture() -> None:
    ctx = open_services(str(FIXTURE_DB))
    try:
        model = assemble_report_model(ctx, report_type="full", allow_dirty=True)
    finally:
        ctx.close()

    assert model.meta.report_type == "full"
    assert model.meta.version
    assert model.population is not None
    assert model.population.total == 3
    assert model.population.well_formed == 3
    assert len(model.kpis) >= 5
    assert len(model.findings) >= 1
    assert "scenarios_report" in REPORT_TYPE_PRESETS
    assert "signals_report" in REPORT_TYPE_PRESETS
    dash = next(s for s in model.sections if s.id == "dashboard")
    assert dash.is_empty is False


def test_validate_report_model_catches_all_rule_violations() -> None:
    meta = ReportMeta(
        title="Test",
        report_type="full",
        version="0.3.0",
        git_commit="abc",
        snapshot_hash="12345678",
        scope="reviewed_only",
        reviewed_only=True,
        influence_model_version="v1.0.0",
        consistency_matrix_version="v2=2.0",
        prompt_versions="v1.1",
        schema_level="migration 025",
        generated_at=datetime.now(timezone.utc),
    )
    sec = Section(
        id="dashboard",
        title="Dashboard",
        kpis=[
            Kpi(id="dup_kpi", label="Dup", value=1, display="1", n=1),
            Kpi(id="dup_kpi", label="Dup", value=2, display="2", n=1),
        ],
        figures=[
            Figure(number=2, title="Fig A", n=-1),
        ],
        tables=[
            Table(
                title="Big Table",
                n=20,
                max_rows=2,
                columns=[Column(key="k", label="Key"), Column(key="v", label="Val")],
                rows=[["a", "same"], ["b", "same"], ["c", "diff"]],
            )
        ],
    )
    model = ReportModel(
        meta=meta,
        findings=[
            Finding(
                id="bad_ci",
                severity="caution",
                statement="CI check",
                value=0.9,
                ci_lo=0.1,
                ci_hi=0.5,
            )
        ],
        sections=[sec],
    )
    codes = {v.code for v in validate_report_model(model)}
    assert "invalid_figure_n" in codes
    assert "non_sequential_figure_numbers" in codes
    assert "table_exceeds_max_rows" in codes
    assert "identical_non_key_rows" in codes
    assert "conflicting_kpi_value" in codes
    assert "ci_bounds_invalid" in codes


def test_parity_normalizer_strips_timestamps_hashes_and_rss() -> None:
    raw = (
        "Git Commit abc1234 (dirty)\n"
        "Database SHA-256 fixture_oasios.db (fecc373f)\n"
        "Generated (UTC) 2026-12-14 10:14 UTC\n"
        "Process RSS (MB) 93.9\n"
    )
    norm = normalize_page_text(raw)
    assert "abc1234" not in norm
    assert "fecc373f" not in norm
    assert "10:14 UTC" not in norm
    assert "93.9" not in norm
