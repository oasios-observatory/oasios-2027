"""Tests for ReportModel Stage B (models, Steps 1-3 extraction, and layout validators)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import yaml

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
from analysis.report_model.builders.provenance import _read_yaml_version
from interface import open_services
from tools.report_parity import compare_against_baseline, normalize_page_text

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DB = REPO_ROOT / "data" / "fixture_oasios.db"


def test_assemble_report_model_from_fixture() -> None:
    metrics_data = yaml.safe_load(
        (REPO_ROOT / "config" / "metrics.yaml").read_text(encoding="utf-8")
    )
    thresholds_data = yaml.safe_load(
        (REPO_ROOT / "config" / "report_thresholds.yaml").read_text(encoding="utf-8")
    )
    expected_mr = f"config/metrics.yaml v{metrics_data['version']}"
    expected_th = f"config/report_thresholds.yaml v{thresholds_data['version']}"

    ctx = open_services(str(FIXTURE_DB))
    try:
        model = assemble_report_model(ctx, report_type="full", allow_dirty=True)
    finally:
        ctx.close()

    assert model.meta.report_type == "full"
    assert model.meta.version
    assert model.meta.metric_registry_version == expected_mr
    assert model.meta.thresholds_version == expected_th
    assert model.population is not None
    assert model.population.total == 3
    assert model.population.well_formed == 3
    assert len(model.kpis) >= 5
    assert len(model.findings) >= 1
    assert "scenarios_report" in REPORT_TYPE_PRESETS
    assert "signals_report" in REPORT_TYPE_PRESETS
    dash = next(s for s in model.sections if s.id == "dashboard")
    assert dash.is_empty is False


def test_read_yaml_version_handles_valid_and_failure_cases(tmp_path: Path) -> None:
    valid = tmp_path / "valid.yaml"
    valid.write_text("version: '2.3'\nitems: []\n", encoding="utf-8")
    assert _read_yaml_version(valid, "config/valid.yaml") == "config/valid.yaml v2.3"

    missing = tmp_path / "missing.yaml"
    assert _read_yaml_version(missing, "config/missing.yaml") == "unavailable"

    malformed = tmp_path / "malformed.yaml"
    malformed.write_text("version: [unclosed\n", encoding="utf-8")
    assert _read_yaml_version(malformed, "config/malformed.yaml") == "unavailable"

    no_ver = tmp_path / "no_ver.yaml"
    no_ver.write_text("items:\n  - a\n", encoding="utf-8")
    assert _read_yaml_version(no_ver, "config/no_ver.yaml") == "unavailable"

    non_mapping = tmp_path / "list.yaml"
    non_mapping.write_text("- item1\n- item2\n", encoding="utf-8")
    assert _read_yaml_version(non_mapping, "config/list.yaml") == "unavailable"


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
    assert meta.metric_registry_version == "unavailable"
    assert meta.thresholds_version == "unavailable"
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


def test_parity_normalizer_and_extractor_mismatch_refusal(tmp_path: Path) -> None:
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

    base = tmp_path / "base.json"
    base.write_text(
        json.dumps({"extractor": "pdfplumber", "pages": ["p1"]}), encoding="utf-8"
    )
    code, msgs = compare_against_baseline(["p1"], "pypdf", base)
    assert code == 3
    assert "Extractor mismatch" in msgs[0]
