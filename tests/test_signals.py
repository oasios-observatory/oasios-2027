"""
OASIOS — Signal Intelligence Test Suite
============================================================
Unit and repository integration tests for signal_intelligence/.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from database.database import Database
from database.repositories.experiment_repository import ExperimentRepository
from database.repositories.parameter_repository import ParameterRepository
from database.repositories.scenario_repository import ScenarioRepository
from database.repositories.signal_repository import SignalRepository
from signal_intelligence import (
    NearDuplicateDetector,
    RelevanceScorer,
    ScraperError,
    SignalAnalyzer,
    SignalClassifier,
    SignalExtractionError,
    SignalExtractor,
    SignalIntelligenceManager,
    SignalNormalizationError,
    SignalNormalizer,
    SignalScraper,
    TrendDetector,
)


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    """Create and initialize a temporary SQLite database with schema."""
    db_file = tmp_path / "test_signals.db"
    database = Database(str(db_file))
    database.initialize()
    try:
        yield database
    finally:
        database.close()


def test_scraper_records_and_file_loading(tmp_path: Path) -> None:
    scraper = SignalScraper()
    items = scraper.collect_from_records(
        [
            {
                "title": "  New Compute Cluster  ",
                "summary": "Frontier compute cluster expands training throughput.",
                "uri": "https://example.org/compute-1",
                "published_at": "2026-11-10",
            },
            {"title": "   ", "content": "   "},
        ],
        default_source="arxiv_feed",
    )
    assert len(items) == 1
    assert items[0].source == "arxiv_feed"
    assert items[0].uri == "https://example.org/compute-1"

    jsonl_path = tmp_path / "signals.jsonl"
    jsonl_path.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "title": "Safety Policy Draft",
                        "content": "Alignment oversight rules.",
                    }
                ),
                json.dumps(
                    {
                        "title": "Export Control Update",
                        "content": "Chip shipment rules.",
                    }
                ),
            ]
        ),
        encoding="utf-8",
    )
    loaded = scraper.collect_from_file(jsonl_path, max_items=1)
    assert len(loaded) == 1
    assert loaded[0].title == "Safety Policy Draft"

    with pytest.raises(ScraperError):
        scraper.collect_from_file(tmp_path / "missing.json")


def test_extractor_and_normalizer() -> None:
    extractor = SignalExtractor()
    extracted = extractor.extract_batch(
        [
            {
                "source": "Policy Wire",
                "uri": "https://example.org/policy",
                "content": "Autonomous agent governance framework proposed.\nSecond line ignored for title.",
            }
        ],
        signal_type="policy",
    )
    assert len(extracted) == 1
    assert extracted[0]["title"] == "Autonomous agent governance framework proposed."
    assert extracted[0]["metadata"]["source_uri"] == "https://example.org/policy"

    with pytest.raises(SignalExtractionError):
        extractor.extract_from_item("invalid_item")  # type: ignore[arg-type]

    normalizer = SignalNormalizer()
    norm = normalizer.normalize(
        {
            "title": "  Alignment\t\tOversight\nReport  ",
            "content": "  Deception   risks\n\nand   corrigibility  tests.  ",
            "source": "ArXiv / cs.AI",
            "signal_type": "Safety",
            "relevance_score": 1.4,
        }
    )
    assert norm["title"] == "Alignment Oversight Report"
    assert norm["content"] == "Deception risks and corrigibility tests."
    assert norm["source"] == "arxiv_cs_ai"
    assert norm["signal_type"] == "alignment_signal"
    assert norm["relevance_score"] == 1.0
    assert norm["metadata"]["normalized"] is True

    with pytest.raises(SignalNormalizationError):
        normalizer.normalize({"title": "   ", "content": "   "})


def test_near_duplicate_detector() -> None:
    detector = NearDuplicateDetector(similarity_threshold=0.70)
    s1 = {
        "title": "Frontier Compute Cluster Scaling",
        "content": "Large training cluster scaling across multi-megawatt datacenters.",
    }
    s2 = {
        "title": "Frontier Compute Cluster Scaling Update",
        "content": "Large training cluster scaling across multi-megawatt datacenters.",
    }
    s3 = {
        "title": "International AI Treaty Negotiations",
        "content": "Diplomats negotiate global alignment audit standards.",
    }

    sim_same = detector.compute_similarity(s1, s2)
    sim_diff = detector.compute_similarity(s1, s3)
    assert 0.70 <= sim_same <= 1.0
    assert sim_diff < 0.30

    unique, duplicates = detector.filter_duplicates([s1, s2, s3])
    assert len(unique) == 2
    assert len(duplicates) == 1
    assert duplicates[0].candidate_index == 1
    assert duplicates[0].matched_index == 0


def test_classifier_scorer_analyzer_and_trend_detector() -> None:
    classifier = SignalClassifier()
    scorer = RelevanceScorer()
    analyzer = SignalAnalyzer()
    trend_detector = TrendDetector(min_occurrences=2)

    records = [
        {
            "title": "Recursive Self-Improvement and ASI Alignment",
            "content": "Research examines recursive self-improvement, corrigibility, and superintelligence safety.",
            "source": "arxiv",
            "signal_type": "weak_signal",
        },
        {
            "title": "Compute Cluster Power and Superintelligence Scaling",
            "content": "New compute cluster power allocation for superintelligence training runs.",
            "source": "github",
            "signal_type": "weak_signal",
        },
        {
            "title": "Sovereign Governance and Treaty Talks",
            "content": "Governance treaty discussions around sovereign oversight and export_control.",
            "source": "policy",
            "signal_type": "weak_signal",
        },
    ]

    classified = classifier.classify_batch(records)
    assert classified[0]["classification"] in {"ai_capability", "alignment_and_safety"}
    assert classified[2]["classification"] == "governance_and_policy"

    scored = scorer.score_batch(classified)
    assert all(0.0 <= r["relevance_score"] <= 1.0 for r in scored)
    assert scored[0]["relevance_score"] > 0.4

    summary = analyzer.analyze(scored)
    assert summary.total_signals == 3
    assert summary.max_relevance >= summary.mean_relevance

    trends = trend_detector.detect_trends(scored, min_occurrences=2)
    trend_topics = {t.topic for t in trends}
    assert "superintelligence" in trend_topics


def test_signal_intelligence_manager_persists_and_links(db: Database) -> None:
    exp_repo = ExperimentRepository(db)
    param_repo = ParameterRepository(db)
    scenario_repo = ScenarioRepository(db)
    sig_repo = SignalRepository(db)

    exp = exp_repo.create(
        name="Signal Pipeline Exp",
        generation_method="speculative",
        description="Test signal ingestion and linking",
        configuration={"method": "speculative"},
        random_seed=42,
    )
    param_set = param_repo.create(
        experiment_id=exp["id"],
        generation_method="speculative",
        parameters={"capability": 0.7},
        random_seed=42,
    )
    scenario = scenario_repo.create(
        experiment_id=exp["id"],
        parameter_set_id=param_set["id"],
        generation_method="speculative",
        title="Test Scenario",
        narrative=json.dumps({"executive_summary": "Summary"}),
        structured_data={"capability": 0.7},
        model_name="Gemma3:4b",
        prompt_version="v1.1",
        schema_version="1.0",
        random_seed=42,
    )

    manager = SignalIntelligenceManager(
        database=db,
        signal_repository=sig_repo,
        parameter_repository=param_repo,
        scenario_repository=scenario_repo,
    )
    result = manager.process_records(
        records=[
            {
                "title": "Alignment Verification Breakthrough",
                "content": "Formal alignment verification for autonomous systems and superintelligence.",
                "source": "semantic_scholar",
            },
            {
                "title": "Alignment Verification Breakthrough",
                "content": "Formal alignment verification for autonomous systems and superintelligence.",
                "source": "semantic_scholar",
            },
        ],
        default_source="semantic_scholar",
        persist=True,
    )

    assert result["collected_count"] == 2
    assert result["near_duplicate_count"] == 1
    assert result["persisted_count"] == 1

    signal_ids = [s["id"] for s in result["signals"]]
    assert len(signal_ids) == 1

    param_links = manager.link_to_parameter_set(
        parameter_set_id=param_set["id"],
        signal_ids=signal_ids,
        influence_weight=0.85,
        influence_description="Supports alignment parameter calibration",
    )
    scenario_links = manager.link_to_scenario(
        scenario_id=scenario["id"],
        signal_ids=signal_ids,
        relationship_description="Informs scenario alignment narrative",
    )

    assert param_links == 1
    assert scenario_links == 1
    assert len(param_repo.get_signals(param_set["id"])) == 1
    assert len(scenario_repo.get_signals(scenario["id"])) == 1
    assert len(sig_repo.get_parameter_sets(signal_ids[0])) == 1
    assert len(sig_repo.get_scenarios(signal_ids[0])) == 1
