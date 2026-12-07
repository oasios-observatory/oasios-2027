"""Tests for Level 4 new analysis modules and first-wave signal connectors."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.archetype_analysis import analyze_archetypes
from analysis.evidence_sensitivity import run_evidence_sensitivity_study
from database.database import Database
from database.repositories.experiment_repository import ExperimentRepository
from database.repositories.parameter_repository import ParameterRepository
from database.repositories.scenario_repository import ScenarioRepository
from genetic_algorithm.fitness import FitnessEvaluator
from parameter_engine.evidence_generator import (
    _CLASSIFICATION_DELTAS,
    _EXPLICIT_NO_DELTA_CATEGORIES,
)
from parameter_engine.speculative_generator import SpeculativeParameterGenerator
from signal_intelligence.connectors import (
    ASI_TAXONOMY_CATEGORIES,
    CAISIConnector,
    EpochAIConnector,
    FederalRegisterConnector,
    ForecastingConnector,
    METRConnector,
    NISTConnector,
    OpenAlexConnector,
    SECEdgarConnector,
    SourceAccessError,
    SourceRegistry,
    UKAISIConnector,
    WikipediaPageviewsConnector,
    compute_story_fingerprint,
    count_corroboration_by_group,
    coverage_report_by_source,
)
from signal_intelligence.weak_signal_analytics import analyze_weak_signals, fit_scurve


def test_first_wave_connectors_and_credibility_dedup():
    oa = OpenAlexConnector(allow_unreviewed=True)
    oa.fetch_json = lambda url: {
        "results": [
            {
                "id": "https://openalex.org/W1",
                "title": "Frontier AI Oversight Benchmark",
                "abstract_inverted_index": {"Alignment": [0], "benchmark": [1]},
                "publication_date": "2026-11-01",
                "cited_by_count": 12,
            }
        ]
    }
    oa_items = oa.fetch_signals(max_items=5)
    assert len(oa_items) == 1
    assert oa_items[0].metadata["source_credibility"] == 0.92

    ep = EpochAIConnector(allow_unreviewed=True)
    ep.fetch_text = lambda url: (
        "Model,Domain,Organization,Training compute (FLOP),Publication date,Link\n"
        "Frontier-X,Language,OpenLab,1e26,2026-10-01,https://epoch.ai/m1\n"
    )
    ep_items = ep.fetch_signals(max_items=5)
    assert len(ep_items) == 1
    assert ep_items[0].metadata["source_credibility"] == 0.92

    fr = FederalRegisterConnector(allow_unreviewed=True)
    fr.fetch_json = lambda url: {
        "results": [
            {
                "title": "Compute Reporting Rule",
                "abstract": "Proposed reporting thresholds for frontier AI training clusters.",
                "html_url": "https://www.federalregister.gov/d/1",
                "publication_date": "2026-11-10",
                "document_number": "2026-1234",
                "type": "Rule",
            }
        ]
    }
    fr_items = fr.fetch_signals(max_items=5)
    assert len(fr_items) == 1
    assert fr_items[0].metadata["source_credibility"] == 0.95

    sec = SECEdgarConnector(allow_unreviewed=True)
    sec.fetch_json = lambda url: {
        "hits": {
            "hits": [
                {
                    "_id": "0001",
                    "_source": {
                        "display_names": ["ComputeCorp Inc."],
                        "form": "10-K",
                        "file_date": "2026-10-15",
                        "adsh": "000123-26-000001",
                    },
                }
            ]
        }
    }
    sec_items = sec.fetch_signals(max_items=5)
    assert len(sec_items) == 1
    assert sec_items[0].metadata["source_credibility"] == 0.94

    # Explicit fixture registry: excluded and unreviewed sources MUST fail at startup
    import json as _json
    import tempfile as _tempfile

    _td = _tempfile.TemporaryDirectory()
    reg_fixture = Path(_td.name) / "test_registry.json"
    reg_fixture.write_text(
        _json.dumps(
            {
                "version": "1.0",
                "sources": {
                    "metaculus": {
                        "source_id": "metaculus",
                        "display_name": "Metaculus",
                        "access_class": "EXCLUDED",
                        "reviewed": True,
                    },
                    "manifold": {
                        "source_id": "manifold",
                        "display_name": "Manifold",
                        "access_class": "CONDITIONAL",
                        "reviewed": False,
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    from signal_intelligence.connectors.source_registry import SourceRegistry

    fixture_reg = SourceRegistry(registry_path=reg_fixture)
    for blocked_platform in ("metaculus", "manifold"):
        try:
            ForecastingConnector(platform=blocked_platform, registry=fixture_reg)
            assert False, f"{blocked_platform} should have failed at startup"
        except SourceAccessError:
            pass

    # Wave 2 public report connectors (METR, NIST, UK AISI, CAISI)
    for cls_type in (METRConnector, NISTConnector, UKAISIConnector, CAISIConnector):
        inst = cls_type(allow_unreviewed=True)
        inst.fetch_text = (
            lambda url: '<html><a href="/r1">Frontier AI Safety Evaluation Report 2026</a></html>'
        )
        rep_items = inst.fetch_items(max_items=2)
        assert len(rep_items) == 1
        assert rep_items[0].metadata["evidence_type"] == "official_evaluation"
        assert "source_facts" in rep_items[0].metadata
        assert "model_assessed" in rep_items[0].metadata

    wp = WikipediaPageviewsConnector(
        articles=["Artificial_general_intelligence"], allow_unreviewed=True
    )
    wp.fetch_json = lambda url: {
        "items": [{"views": 1000}, {"views": 1500}, {"views": 3000}]
    }
    wp_items = wp.fetch_signals(max_items=1)
    assert len(wp_items) == 1
    assert wp_items[0].metadata["spike_ratio"] > 1.0

    # Repost of same story across sources gets identical story_fingerprint
    assert (
        compute_story_fingerprint("Frontier AI Oversight Benchmark!")
        == oa_items[0].metadata["story_fingerprint"]
    )


def test_weak_signal_analytics_and_scurve():
    signals = [
        {
            "id": "1",
            "title": "Alignment Oversight Eval",
            "content": "Safety eval scaling",
            "classification": "alignment_and_safety",
            "source_name": "arxiv",
            "relevance_score": 0.9,
        },
        {
            "id": "2",
            "title": "Alignment Interpretability Probe",
            "content": "Safety interpretability",
            "classification": "alignment_and_safety",
            "source_name": "openalex",
            "relevance_score": 0.85,
        },
        {
            "id": "3",
            "title": "Compute Cluster Scaling",
            "content": "Hardware FLOP cluster",
            "classification": "compute_and_hardware",
            "source_name": "epoch_ai",
            "relevance_score": 0.88,
        },
        {
            "id": "4",
            "title": "Compute Cluster Scaling",
            "content": "Reposted hardware FLOP",
            "classification": "compute_and_hardware",
            "source_name": "github",
            "relevance_score": 0.7,
        },
    ]
    res = analyze_weak_signals(signals)
    assert res["total_signals"] == 4
    assert res["unique_stories"] == 3
    assert len(res["ranked_topics"]) >= 2
    assert len(res["audited_signals"]) == 4
    assert all(0.0 <= s["strength_score"] <= 1.0 for s in res["audited_signals"])

    sc = fit_scurve([1, 2, 5, 11, 18, 22])
    assert sc["r2"] >= 0.7
    assert sc["stage"] in {"embryonic", "emerging", "accelerating", "saturating"}


def test_archetype_clustering_and_empty_region_steering():
    gen = SpeculativeParameterGenerator()
    db = Database(database_path=":memory:")
    db.initialize()
    try:
        exps = ExperimentRepository(db)
        params_repo = ParameterRepository(db)
        scen_repo = ScenarioRepository(db)
        exp = exps.create(name="arch", generation_method="speculative", random_seed=200)
        for i, h in enumerate((5, 8, 15, 20)):
            p = gen.generate_parameters(random_seed=200 + i)
            p["ai_capability_progression"]["horizon_years"] = h
            p["asi_emergence"]["takeoff_speed"] = "moderate_years"
            pr = params_repo.create(
                experiment_id=exp["id"],
                generation_method="speculative",
                parameters=p,
                random_seed=200 + i,
            )
            scen_repo.create(
                experiment_id=exp["id"],
                parameter_set_id=pr["id"],
                generation_method="speculative",
                title=f"Archetype {i}",
                summary="Summary.",
                narrative="Narrative.",
                structured_data=p,
                model_name="Gemma3:4b",
                model_version="sha256:test",
                prompt_version="v1.1",
                random_seed=200 + i,
            )

        out = analyze_archetypes(scen_repo.get_all(), params_repo.get_all(), k=2)
        assert out["cluster_count"] == 2
        assert len(out["coverage"]["empty_regions"]) > 0

        # Empty-region steering boosts an individual placed in an empty region
        empty_reg = out["coverage"]["empty_regions"][0]
        target = gen.generate_parameters(random_seed=200)
        target["ai_capability_progression"]["horizon_years"] = 45
        target["asi_emergence"]["takeoff_speed"] = empty_reg["takeoff_speed"]

        fe_plain = FitnessEvaluator()
        fe_steered = FitnessEvaluator(
            empty_regions=out["coverage"]["empty_regions"], exploration_weight=0.25
        )
        assert (
            fe_steered.evaluate(target)["fitness"]
            > fe_plain.evaluate(target)["fitness"]
        )
    finally:
        db.close()


def test_evidence_sensitivity_study_tornado_and_dead_signals():
    signals = [
        {
            "id": "s1",
            "title": "Compute Breakthrough",
            "classification": "compute_and_hardware",
            "relevance_score": 0.9,
            "confidence_score": 0.9,
        },
        {
            "id": "s2",
            "title": "Alignment Probe",
            "classification": "alignment_and_safety",
            "relevance_score": 0.9,
            "confidence_score": 0.9,
        },
        {
            "id": "s3",
            "title": "Misc Note",
            "classification": "general_weak_signal",
            "relevance_score": 0.5,
            "confidence_score": 0.5,
        },
    ]
    study = run_evidence_sensitivity_study(signals, n_seeds=4)
    assert len(study["tornado_rows"]) > 0
    assert study["dead_signal_count"] == 1
    assert study["dead_signals"][0]["classification"] == "general_weak_signal"


def test_source_registry_and_15_taxonomy_influence_coverage(tmp_path):
    reg = SourceRegistry()
    try:
        reg.assert_allowed("unregistered_blog")
        assert False, "Expected SourceAccessError"
    except SourceAccessError:
        pass

    assert len(ASI_TAXONOMY_CATEGORIES) == 15
    for cat in ASI_TAXONOMY_CATEGORIES:
        assert (
            cat in _CLASSIFICATION_DELTAS and len(_CLASSIFICATION_DELTAS[cat]) > 0
        ) or (
            cat in _EXPLICIT_NO_DELTA_CATEGORIES
        ), f"Missing influence entry or explicit none for {cat}"

    sample_sigs = [
        {
            "title": "Compute Treaty Signed",
            "source": "federal_register",
            "evidence_type": "official_evaluation",
        },
        {
            "title": "Compute Treaty Signed",
            "source": "nist",
            "evidence_type": "official_evaluation",
        },
        {
            "title": "Compute Treaty Signed",
            "source": "gdelt",
            "evidence_type": "repost",
        },
    ]
    corrob = count_corroboration_by_group(sample_sigs)
    only_group = next(iter(corrob.values()))
    assert only_group["independent_source_count"] == 2
    assert only_group["corroborated"] is True
    cov = coverage_report_by_source(sample_sigs)
    assert len(cov) == 3
