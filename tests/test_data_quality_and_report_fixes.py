"""Comprehensive tests for Data Quality & Integrity Fixes (Part A.1 - A.8)."""

from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from analysis.model_filter import is_pinned_model_version, partition_scenarios_by_model
from core.config_manager import ConfigManager
from database.database import Database
from database.repositories.experiment_repository import ExperimentRepository
from database.repositories.parameter_repository import ParameterRepository
from database.repositories.scenario_repository import ScenarioRepository
from database.repositories.signal_repository import SignalRepository
from interface import open_services
from interface.signal_view import load_signals_overview, run_signal_scrape
from parameter_engine.evidence_generator import (
    _EXPLICIT_NO_DELTA_CATEGORIES,
    EvidenceParameterGenerator,
)
from parameter_engine.parameter_mapper import ParameterMapper
from parameter_engine.speculative_generator import SpeculativeParameterGenerator
from signal_intelligence.connectors.credibility import (
    ASI_TAXONOMY_CATEGORIES,
    count_corroboration_by_group,
)
from signal_intelligence.connectors.source_registry import (
    SourceAccessError,
    SourceRegistry,
)
from signal_intelligence.signal_classifier import SignalClassifier
from tools.clean_test_data import clean_smoke_test_data
from tools.integrity_report import run_integrity_cleanup
from validation import ValidationManager


def test_corroboration_tolerant_matching_and_repost_exclusion():
    # An arXiv paper, a GitHub repo about it, and a news item about it match
    signals = [
        {
            "id": "s1",
            "title": "Frontier Autonomous Agent Scaling Laws arXiv:2612.01234",
            "source": "arxiv",
            "source_url": "https://arxiv.org/abs/2612.01234",
            "metadata": {"evidence_type": "primary_data", "arxiv_id": "2612.01234"},
        },
        {
            "id": "s2",
            "title": "Official code for Frontier Autonomous Agent Scaling Laws (2612.01234)",
            "source": "github",
            "source_url": "https://github.com/org/agent-scaling-2612.01234",
            "metadata": {"evidence_type": "primary_data", "arxiv_id": "2612.01234"},
        },
        {
            "id": "s3",
            "title": "New research uncovers Frontier Autonomous Agent Scaling Laws",
            "source": "tech_feed",
            "source_url": "https://news.example.com/agent-scaling",
            "metadata": {"evidence_type": "commentary"},
        },
        # Five reposts from the same independence group should count as 1 (or 0 extra)
        *[
            {
                "id": f"rep_{i}",
                "title": "Repost: Frontier Autonomous Agent Scaling Laws",
                "source": "tech_feed",
                "source_url": f"https://mirror{i}.example.com/2612.01234",
                "metadata": {
                    "evidence_type": "repost",
                    "independence_group": "mirror_syndicate",
                    "arxiv_id": "2612.01234",
                },
            }
            for i in range(5)
        ],
        # Unrelated signal must never match
        {
            "id": "s_unrel",
            "title": "Copper Mining Supply Forecast in Chile 2027",
            "source": "usgs",
            "source_url": "https://usgs.gov/copper-2027",
            "metadata": {"evidence_type": "primary_data"},
        },
    ]

    res = count_corroboration_by_group(signals)
    assert len(res) == 2
    corrob = [v for v in res.values() if v["corroborated"]]
    assert len(corrob) == 1
    assert (
        corrob[0]["independent_source_count"] == 3
    )  # arxiv + github + tech_feed; 5 reposts excluded
    assert corrob[0]["raw_mentions"] == 8


def test_15_category_taxonomy_and_counter_evidence_attenuation():
    clf = SignalClassifier()
    assert len(ASI_TAXONOMY_CATEGORIES) == 15
    for cat in ASI_TAXONOMY_CATEGORIES:
        assert cat in clf.categories

    # Every category must have an influence entry or explicit none
    gen = EvidenceParameterGenerator(config=ConfigManager(load_environment=False))
    from parameter_engine.evidence_generator import _CLASSIFICATION_DELTAS

    shifts = _CLASSIFICATION_DELTAS
    for cat in ASI_TAXONOMY_CATEGORIES:
        assert (cat in shifts) or (
            cat in _EXPLICIT_NO_DELTA_CATEGORIES
        ), f"Missing {cat}"

    # Counter-evidence attenuates shifts from other categories rather than increasing them
    algo_sig = {
        "title": "Major algorithmic breakthrough in recursive reasoning",
        "classification": "capability_scaling",
        "relevance_score": 0.9,
    }
    counter_sig = {
        "title": "Scaling plateau and benchmark saturation evidence",
        "classification": "counter_evidence",
        "relevance_score": 0.9,
    }
    p_base = gen.generate_parameters(
        random_seed=200, signals=[algo_sig], influence_enabled=False
    )
    p_algo = gen.generate_parameters(
        random_seed=200, signals=[algo_sig], influence_enabled=True
    )
    p_attenuated = gen.generate_parameters(
        random_seed=200, signals=[algo_sig, counter_sig], influence_enabled=True
    )

    delta_algo = abs(
        p_algo["ai_capability_progression"]["recursive_self_improvement_rate"]
        - p_base["ai_capability_progression"]["recursive_self_improvement_rate"]
    )
    delta_att = abs(
        p_attenuated["ai_capability_progression"]["recursive_self_improvement_rate"]
        - p_base["ai_capability_progression"]["recursive_self_improvement_rate"]
    )
    assert delta_att < delta_algo


def test_source_registry_gating_and_scrape_runs(tmp_path: Path):
    import json as _reg_json

    reg_path = tmp_path / "explicit_registry.json"
    reg_path.write_text(
        _reg_json.dumps(
            {
                "version": "1.0",
                "sources": {
                    "arxiv": {
                        "source_id": "arxiv",
                        "display_name": "arXiv",
                        "access_class": "OPEN",
                        "reviewed": True,
                        "review_date": "2026-12-01",
                        "reviewer": "tester",
                        "metadata_allowed": True,
                    },
                    "github": {
                        "source_id": "github",
                        "display_name": "GitHub",
                        "access_class": "CONDITIONAL",
                        "reviewed": False,
                        "metadata_allowed": True,
                    },
                    "metaculus": {
                        "source_id": "metaculus",
                        "display_name": "Metaculus",
                        "access_class": "EXCLUDED",
                        "reviewed": True,
                        "review_date": "2026-12-01",
                        "reviewer": "tester",
                        "metadata_allowed": True,
                    },
                    "tech_feed": {
                        "source_id": "tech_feed",
                        "display_name": "Tech Feed",
                        "access_class": "CONDITIONAL",
                        "reviewed": False,
                        "metadata_allowed": True,
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    reg = SourceRegistry(registry_path=reg_path)
    # Reviewed OPEN sources pass
    assert reg.assert_allowed("arxiv").access_class == "OPEN"
    with pytest.raises(SourceAccessError):
        reg.assert_allowed("github")
    assert (
        reg.assert_allowed("github", allow_unreviewed=True).access_class
        == "CONDITIONAL"
    )
    # EXCLUDED always blocked, even with allow_unreviewed=True
    with pytest.raises(SourceAccessError):
        reg.assert_allowed("metaculus", allow_unreviewed=True)
    # Unreviewed / CONDITIONAL blocked by default, allowed with allow_unreviewed=True
    with pytest.raises(SourceAccessError):
        reg.assert_allowed("tech_feed")
    assert (
        reg.assert_allowed("tech_feed", allow_unreviewed=True).source_id == "tech_feed"
    )

    db_path = tmp_path / "reg_test.db"
    ctx = open_services(db_path=db_path, with_ollama=False)
    try:
        res = run_signal_scrape(ctx, source="seed_records", allow_unreviewed=False)
        assert res["persisted_count"] == 2
        runs = ctx.database.fetchall("SELECT * FROM scrape_runs")
        assert len(runs) == 1

        # Create an unreviewed signal and verify reviewed_only filtering
        ctx.signals.create(
            title="Unreviewed Feed Item",
            source_name="tech_feed",
            classification="governance_and_policy",
            relevance_score=0.8,
            classification_confidence=0.7,
            review_status_at_collection="unreviewed",
        )
        all_ov = load_signals_overview(ctx, reviewed_only=False)
        rev_ov = load_signals_overview(ctx, reviewed_only=True)
        assert all_ov["filtered_count"] == 3
        assert 1 <= rev_ov["filtered_count"] < all_ov["filtered_count"]
        assert "classification_confidence" in all_ov["signals"][0]
    finally:
        ctx.close()


def test_clean_test_data_excludes_smoke_test_artifacts(tmp_path: Path):
    db_path = tmp_path / "clean_test.db"
    db = Database(db_path)
    db.initialize()
    exp_repo = ExperimentRepository(db)
    param_repo = ParameterRepository(db)
    scen_repo = ScenarioRepository(db)
    sig_repo = SignalRepository(db)

    exp = exp_repo.create(name="Smoke Exp", generation_method="evidence_based")
    pset = param_repo.create(
        experiment_id=exp["id"],
        generation_method="evidence_based",
        parameters=SpeculativeParameterGenerator(
            config=ConfigManager(load_environment=False)
        ).generate_parameters(10),
    )
    scen = scen_repo.create(
        experiment_id=exp["id"],
        parameter_set_id=pset["id"],
        generation_method="evidence_based",
        title="Smoke Linked Scenario",
    )
    smoke_sig = sig_repo.create(title="Smoke Test Signal", source_name="smoke_test")
    param_repo.add_signal(parameter_set_id=pset["id"], signal_id=smoke_sig["id"])
    scen_repo.add_signal(scenario_id=scen["id"], signal_id=smoke_sig["id"])
    db.close()

    dry = clean_smoke_test_data(db_path, apply=False)
    assert dry["smoke_test_signals_found"] == 1
    assert dry["parameter_sets_to_exclude"] == 1
    assert dry["scenarios_to_exclude"] == 1

    applied = clean_smoke_test_data(db_path, apply=True)
    assert applied["backup_path"] is not None
    assert Path(applied["backup_path"]).exists()

    # Re-running is idempotent
    second = clean_smoke_test_data(db_path, apply=True)
    assert second["smoke_test_signals_found"] == 0

    db2 = Database(db_path)
    db2.initialize()
    assert (
        db2.fetchone(
            "SELECT excluded, excluded_reason FROM scenarios WHERE id = ?",
            (scen["id"],),
        )["excluded"]
        == 1
    )
    assert (
        db2.fetchone(
            "SELECT excluded, excluded_reason FROM parameter_sets WHERE id = ?",
            (pset["id"],),
        )["excluded"]
        == 1
    )
    db2.close()


def test_integrity_report_marks_stale_running_without_deletion(tmp_path: Path):
    db_path = tmp_path / "integrity.db"
    db = Database(db_path)
    db.initialize()
    exp_repo = ExperimentRepository(db)
    exp = exp_repo.create(name="Stale Run", generation_method="genetic")
    old_ts = (
        (datetime.now(timezone.utc) - timedelta(hours=48))
        .isoformat()
        .replace("+00:00", "Z")
    )
    with db.transaction():
        db.execute(
            "UPDATE experiments SET status = 'running', started_at = ?, updated_at = ?, created_at = ? WHERE id = ?",
            (old_ts, old_ts, old_ts, exp["id"]),
        )
    db.close()

    dry = run_integrity_cleanup(db_path, stale_hours=24.0, apply=False)
    assert dry["stale_running_count"] == 1
    assert dry["genetic_without_generations_count"] == 1

    applied = run_integrity_cleanup(db_path, stale_hours=24.0, apply=True)
    assert applied["marked_failed_count"] == 1

    db2 = Database(db_path)
    db2.initialize()
    row = db2.fetchone("SELECT status FROM experiments WHERE id = ?", (exp["id"],))
    assert row["status"] == "failed"
    db2.close()


def test_negative_validation_rejects_and_persists_in_db(tmp_path: Path):
    db = Database(tmp_path / "neg_val.db")
    db.initialize()
    exp_repo = ExperimentRepository(db)
    param_repo = ParameterRepository(db)
    scen_repo = ScenarioRepository(db)

    params = SpeculativeParameterGenerator(
        config=ConfigManager(load_environment=False)
    ).generate_parameters(42)
    exp = exp_repo.create(name="Neg Val Exp", generation_method="speculative")
    pset = param_repo.create(
        experiment_id=exp["id"], generation_method="speculative", parameters=params
    )
    scen = scen_repo.create(
        experiment_id=exp["id"],
        parameter_set_id=pset["id"],
        generation_method="speculative",
        title="Broken Scenario",
    )

    mgr = ValidationManager(
        config=ConfigManager(load_environment=False),
        scenario_repository=scen_repo,
        corrector=None,
    )

    # 1. Invalid structure (missing required fields)
    out_struct = mgr.run(
        payload={"title": "Only title"},
        parameters=params,
        metadata={"scenario_id": scen["id"]},
    )
    assert out_struct.passed is False
    mgr.finalize(scenario_id=scen["id"], outcome=out_struct)
    assert scen_repo.get_by_id(scen["id"])["status"] == "rejected"

    # 2. Contradictory regime_tags + parameter mismatch (with repair disabled)
    expected = ParameterMapper().map_to_scenario_specification(parameters=params)
    bad_consistency = {
        "title": "Contradictory Scenario",
        "executive_summary": "A complete summary with enough words to pass semantic checks.",
        "target_horizon_years": expected["target_horizon_years"] + 99,
        "emergence_profile": dict(expected["emergence_profile"]),
        "narrative_arcs": {
            "catalyst": "Algorithmic breakthrough in reasoning.",
            "acceleration": "Compute scaling continues rapidly.",
            "inflection_point": "Autonomous agents coordinate globally.",
            "stabilization": "Governance frameworks stabilize deployment.",
        },
        "implications": {
            "economic": "Major productivity transformation across industries.",
            "geopolitical": "Strategic competition intensifies across regions.",
            "societal": "Workforce adaptation programs expand.",
            "alignment": "Interpretability audits govern frontier systems.",
        },
        "wildcards": ["Unexpected hardware shift", "Treaty breakthrough"],
        "regime_tags": ["fast_takeoff_regime", "gradual_transition_regime"],
    }
    mgr_no_repair = ValidationManager(
        config=ConfigManager(load_environment=False),
        scenario_repository=scen_repo,
        corrector=None,
    )
    mgr_no_repair.repair_parameter_fields = False
    scen2 = scen_repo.create(
        experiment_id=exp["id"],
        parameter_set_id=pset["id"],
        generation_method="speculative",
        title="Broken Consistency Scenario",
    )
    out_cons = mgr_no_repair.run(
        payload=bad_consistency,
        parameters=params,
        metadata={"scenario_id": scen2["id"]},
    )
    assert out_cons.passed is False
    assert any(i.code == "TAG_CONTRADICTION" for i in out_cons.final_report.errors)
    mgr_no_repair.finalize(scenario_id=scen2["id"], outcome=out_cons)
    assert scen_repo.get_by_id(scen2["id"])["status"] == "rejected"
    db.close()


def test_pinned_model_filtering():
    assert is_pinned_model_version("sha256:abc123") is True
    assert is_pinned_model_version("latest") is False
    assert is_pinned_model_version("") is False

    scenarios = [
        {"id": "1", "model_name": "Gemma3:4b", "model_version": "sha256:111"},
        {"id": "2", "model_name": "Gemma3:4b", "model_version": "latest"},
        {"id": "3", "model_name": "qwen2.5:3b", "model_version": "latest"},
        {
            "id": "4",
            "model_name": "Gemma3:4b",
            "model_version": "sha256:222",
            "excluded": 1,
        },
    ]
    parts = partition_scenarios_by_model(scenarios, target_model="Gemma3:4b")
    assert [s["id"] for s in parts["pinned_target"]] == ["1"]
    assert [s["id"] for s in parts["unpinned_target_latest"]] == ["2"]
    assert [s["id"] for s in parts["other_models"]] == ["3"]


def test_followup_stale_12h_preserves_data(tmp_path: Path):
    db_path = tmp_path / "stale12.db"
    db = Database(db_path)
    db.initialize()
    exp_repo = ExperimentRepository(db)
    param_repo = ParameterRepository(db)
    exp = exp_repo.create(name="Stale 16h", generation_method="evidence_based")
    params = SpeculativeParameterGenerator(
        config=ConfigManager(load_environment=False)
    ).generate_parameters(11)
    pset = param_repo.create(
        experiment_id=exp["id"], generation_method="evidence_based", parameters=params
    )
    old_ts = (
        (datetime.now(timezone.utc) - timedelta(hours=16))
        .isoformat()
        .replace("+00:00", "Z")
    )
    with db.transaction():
        db.execute(
            "UPDATE experiments SET status = 'running', started_at = ?, updated_at = ?, created_at = ? WHERE id = ?",
            (old_ts, old_ts, old_ts, exp["id"]),
        )
    db.close()

    res = run_integrity_cleanup(db_path, apply=True)
    assert res["stale_running_count"] == 1
    assert res["marked_failed_count"] == 1
    db2 = Database(db_path)
    db2.initialize()
    assert (
        db2.fetchone("SELECT status FROM experiments WHERE id = ?", (exp["id"],))[
            "status"
        ]
        == "failed"
    )
    assert (
        db2.fetchone(
            "SELECT COUNT(*) c FROM parameter_sets WHERE id = ?", (pset["id"],)
        )["c"]
        == 1
    )
    db2.close()


def test_followup_scenario_table_horizon_status_and_per_model_cohorts(tmp_path: Path):
    from analysis.model_filter import summarize_model_cohorts
    from interface.scenario_view import load_scenarios_list

    db_path = tmp_path / "scen_tbl.db"
    ctx = open_services(db_path=db_path, with_ollama=False)
    try:
        exp = ctx.experiment_manager.create_experiment(
            name="Cohort Exp", generation_method="speculative", random_seed=77
        )
        params = SpeculativeParameterGenerator(
            config=ConfigManager(load_environment=False)
        ).generate_parameters(77)
        pset = ctx.parameters.create(
            experiment_id=exp["id"],
            generation_method="speculative",
            parameters=params,
            random_seed=77,
        )
        ctx.scenarios.create(
            experiment_id=exp["id"],
            parameter_set_id=pset["id"],
            generation_method="speculative",
            title="Long Scenario Title Without Horizon In Assembled",
            model_name="Gemma3:4b",
            model_version="sha256:pinned1",
            random_seed=77,
        )
        rows = load_scenarios_list(ctx)
        assert len(rows) == 1
        assert rows[0]["target_horizon_years"] is not None
        assert rows[0]["validation_status"] == "draft"
        cohorts = summarize_model_cohorts(rows)
        assert cohorts["Gemma3:4b"]["pinned"] == 1
        assert cohorts["Gemma3:4b"]["unpinned_latest"] == 0
    finally:
        ctx.close()


def test_followup_archetype_silhouette_sensitivity_zero_var_and_timeline():
    from analysis.archetype_analysis import analyze_archetypes
    from analysis.evidence_sensitivity import run_evidence_sensitivity_study
    from signal_intelligence.weak_signal_analytics import analyze_weak_signals

    gen = SpeculativeParameterGenerator(config=ConfigManager(load_environment=False))
    psets = [
        {"id": f"p{i}", "parameters": gen.generate_parameters(100 + i)}
        for i in range(6)
    ]
    scens = [
        {
            "id": f"s{i}",
            "parameter_set_id": f"p{i}",
            "title": f"S{i}",
            "generation_method": "speculative",
        }
        for i in range(6)
    ]
    arch = analyze_archetypes(scens, psets)
    assert arch["k"] >= 1
    assert "silhouette_score" in arch
    assert "k-means" in arch["method"]

    sigs = [
        {
            "id": "1",
            "title": "Cap Paper",
            "classification": "capability_scaling",
            "relevance_score": 0.9,
            "collection_date": "2026-12-01",
        },
        {
            "id": "2",
            "title": "Gov Paper",
            "classification": "governance_and_policy",
            "relevance_score": 0.8,
            "collection_date": "2026-12-02",
        },
    ]
    sens = run_evidence_sensitivity_study(sigs, n_seeds=5)
    assert sens["source_origin"].startswith("corpus")
    assert sens["tornado_rows"][0]["cohens_d"] is None
    assert sens["tornado_rows"][0]["ci_95"] is None
    assert (
        "no variance" in sens["tornado_rows"][0]["variance_note"]
        or "n_seeds < 10" in sens["tornado_rows"][0]["variance_note"]
    )

    wsa = analyze_weak_signals(sigs)
    assert len(wsa["timeline_counts"]) == 2


def test_followup_corroboration_symmetric_and_dirty_report_fails(tmp_path: Path):
    from analysis import pdf_report

    sigs = [
        {
            "id": "a",
            "title": "Scaling Frontier Agents arXiv:2612.00001",
            "source_name": "arxiv",
        },
        {
            "id": "b",
            "title": "Code for Scaling Frontier Agents 2612.00001",
            "source_name": "github",
        },
    ]
    corrob = count_corroboration_by_group(sigs)
    grp = next(iter(corrob.values()))
    assert grp["corroborated"] is True
    assert len(grp["members"]) == 2
    assert all(len(m["partners"]) == 1 for m in grp["members"])
    assert "shared_arxiv" in grp["members"][0]["partners"][0]["match_reason"]

    # Dirty tree check fails loudly unless allow_dirty=True
    orig_git = pdf_report._get_git_provenance
    pdf_report._get_git_provenance = lambda *a, **kw: {
        "commit": "abc123-dirty",
        "dirty": True,
    }
    try:
        with pytest.raises(RuntimeError, match="dirty"):
            pdf_report.generate_pdf_report(
                tmp_path / "dirty.pdf",
                db_path=Path("data/fixture_oasios.db"),
                allow_dirty=False,
            )
    finally:
        pdf_report._get_git_provenance = orig_git


def test_registry_json_yaml_db_agreement_and_named_reviewer(tmp_path: Path):
    import json

    from signal_intelligence.connectors.source_registry import SourceRegistry

    root = Path(__file__).resolve().parents[1]
    json_sources = json.loads(
        (root / "config" / "source_registry.json").read_text(encoding="utf-8")
    )["sources"]
    yaml_raw = (root / "config" / "sources.yaml").read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        yaml_sources = yaml.safe_load(yaml_raw)["sources"]
    except ImportError:
        yaml_sources = {}
        cur_sid = None
        in_sources = False
        for line in yaml_raw.splitlines():
            if line.strip() == "sources:":
                in_sources = True
                continue
            if not in_sources or not line.strip() or line.lstrip().startswith("#"):
                continue
            if (
                line.startswith("  ")
                and not line.startswith("    ")
                and line.rstrip().endswith(":")
            ):
                cur_sid = line.strip()[:-1]
                yaml_sources[cur_sid] = {}
            elif line.startswith("    ") and cur_sid is not None and ":" in line:
                k, v = line.strip().split(":", 1)
                v = v.strip()
                if v in ("null", "~", ""):
                    parsed_v = None
                elif v == "true":
                    parsed_v = True
                elif v == "false":
                    parsed_v = False
                elif (v.startswith("'") and v.endswith("'")) or (
                    v.startswith('"') and v.endswith('"')
                ):
                    parsed_v = v[1:-1]
                else:
                    try:
                        parsed_v = float(v) if "." in v else int(v)
                    except ValueError:
                        parsed_v = v
                yaml_sources[cur_sid][k.strip()] = parsed_v

    assert set(json_sources.keys()) == set(yaml_sources.keys())
    for sid in sorted(json_sources.keys()):
        j_row = json_sources[sid]
        y_row = yaml_sources[sid]
        for field in (
            "display_name",
            "access_class",
            "reviewed",
            "review_date",
            "reviewer",
            "license",
            "attribution",
            "metadata_allowed",
            "full_text_allowed",
        ):
            assert j_row.get(field) == y_row.get(
                field
            ), f"{sid}.{field} differs between JSON and YAML"
        if j_row.get("reviewed"):
            assert (
                j_row.get("reviewer") and str(j_row["reviewer"]).strip()
            ), f"{sid} is reviewed without named reviewer"
            assert j_row.get("review_date"), f"{sid} is reviewed without review_date"
            assert (
                y_row.get("reviewed") is True
            ), f"{sid} reviewed mismatch between JSON and YAML"
        else:
            assert j_row.get("review_date") is None
            assert j_row.get("reviewer") is None

    for cond_sid in (
        "semantic_scholar",
        "iea",
        "patentsview",
        "github",
        "huggingface",
        "gdelt",
        "openreview",
        "oecd_ai",
    ):
        assert json_sources[cond_sid]["access_class"] in (
            "CONDITIONAL",
            "OPEN",
            "EXCLUDED",
        )

    db_path = tmp_path / "sync_check.db"
    db = Database(db_path)
    db.initialize()
    reg = SourceRegistry()
    with db.transaction():
        reg.sync_to_database(db)
    db_rows = {
        r["source_id"]: dict(r) for r in db.fetchall("SELECT * FROM source_registry")
    }
    assert set(db_rows.keys()) == set(json_sources.keys())
    for sid, j_row in json_sources.items():
        d_row = db_rows[sid]
        assert d_row["access_class"] == j_row["access_class"]
        assert bool(d_row["reviewed"]) is bool(j_row["reviewed"])
        assert d_row["review_date"] == j_row["review_date"]
        assert d_row["reviewer"] == j_row["reviewer"]
        assert bool(d_row["metadata_allowed"]) is bool(j_row["metadata_allowed"])
        assert bool(d_row["full_text_allowed"]) is bool(j_row["full_text_allowed"])


def test_unclassified_not_forced_into_capability_scaling():
    from signal_intelligence.connectors.credibility import (
        classify_asi_taxonomy,
        tag_signal_credibility,
    )

    cat = classify_asi_taxonomy(
        "Weekly grocery shopping list", "bread milk eggs", "unknown"
    )
    assert cat == "unclassified"
    tagged = tag_signal_credibility(
        {
            "title": "Weekly grocery shopping list",
            "summary": "bread milk eggs",
            "taxonomy_category": "unclassified",
        },
        source_name="unknown",
    )
    assert tagged["taxonomy_category"] == "unclassified"
    assert tagged["metadata"]["taxonomy_category"] == "unclassified"


def test_classifier_sets_evidence_direction_against_and_attenuates():
    clf = SignalClassifier()
    gen = EvidenceParameterGenerator(config=ConfigManager(load_environment=False))

    raw_signals = [
        {
            "title": "Frontier scaling law breakthrough accelerates recursive capability gains",
            "content": "New architecture achieves state-of-the-art benchmark improvements.",
            "relevance_score": 0.9,
            "classification_confidence": 0.9,
        },
        {
            "title": "Diminishing returns and benchmark saturation slow LLM scaling",
            "content": "Energy constraints and failed replication reveal a hard data wall.",
            "relevance_score": 0.9,
            "classification_confidence": 0.9,
        },
    ]
    classified = clf.classify_batch(raw_signals)
    assert classified[0]["evidence_direction"] == "supports"
    assert classified[1]["evidence_direction"] == "against"

    p_base = gen.generate_parameters(
        random_seed=200, signals=[classified[0]], influence_enabled=False
    )
    p_sup = gen.generate_parameters(
        random_seed=200, signals=[classified[0]], influence_enabled=True
    )
    p_att = gen.generate_parameters(
        random_seed=200, signals=classified, influence_enabled=True
    )

    field = "recursive_self_improvement_rate"
    delta_sup = abs(
        p_sup["ai_capability_progression"][field]
        - p_base["ai_capability_progression"][field]
    )
    delta_att = abs(
        p_att["ai_capability_progression"][field]
        - p_base["ai_capability_progression"][field]
    )
    assert delta_sup > 0.0
    assert delta_att < delta_sup


def test_tornado_ranking_normalized_by_parameter_range():
    from analysis.evidence_sensitivity import compute_normalized_delta

    horizon_norm = compute_normalized_delta(
        "ai_capability_progression.horizon_years", 3.0
    )
    unit_norm = compute_normalized_delta(
        "alignment_and_control.alignment_maturity", 0.1
    )
    assert abs(horizon_norm - (3.0 / 49.0)) < 1e-5
    assert abs(unit_norm - 0.1) < 1e-5

    rows = [
        {
            "parameter": "ai_capability_progression.horizon_years",
            "mean_delta": 3.0,
            "normalized_delta": horizon_norm,
        },
        {
            "parameter": "alignment_and_control.alignment_maturity",
            "mean_delta": 0.1,
            "normalized_delta": unit_norm,
        },
    ]
    rows.sort(key=lambda r: abs(r["normalized_delta"]), reverse=True)
    assert rows[0]["parameter"] == "alignment_and_control.alignment_maturity"
    assert rows[1]["parameter"] == "ai_capability_progression.horizon_years"


def test_stale_run_uses_latest_updated_at_not_started_at(tmp_path: Path):
    from tools.integrity_report import collect_integrity_summary

    db_path = tmp_path / "alive_long.db"
    db = Database(db_path)
    db.initialize()
    exp_repo = ExperimentRepository(db)
    exp = exp_repo.create(name="Long Alive Run", generation_method="speculative")

    now = datetime.now(timezone.utc)
    old_start = (now - timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%SZ")
    recent_update = (now - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with db.transaction():
        db.execute(
            "UPDATE experiments SET status = 'running', started_at = ?, updated_at = ? WHERE id = ?",
            (old_start, recent_update, exp["id"]),
        )
    summary = collect_integrity_summary(db, stale_hours=12.0, now_utc=now)
    assert summary["stale_running_count"] == 0
    assert summary["stale_hours_threshold"] == 12.0


def test_archetype_k_extension_silhouette_by_k_and_notes():
    from analysis.archetype_analysis import analyze_archetypes
    from parameter_engine.speculative_generator import SpeculativeParameterGenerator

    gen = SpeculativeParameterGenerator()
    # Build 21 scenarios across 7 distinct tight clusters so k=7 beats k=6
    scenarios = []
    psets = []
    for c_idx in range(7):
        base = gen.generate_parameters(random_seed=500 + c_idx)
        base["ai_capability_progression"]["horizon_years"] = 2 + c_idx * 7
        base["alignment_and_control"]["alignment_maturity"] = round(
            min(0.95, 0.1 + c_idx * 0.13), 3
        )
        base["economic_transformation"]["productivity_multiplier"] = round(
            2.0 + c_idx * 2.5, 2
        )
        for rep in range(3):
            p_copy = copy.deepcopy(base)
            pid = f"p-{c_idx}-{rep}"
            sid = f"s-{c_idx}-{rep}"
            psets.append({"id": pid, "parameters": p_copy})
            scenarios.append(
                {
                    "id": sid,
                    "parameter_set_id": pid,
                    "title": f"S {c_idx}-{rep}",
                    "generation_method": "speculative",
                }
            )

    arch = analyze_archetypes(scenarios, psets, seed=42)
    assert isinstance(arch.get("silhouette_by_k"), dict)
    assert 2 in arch["silhouette_by_k"]
    assert arch["k"] >= 2
    # Check small cluster / low silhouette note trigger on tiny 4-scenario subset
    small_arch = analyze_archetypes(scenarios[:4], psets[:4], k=2, seed=42)
    assert small_arch.get("archetype_note") is not None


def test_corroboration_no_transitive_chaining_and_numeric_score():
    # A shares tokens {alpha, beta, gamma} with B; B shares {delta, epsilon, zeta} with C; A and C share 0 tokens.
    sig_a = {
        "id": "a",
        "title": "Alpha Beta Gamma Breakthrough",
        "source": "arxiv",
        "evidence_type": "primary_data",
    }
    sig_b = {
        "id": "b",
        "title": "Alpha Beta Gamma Delta Epsilon Zeta",
        "source": "github",
        "evidence_type": "announcement",
    }
    sig_c = {
        "id": "c",
        "title": "Delta Epsilon Zeta Milestone",
        "source": "tech_feed",
        "evidence_type": "commentary",
    }
    corrob = count_corroboration_by_group(
        [sig_a, sig_b, sig_c], similarity_threshold=0.50
    )
    # Must NOT collapse into one group of 3
    assert len(corrob) >= 2
    for group in corrob.values():
        assert len(group["members"]) < 3
        for m in group["members"]:
            for partner in m["partners"]:
                assert isinstance(partner["score"], float)
                assert 0.0 <= partner["score"] <= 1.0


def test_negative_validation_cases_and_validator_gaps():
    from validation.consistency_validator import ConsistencyValidator
    from validation.semantic_validator import SemanticValidator
    from validation.structural_validator import StructuralValidator

    sv = StructuralValidator()
    sem = SemanticValidator()
    con = ConsistencyValidator()
    gen = SpeculativeParameterGenerator()

    # 1. Invalid structure
    bad_struct = {"title": "Broken", "narrative": "Short."}
    assert sv.validate(bad_struct).passed is False
    assert con.validate(bad_struct).passed is False
    # SemanticValidator does not reject missing structural fields on its own
    assert sem.validate(bad_struct).passed is True

    # 2. Contradictory parameters (monopoly with 20 frontier actors)
    p_contra = gen.generate_parameters(random_seed=200)
    p_contra["technological_concentration"]["market_structure"] = "monopoly"
    p_contra["technological_concentration"]["frontier_actor_count"] = 20
    scen_contra = {
        "id": "sc-contra",
        "title": "Contradictory Params",
        "summary": "A monopoly with twenty frontier actors.",
        "narrative": " ".join(
            ["This scenario describes a monopoly with 20 frontier actors."] * 25
        ),
        "horizon": "25 years",
        "emergence_profile": {
            "mode": p_contra["asi_emergence"]["emergence_mode"],
            "takeoff_speed": p_contra["asi_emergence"]["takeoff_speed"],
            "strategic_decisiveness": p_contra["asi_emergence"][
                "strategic_decisiveness"
            ],
        },
        "regime_tags": {
            "market_structure": "monopoly",
            "regulatory_model": p_contra["governance_regime"]["regulatory_model"],
            "polarity": p_contra["geopolitical_competition"]["polarity"],
        },
        "timeline": ["Year 1: Start"],
        "key_drivers": ["compute"],
        "implications": ["economic"],
        "wildcards": ["breakthrough"],
    }
    assert con.validate(scen_contra, parameters=p_contra).passed is False
    assert sem.validate(scen_contra, parameters=p_contra).passed is True

    # 3. Narrative contradicting its parameters (horizon=45, monopoly vs 2-year decentralized mesh)
    p_mismatch = gen.generate_parameters(random_seed=200)
    p_mismatch["ai_capability_progression"]["horizon_years"] = 45
    p_mismatch["technological_concentration"]["market_structure"] = "monopoly"
    p_mismatch["technological_concentration"]["frontier_actor_count"] = 1
    scen_mismatch = {
        "id": "sc-mismatch",
        "title": "Narrative Contradicts Parameters",
        "summary": "ASI arrives in 2 years via 50 competing open-source startups.",
        "narrative": " ".join(
            [
                "Superintelligence arrived within 2 years through 50 competing open-source labs in a decentralized mesh without any monopoly."
            ]
            * 20
        ),
        "horizon": "45 years",
        "emergence_profile": {
            "mode": p_mismatch["asi_emergence"]["emergence_mode"],
            "takeoff_speed": p_mismatch["asi_emergence"]["takeoff_speed"],
            "strategic_decisiveness": p_mismatch["asi_emergence"][
                "strategic_decisiveness"
            ],
        },
        "regime_tags": {
            "market_structure": "monopoly",
            "regulatory_model": p_mismatch["governance_regime"]["regulatory_model"],
            "polarity": p_mismatch["geopolitical_competition"]["polarity"],
        },
        "timeline": ["Year 1: Start"],
        "key_drivers": ["compute"],
        "implications": ["economic"],
        "wildcards": ["breakthrough"],
    }
    # ConsistencyValidator now rejects narrative prose contradicting horizon/market_structure; SemanticValidator remains prose/echo-only
    assert sem.validate(scen_mismatch, parameters=p_mismatch).passed is True
    res_con = con.validate(scen_mismatch, parameters=p_mismatch)
    assert res_con.passed is False
    assert any(i.code == "NARRATIVE_PARAMETER_CONTRADICTION" for i in res_con.issues)


def test_integrity_cleanup_cancel_pending_idempotent(tmp_path: Path):
    from tools.integrity_report import run_integrity_cleanup

    db_path = tmp_path / "cancel_pending.db"
    db = Database(db_path)
    db.initialize()
    exp = ExperimentRepository(db).create(
        name="Pending Genetic", generation_method="genetic"
    )
    db.close()

    dry = run_integrity_cleanup(db_path, cancel_pending=True, apply=False)
    assert dry["pending_to_cancel_count"] == 1
    assert dry["cancelled_pending_count"] == 0

    first = run_integrity_cleanup(db_path, cancel_pending=True, apply=True)
    assert first["cancelled_pending_count"] == 1
    assert first["backup_path"] is not None

    second = run_integrity_cleanup(db_path, cancel_pending=True, apply=True)
    assert second["pending_to_cancel_count"] == 0
    assert second["cancelled_pending_count"] == 0

    db2 = Database(db_path)
    assert (
        db2.fetchone("SELECT status FROM experiments WHERE id = ?", (exp["id"],))[
            "status"
        ]
        == "cancelled"
    )
    db2.close()
