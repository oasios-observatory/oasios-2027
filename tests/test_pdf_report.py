"""Tests for modular single-page and full PDF report generation."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import main as oasios_main
from analysis.pdf_report import REPORT_SECTIONS, generate_pdf_report


def test_generate_single_section_and_full_pdf_reports(tmp_path):
    fixture_db = ROOT / "data" / "fixture_oasios.db"
    assert fixture_db.exists()

    # 1. Single-page PDFs for each section
    for sec in ("scenarios", "signals"):
        out_pdf = tmp_path / f"{sec}.pdf"
        res = generate_pdf_report(
            out_pdf,
            db_path=fixture_db,
            sections=[sec],
            allow_dirty=True,
            allow_pending_definitions=True,
        )
        assert res.exists()
        raw = res.read_bytes()
        assert raw.startswith(b"%PDF-")
        assert len(raw) > 2000

    # 2. Full Observatory PDF via main.py CLI
    full_pdf = tmp_path / "full_report.pdf"
    rc = oasios_main.main(
        [
            "report",
            "--section",
            "full",
            "--output",
            str(full_pdf),
            "--db-path",
            str(fixture_db),
            "--allow-dirty",
            "--allow-pending-definitions",
        ]
    )
    assert rc == 0
    assert full_pdf.exists()
    raw_full = full_pdf.read_bytes()
    assert raw_full.startswith(b"%PDF-")
    assert len(raw_full) > 5000
    assert len(REPORT_SECTIONS) >= 6


def test_generate_filtered_scenarios_10_and_signals_100_reports(tmp_path):
    from analysis.pdf_report import (
        filter_scenarios_for_report,
        filter_signals_for_report,
    )
    from core.config_manager import ConfigManager
    from interface import open_services
    from parameter_engine.speculative_generator import SpeculativeParameterGenerator

    db_path = tmp_path / "detail_reports.db"
    ctx = open_services(db_path=db_path, with_ollama=False)
    try:
        gen = SpeculativeParameterGenerator(
            config=ConfigManager(load_environment=False)
        )
        exp = ctx.experiment_manager.create_experiment(
            name="Detail Report Exp", generation_method="speculative", random_seed=1
        )
        sig_link = ctx.signals.create(
            title="Linked Evidence Signal",
            source_name="arxiv",
            classification="capability_scaling",
            relevance_score=0.95,
            classification_confidence=0.9,
            review_status_at_collection="reviewed",
        )
        for i in range(15):
            params = gen.generate_parameters(10 + i)
            params["ai_capability_progression"]["horizon_years"] = 5 + i
            pset = ctx.parameters.create(
                experiment_id=exp["id"],
                generation_method="speculative",
                parameters=params,
                random_seed=10 + i,
            )
            sc_row = ctx.scenarios.create(
                experiment_id=exp["id"],
                parameter_set_id=pset["id"],
                generation_method="speculative",
                title=f"Scenario #{i}",
                summary=f"Summary for scenario {i}",
                narrative=f"Full narrative for scenario {i}.",
                assembled_data={
                    "scenario": {
                        "narrative_arcs": {"catalyst": f"Catalyst {i}"},
                        "implications": {"economic": f"Economic impact {i}"},
                        "wildcards": [f"Wildcard A{i}", f"Wildcard B{i}"],
                    }
                },
                model_name="Gemma3:4b",
                model_version="sha256:test",
                random_seed=10 + i,
            )
            if i in (0, 14):
                ctx.scenarios.add_signal(
                    sc_row["id"],
                    sig_link["id"],
                    relationship_description="Drives catalyst",
                )

        for i in range(120):
            ctx.signals.create(
                title=f"Signal #{i} capability",
                source_name="arxiv" if i % 2 == 0 else "openalex",
                classification=(
                    "capability_scaling" if i % 3 == 0 else "governance_and_policy"
                ),
                relevance_score=0.9 if i < 105 else 0.2,
                classification_confidence=0.85,
                collection_date="2026-12-05",
                review_status_at_collection="reviewed",
            )

        sc_default = filter_scenarios_for_report(ctx, limit=10)
        assert len(sc_default) == 10
        assert sc_default[0]["narrative_arcs"]
        assert sc_default[0]["implications"]
        assert sc_default[0]["wildcards"]
        assert sc_default[0]["created_at"]
        assert sc_default[0]["model_name"] == "Gemma3:4b"
        assert any(len(s["linked_signals"]) == 1 for s in sc_default)
        sc_filtered = filter_scenarios_for_report(
            ctx, limit=10, min_horizon=15, max_horizon=19
        )
        assert len(sc_filtered) == 5

        sig_default = filter_signals_for_report(ctx, limit=100)
        assert len(sig_default) == 100
        sig_filtered = filter_signals_for_report(
            ctx,
            limit=100,
            classification="capability_scaling",
            source_name="arxiv",
            min_relevance=0.5,
        )
        assert len(sig_filtered) > 0
        assert all(
            s["classification"] == "capability_scaling" and s["source_name"] == "arxiv"
            for s in sig_filtered
        )
    finally:
        ctx.close()

    sc_pdf = tmp_path / "scenarios_10.pdf"
    rc1 = oasios_main.main(
        [
            "report",
            "--section",
            "scenarios_detail",
            "--db-path",
            str(db_path),
            "--min-horizon",
            "8",
            "--max-horizon",
            "18",
            "--output",
            str(sc_pdf),
            "--allow-dirty",
            "--allow-pending-definitions",
        ]
    )
    assert rc1 == 0 and sc_pdf.exists() and sc_pdf.read_bytes().startswith(b"%PDF-")

    sig_pdf = tmp_path / "signals_100.pdf"
    rc2 = oasios_main.main(
        [
            "report",
            "--section",
            "signals_detail",
            "--db-path",
            str(db_path),
            "--classification",
            "capability_scaling",
            "--min-relevance",
            "0.5",
            "--output",
            str(sig_pdf),
            "--allow-dirty",
            "--allow-pending-definitions",
        ]
    )
    assert rc2 == 0 and sig_pdf.exists() and sig_pdf.read_bytes().startswith(b"%PDF-")
