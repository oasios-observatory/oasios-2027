"""Tests for the Report Fix Session (items 1-13)."""

from __future__ import annotations

from pathlib import Path

import pytest

from analysis.archetype_analysis import analyze_archetypes
from analysis.canonical_counts import (
    TAXONOMY_INFLUENCE_MAP,
    deduplicate_replicate_scenarios,
    get_canonical_matrix_summary,
    get_canonical_registry_counts,
    get_canonical_scenario_counts,
    summarize_signals_without_effect,
)
from analysis.evidence_sensitivity import compare_reviewed_vs_full_sensitivity
from analysis.pdf_report import generate_pdf_report
from analysis.report_findings import build_next_actions, evaluate_report_findings
from interface import open_services
from signal_intelligence.connectors.credibility import (
    ASI_TAXONOMY_CATEGORIES,
    count_corroboration_by_group,
)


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


def test_canonical_counts_consistency_across_sections(tmp_path: Path) -> None:
    fixture_db = Path(__file__).resolve().parents[1] / "data" / "fixture_oasios.db"
    ctx = open_services(db_path=fixture_db, with_ollama=False)
    try:
        sc_c = get_canonical_scenario_counts(ctx)
        reg_c = get_canonical_registry_counts(ctx)
        mat_c = get_canonical_matrix_summary()
        assert reg_c["total"] == 32
        assert (
            sc_c["total"]
            == sc_c["well_formed"] + sc_c["rejected"] + sc_c["draft"] + sc_c["other"]
        )
        assert sum(mat_c["counts"].values()) == mat_c["unique_total"]

        f_res = evaluate_report_findings(ctx, reviewed_only=True)
        snap = f_res["metrics_snapshot"]
        assert snap["scenarios_total"] == sc_c["total"]
        assert snap["scenarios_well_formed_count"] == sc_c["well_formed"]
        assert snap["scenarios_rejected_count"] == sc_c["rejected"]
        assert snap["registry_total"] == reg_c["total"]
    finally:
        ctx.close()


def test_step19_confirmatory_vs_exploratory_gate() -> None:
    sigs = [
        {
            "title": "Compute scaling",
            "classification": "compute_and_hardware",
            "relevance_score": 0.9,
            "confidence_score": 0.9,
            "review_status_at_collection": "reviewed",
        }
    ]
    few_scens = [
        {"model_name": "Gemma3:4b", "model_version": "sha256:abc"} for _ in range(5)
    ]
    res_exp = compare_reviewed_vs_full_sensitivity(few_scens, sigs, n_seeds=5)
    assert res_exp["step19_status"] == "exploratory"
    assert res_exp["exploratory"] is True

    many_scens = [
        {"model_name": "Gemma3:4b", "model_version": "sha256:abc"} for _ in range(30)
    ]
    res_low_seeds = compare_reviewed_vs_full_sensitivity(many_scens, sigs, n_seeds=10)
    assert res_low_seeds["step19_status"] == "exploratory"


def test_taxonomy_influence_map_and_no_effect_signals() -> None:
    for cat in (*ASI_TAXONOMY_CATEGORIES, "unclassified"):
        assert cat in TAXONOMY_INFLUENCE_MAP
    sigs = [
        {"classification": "capability_scaling"},
        {"classification": "algorithmic_efficiency"},
        {"classification": "unclassified"},
    ]
    res = summarize_signals_without_effect(sigs)
    assert res["no_effect_count"] == 2
    assert res["with_effect_count"] == 1


def test_corroboration_requires_distinct_sources_and_flags_same_source_duplicates() -> (
    None
):
    sigs = [
        {
            "id": "1",
            "title": "Joint statement on transition to post-quantum cryptography",
            "source_name": "tech_feed",
            "metadata": {"independence_group": "g1", "evidence_type": "commentary"},
        },
        {
            "id": "2",
            "title": "Joint statement on transition to post-quantum cryptography",
            "source_name": "tech_feed",
            "metadata": {"independence_group": "g2", "evidence_type": "commentary"},
        },
        {
            "id": "3",
            "title": "Frontier scaling breakthrough arXiv:2612.99999",
            "source_name": "arxiv",
            "metadata": {"arxiv_id": "2612.99999", "evidence_type": "primary_data"},
        },
        {
            "id": "4",
            "title": "Code for Frontier scaling breakthrough (2612.99999)",
            "source_name": "github",
            "metadata": {"arxiv_id": "2612.99999", "evidence_type": "primary_data"},
        },
    ]
    cor = count_corroboration_by_group(sigs)
    same_src = [v for v in cor.values() if v.get("is_same_source_duplicate")]
    real_cor = [v for v in cor.values() if v.get("corroborated")]
    assert len(same_src) == 1
    assert same_src[0]["corroborated"] is False
    assert len(real_cor) == 1
    assert real_cor[0]["distinct_source_count"] == 2


def test_archetype_min_cluster_size_and_stability() -> None:
    psets = []
    scens = []
    for i in range(9):
        pid = f"p{i}"
        psets.append(
            {
                "id": pid,
                "parameters": {
                    "ai_capability_progression": {"horizon_years": 5 + (i % 3) * 15},
                    "asi_emergence": {"takeoff_speed": "moderate_years"},
                    "technological_concentration": {"market_structure": "oligopoly"},
                    "governance_regime": {"regulatory_model": "national_licensing"},
                },
            }
        )
        scens.append(
            {
                "id": f"s{i}",
                "parameter_set_id": pid,
                "title": f"S{i}",
                "generation_method": "speculative",
            }
        )
    arch = analyze_archetypes(scens, psets, seed=42)
    assert "stability_across_seeds" in arch
    assert isinstance(arch["silhouette_by_k"], dict)
    assert all(int(a["count"]) >= 3 for a in arch["archetypes"])


def test_replicate_deduplication_and_findings_next_actions(tmp_path: Path) -> None:
    db_path = tmp_path / "rep.db"
    ctx = open_services(db_path=db_path, with_ollama=False)
    try:
        exp = ctx.experiments.create(
            name="Gen No Rows", generation_method="genetic", random_seed=1
        )
        pset = ctx.parameters.create(
            experiment_id=exp["id"],
            generation_method="genetic",
            parameters={"ai_capability_progression": {"horizon_years": 12}},
        )
        ctx.scenarios.create(
            experiment_id=exp["id"],
            parameter_set_id=pset["id"],
            generation_method="genetic",
            title="Rep 1",
            narrative="n1",
        )
        ctx.scenarios.create(
            experiment_id=exp["id"],
            parameter_set_id=pset["id"],
            generation_method="genetic",
            title="Rep 2",
            narrative="n2",
        )
        rep = deduplicate_replicate_scenarios(
            ctx.scenarios.get_all(), ctx.parameters.get_all()
        )
        assert rep["raw_n"] == 2
        assert rep["effective_n"] == 1
        assert rep["replicate_count"] == 1

        f_res = evaluate_report_findings(ctx, git_info={"dirty": True})
        fids = {f["id"] for f in f_res["findings"]}
        assert "no_collection_runs" in fids
        assert "zero_claims_registered" in fids
        assert "replicate_scenarios_present" in fids
        assert "genetic_experiments_without_generations" in fids
        assert "dirty_git_tree" in fids
        assert len(build_next_actions(f_res["findings"])) >= 2
    finally:
        ctx.close()


def test_pending_definitions_gate_and_layout_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture_db = Path(__file__).resolve().parents[1] / "data" / "fixture_oasios.db"
    out_pdf = tmp_path / "blocked.pdf"
    monkeypatch.setattr(
        "analysis.metric_registry.load_metric_registry",
        lambda: {"synthetic_todo": {"id": "synthetic_todo", "definition": "TODO"}},
    )
    with pytest.raises(RuntimeError, match="TODO or missing definitions"):
        generate_pdf_report(
            out_pdf,
            db_path=fixture_db,
            report_type="monitoring",
            allow_dirty=True,
            allow_pending_definitions=False,
        )

    monkeypatch.undo()
    out_ok = tmp_path / "ok.pdf"
    generate_pdf_report(
        out_ok,
        db_path=fixture_db,
        report_type="study",
        allow_dirty=True,
        allow_pending_definitions=True,
    )
    txt = _extract_pdf_text(out_ok)
    assert "Claim Registry Audit" not in txt
    assert "Research assertions" in txt
    assert "| alt:" not in txt
    assert "Not Yet Available" in txt
