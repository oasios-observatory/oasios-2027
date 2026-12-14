"""Unit and integration tests for the OASIOS Streamlit interface views."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from core.config_manager import ConfigManager
from interface import (
    analysis_view,
    dashboard,
    evolution_view,
    experiment_view,
    open_services,
    scenario_view,
    signal_view,
)
from parameter_engine.speculative_generator import SpeculativeParameterGenerator


@pytest.fixture
def seeded_ctx(tmp_path: Path):
    saved_env = dict(os.environ)
    db_path = tmp_path / "ui_test.db"
    ctx = open_services(db_path=db_path, with_ollama=False)

    exp_spec = ctx.experiment_manager.create_experiment(
        name="UI Speculative Exp",
        generation_method="speculative",
        random_seed=200,
    )
    gen = SpeculativeParameterGenerator(config=ConfigManager(load_environment=False))
    params = gen.generate_parameters(random_seed=200)
    pset = ctx.parameters.create(
        experiment_id=exp_spec["id"],
        generation_method="speculative",
        parameters=params,
        random_seed=200,
    )
    scen = ctx.scenarios.create(
        experiment_id=exp_spec["id"],
        parameter_set_id=pset["id"],
        generation_method="speculative",
        title="UI Test Scenario",
        summary="Executive summary for UI test.",
        narrative="Catalyst and stabilization narrative.",
        assembled_data={
            "scenario": {
                "title": "UI Test Scenario",
                "executive_summary": "Executive summary for UI test.",
                "narrative_arcs": {"catalyst": "Algorithmic leap."},
                "implications": {"economic": "Productivity surge."},
                "wildcards": ["Wildcard X"],
            }
        },
        random_seed=200,
    )

    sig = ctx.signals.create(
        title="AI Alignment Verification Paper",
        classification="alignment_safety",
        source_name="arxiv",
        relevance_score=0.91,
        confidence_score=0.85,
        content="Formal safety bounds.",
        review_status_at_collection="reviewed",
    )
    ctx.scenarios.add_signal(
        scenario_id=scen["id"],
        signal_id=sig["id"],
        relationship_description="Shaped alignment assumptions.",
    )

    exp_gen = ctx.experiment_manager.create_experiment(
        name="UI Genetic Exp",
        generation_method="genetic",
        random_seed=300,
    )
    gen_row = ctx.evolution.create_generation(
        experiment_id=exp_gen["id"],
        generation_number=0,
        population_size=1,
        statistics={"best_fitness": 0.82, "mean_fitness": 0.82},
    )
    pset_gen = ctx.parameters.create(
        experiment_id=exp_gen["id"],
        generation_method="genetic",
        parameters=params,
        generation_metadata={"stage": "evolution_population"},
        random_seed=300,
    )
    ctx.evolution.create_individual(
        generation_id=gen_row["id"],
        parameter_set_id=pset_gen["id"],
        fitness={"fitness": 0.82},
        rank=1,
    )

    yield ctx
    ctx.close()
    os.environ.clear()
    os.environ.update(saved_env)


def test_dashboard_and_view_loaders_return_expected_data(seeded_ctx):
    dash = dashboard.load_dashboard_overview(seeded_ctx)
    assert dash["counts"]["experiments"] == 2
    assert dash["counts"]["parameter_sets"] == 2
    assert dash["counts"]["scenarios_total"] == 1
    assert dash["counts"]["signals"] == 1
    assert dash["counts"]["evolution_generations"] == 1
    assert dash["counts"]["evolution_individuals"] == 1

    exp_rows = experiment_view.load_experiments_overview(
        seeded_ctx, method_filter="speculative"
    )
    assert len(exp_rows) == 1
    assert exp_rows[0]["name"] == "UI Speculative Exp"

    sc_rows = scenario_view.load_scenarios_list(seeded_ctx)
    assert len(sc_rows) == 1
    detail = scenario_view.load_scenario_detail(seeded_ctx, sc_rows[0]["id"])
    assert detail is not None
    assert len(detail["signals"]) == 1

    sig_data = signal_view.load_signals_overview(seeded_ctx, min_relevance=0.5)
    assert sig_data["filtered_count"] == 1
    assert sig_data["available_classifications"] == ["alignment_safety"]

    evo_data = evolution_view.load_evolution_overview(seeded_ctx)
    assert len(evo_data["genetic_experiments"]) == 1
    assert len(evo_data["generations"]) == 1
    assert len(evo_data["individuals"]) == 1

    analysis_data = analysis_view.load_analysis_overview(
        seeded_ctx, baseline_method="speculative"
    )
    assert "full_report" in analysis_data
    assert "cohorts" in analysis_data
    assert "speculative" in analysis_data["cohorts"]["cohorts"]


def test_render_functions_work_with_mocked_streamlit(seeded_ctx, monkeypatch):
    fake_st = MagicMock()
    fake_st.columns.side_effect = lambda n: [MagicMock() for _ in range(n)]
    fake_st.tabs.side_effect = lambda labels: [MagicMock() for _ in labels]
    fake_st.expander.return_value.__enter__ = lambda s: s
    fake_st.expander.return_value.__exit__ = lambda s, *a: False
    fake_st.selectbox.side_effect = lambda label, options, **kw: options[0]
    fake_st.slider.return_value = 0.0
    fake_st.button.return_value = False

    monkeypatch.setitem(sys.modules, "streamlit", fake_st)

    dashboard.render_overview(seeded_ctx)
    experiment_view.render(seeded_ctx)
    scenario_view.render(seeded_ctx)
    signal_view.render(seeded_ctx)
    evolution_view.render(seeded_ctx)
    analysis_view.render(seeded_ctx)

    assert fake_st.header.call_count >= 6


def test_signal_scrape_and_visualizations(seeded_ctx):
    res = signal_view.run_signal_scrape(seeded_ctx, source="seed_records")
    assert res["source"] == "seed_records"
    assert res["collected_count"] == 2
    assert res["persisted_count"] == 2

    sig_data = signal_view.load_signals_overview(seeded_ctx)
    sig_viz = signal_view.build_signal_visualizations(sig_data)
    assert len(sig_viz["classification_distribution"]) >= 1
    assert len(sig_viz["source_breakdown"]) >= 1
    assert len(sig_viz["relevance_confidence_scatter"]) == 3

    sc_rows = scenario_view.load_scenarios_list(seeded_ctx)
    sc_viz = scenario_view.build_scenario_visualizations(sc_rows)
    assert len(sc_viz["status_by_method"]) == 1
    assert "horizon_distribution" in sc_viz
    assert len(sc_viz["depth_vs_signals"]) == 1


def test_ensure_ollama_client_initializes_when_none(seeded_ctx):
    assert seeded_ctx.ollama_client is None
    client = experiment_view._ensure_ollama_client(seeded_ctx, cold=True)
    assert client is not None
    assert seeded_ctx.ollama_client is client
    assert seeded_ctx.experiment_manager.ollama_client is client
    assert client.keep_alive == 0


def test_signal_scenario_link_builders(seeded_ctx):
    # Link signal to parameter_set as well so Sankey has Signal -> PSet -> Scenario
    scens = seeded_ctx.scenarios.get_all()
    sigs = seeded_ctx.signals.get_all()
    seeded_ctx.parameters.add_signal(
        parameter_set_id=scens[0]["parameter_set_id"],
        signal_id=sigs[0]["id"],
        influence_description="Alignment link",
        influence_weight=0.77,
    )
    dead_sig = seeded_ctx.signals.create(
        title="Unmapped Signal",
        classification="general_weak_signal",
        source_name="feeds",
        relevance_score=0.5,
        confidence_score=0.5,
        content="Does not map to _CLASSIFICATION_DELTAS.",
    )
    assert dead_sig["id"]

    sankey = analysis_view.build_provenance_sankey_data(seeded_ctx)
    assert len(sankey["nodes"]) >= 3
    assert len(sankey["links"]) == 2
    assert sankey["links"][0]["raw_weight"] == 0.77

    mat = analysis_view.build_signal_parameter_matrix_data(seeded_ctx)
    assert len(mat["signal_labels"]) == 2
    assert "Unmapped Signal" in mat["dead_signals"]

    tornado = analysis_view.build_sensitivity_tornado_data(seeded_ctx)
    assert "deltas" in tornado


def test_scenario_status_filters_and_analysis_baseline(seeded_ctx):
    # Ensure draft & validated filters never raise Invalid scenario status
    draft_rows = scenario_view.load_scenarios_list(seeded_ctx, status_filter="draft")
    assert len(draft_rows) == 1
    validated_rows = scenario_view.load_scenarios_list(
        seeded_ctx, status_filter="validated"
    )
    assert validated_rows == []

    # Add a genetic candidate parameter set (non-evolution_population) so genetic cohort is present
    gen_exps = [
        e
        for e in seeded_ctx.experiments.get_all()
        if e["generation_method"] == "genetic"
    ]
    spec_psets = [
        p
        for p in seeded_ctx.parameters.get_all()
        if p["generation_method"] == "speculative"
    ]
    seeded_ctx.parameters.create(
        experiment_id=gen_exps[0]["id"],
        generation_method="genetic",
        parameters=spec_psets[0]["parameters"],
        generation_metadata={"stage": "candidate"},
        random_seed=301,
    )

    # Ensure changing baseline_method changes comparisons_vs_baseline keys
    ana_spec = analysis_view.load_analysis_overview(
        seeded_ctx, baseline_method="speculative"
    )
    ana_gen = analysis_view.load_analysis_overview(
        seeded_ctx, baseline_method="genetic"
    )
    assert ana_spec["cohorts"]["baseline_cohort"] == "speculative"
    assert ana_gen["cohorts"]["baseline_cohort"] == "genetic"
    assert "genetic_vs_speculative" in ana_spec["cohorts"]["comparisons_vs_baseline"]
    assert "speculative_vs_genetic" in ana_gen["cohorts"]["comparisons_vs_baseline"]


def test_scenario_extended_search_parameters(seeded_ctx):
    assert (
        len(scenario_view.load_scenarios_list(seeded_ctx, search_text="UI Test")) == 1
    )
    assert (
        len(
            scenario_view.load_scenarios_list(seeded_ctx, search_text="nonexistent-xyz")
        )
        == 0
    )
    assert len(scenario_view.load_scenarios_list(seeded_ctx, min_signals=1)) == 1
    assert len(scenario_view.load_scenarios_list(seeded_ctx, min_signals=2)) == 0
    assert len(scenario_view.load_scenarios_list(seeded_ctx, seed_filter=200)) == 1
    assert len(scenario_view.load_scenarios_list(seeded_ctx, seed_filter=999)) == 0


def test_signal_trends_and_dashboard_telemetry(seeded_ctx):
    overview = dashboard.load_dashboard_overview(seeded_ctx)
    assert "resource_telemetry" in overview
    assert overview["resource_telemetry"]["process_rss_mb"] >= 0.0

    # Add a second signal sharing a keyword with the seeded signal so TrendDetector triggers
    seeded_ctx.signals.create(
        source_name="github",
        signal_type="repository",
        title="Oversight Benchmark Evaluation v2",
        content="Alignment oversight benchmark for frontier AI safety.",
        classification="alignment_and_safety",
        relevance_score=0.9,
        confidence_score=0.85,
    )
    sig_data = signal_view.load_signals_overview(seeded_ctx)
    assert "analysis_summary" in sig_data
    assert sig_data["analysis_summary"]["total_signals"] >= 2
    assert isinstance(sig_data["trends"], list)
    assert len(sig_data["trends"]) >= 1


def test_feed_presets_and_custom_feed_catalog(tmp_path):
    import json

    feeds_path = Path(__file__).resolve().parents[1] / "config" / "feeds.json"
    raw_catalog = json.loads(feeds_path.read_text(encoding="utf-8"))
    expected_count = len(raw_catalog["sources"])
    assert expected_count > 0

    catalog = signal_view.load_feed_catalog()
    assert catalog["category"] == "AI_AGI_ASI"
    assert len(catalog["sources"]) == expected_count
    assert "Frontier Labs" in catalog["presets"]
    assert "Alignment & Safety Research" in catalog["presets"]
    assert "All AI_AGI_ASI Sources" in catalog["presets"]

    urls = signal_view.resolve_preset_feed_urls(
        "Frontier Labs",
        custom_urls=["https://example.org/custom.xml"],
        catalog=catalog,
    )
    assert "https://openai.com/news/rss.xml" in urls
    assert "https://example.org/custom.xml" in urls

    temp_feeds = tmp_path / "feeds.json"
    temp_feeds.write_text(feeds_path.read_text(encoding="utf-8"), encoding="utf-8")
    added = signal_view.save_custom_feed(
        "Custom AI Lab",
        "https://custom-ai.example.org/feed.xml",
        focus=["AGI", "evals"],
        preset="Custom Feeds",
        feeds_path=temp_feeds,
    )
    assert added["name"] == "Custom AI Lab"
    reloaded = signal_view.load_feed_catalog(temp_feeds)
    assert len(reloaded["sources"]) == expected_count + 1
    assert "Custom AI Lab" in reloaded["presets"]["Custom Feeds"]
    assert "Custom AI Lab" in reloaded["presets"]["All AI_AGI_ASI Sources"]


def test_list_installed_ollama_models_and_scenario_method(seeded_ctx):
    class FakeClient:
        model = "Gemma3:4b"

        def get_model_names(self):
            return ["qwen2.5:3b", "Gemma3:4b", "llama3.2:latest"]

    seeded_ctx.ollama_client = FakeClient()
    models = experiment_view.list_installed_ollama_models(seeded_ctx)
    assert models == ["Gemma3:4b", "qwen2.5:3b", "llama3.2:latest"]

    # Verify ExecutionManager forwards generation_method to ScenarioGenerator
    from core.execution_manager import ExecutionManager

    exp = seeded_ctx.experiment_manager.create_experiment(
        name="Evidence Method Check",
        generation_method="evidence_based",
        random_seed=200,
    )
    fake_payload = {
        "title": "Evidence Method Scenario",
        "executive_summary": "Scenario preserving evidence_based generation method across pipeline.",
        "narrative_arcs": {
            "catalyst": "Catalyst signals trigger focused safety and compute benchmarks.",
            "acceleration": "Capability scaling accelerates under international oversight.",
            "inflection_point": "Verifiable compute treaties stabilize frontier deployments.",
            "stabilization": "Aligned systems support resilient governance.",
        },
        "implications": {
            "geopolitical": "Treaties balance multipolar competition.",
            "economic": "Compute dividends widen productivity benefits.",
            "societal": "Public trust remains anchored in transparency.",
            "alignment": "Corrigibility protocols contain deception risk.",
        },
        "wildcards": [
            "Unexpected interpretability breakthrough.",
            "Supply constraint.",
        ],
    }

    class FakeOllama:
        model = "Gemma3:4b"
        temperature = 0.7
        keep_alive = 0

        def require_connection(self):
            return None

        def ensure_cold_start(self):
            return True

        def get_model_digest(self, model=None):
            return "sha256:test"

        def generate_json(self, **kwargs):
            return fake_payload

    seeded_ctx.ollama_client = FakeOllama()
    seeded_ctx.experiment_manager.ollama_client = FakeOllama()
    from scenario_engine.scenario_generator import ScenarioGenerator

    sg = ScenarioGenerator(
        database=seeded_ctx.database,
        config=seeded_ctx.config,
        logger_manager=seeded_ctx.logger_manager,
        ollama_client=FakeOllama(),
        scenario_repository=seeded_ctx.scenarios,
    )
    exec_mgr = ExecutionManager(
        experiment_manager=seeded_ctx.experiment_manager,
        scenario_generator=sg,
    )
    res = exec_mgr.run_experiment(str(exp["id"]), scenario_count=1, require_ollama=True)
    assert len(res.results) == 1
    stored = seeded_ctx.scenarios.get_by_id(res.results[0].scenario_id)
    assert stored["generation_method"] == "evidence_based"


def test_offline_interface_views_smoke_empty_db_and_ingestion_timing_label(
    tmp_path, monkeypatch
):
    ctx = open_services(db_path=tmp_path / "empty_ui.db", with_ollama=False)
    try:
        fake_st = MagicMock()
        fake_st.columns.side_effect = lambda n: [MagicMock() for _ in range(n)]
        fake_st.tabs.side_effect = lambda labels: [MagicMock() for _ in labels]
        fake_st.expander.return_value.__enter__ = lambda s: s
        fake_st.expander.return_value.__exit__ = lambda s, *a: False
        fake_st.selectbox.side_effect = lambda label, options, **kw: (
            options[0] if options else None
        )
        fake_st.multiselect.side_effect = (
            lambda label, options, default=None, **kw: default or []
        )
        fake_st.slider.return_value = 0.0
        fake_st.button.return_value = False
        fake_st.checkbox.return_value = True

        monkeypatch.setitem(sys.modules, "streamlit", fake_st)
        for mod in (
            dashboard,
            experiment_view,
            scenario_view,
            signal_view,
            evolution_view,
            analysis_view,
        ):
            monkeypatch.setattr(mod, "st", fake_st, raising=False)

        dashboard.render_overview(ctx)
        experiment_view.render(ctx)
        scenario_view.render(ctx)
        signal_view.render(ctx)
        evolution_view.render(ctx)
        analysis_view.render(ctx)

        captions = [
            str(call.args[0]) for call in fake_st.caption.call_args_list if call.args
        ]
        assert any("Signal Collection Curve (ingestion timing)" in c for c in captions)
    finally:
        ctx.close()


def test_governance_view_human_review_and_smoke(tmp_path, monkeypatch):
    import json
    import shutil

    from interface import governance_view

    root = Path(__file__).resolve().parents[1]
    tmp_json = tmp_path / "source_registry.json"
    tmp_yaml = tmp_path / "sources.yaml"
    shutil.copy2(root / "config" / "source_registry.json", tmp_json)
    shutil.copy2(root / "config" / "sources.yaml", tmp_yaml)

    ctx = open_services(db_path=tmp_path / "gov_ui.db", with_ollama=False)
    try:
        # Must refuse empty reviewer or unchecked boxes
        with pytest.raises(ValueError):
            governance_view.submit_human_source_review(
                ctx,
                "github",
                reviewer_name="",
                access_class="CONDITIONAL",
                tos_checked=True,
                scope_checked=True,
                rate_checked=True,
                json_path=tmp_json,
                yaml_path=tmp_yaml,
            )
        with pytest.raises(ValueError):
            governance_view.submit_human_source_review(
                ctx,
                "github",
                reviewer_name="Alice",
                access_class="CONDITIONAL",
                tos_checked=True,
                scope_checked=False,
                rate_checked=True,
                json_path=tmp_json,
                yaml_path=tmp_yaml,
            )

        # Valid human review updates JSON, YAML, and SQLite
        updated = governance_view.submit_human_source_review(
            ctx,
            "github",
            reviewer_name="Alice",
            access_class="CONDITIONAL",
            tos_checked=True,
            scope_checked=True,
            rate_checked=True,
            json_path=tmp_json,
            yaml_path=tmp_yaml,
        )
        assert updated["reviewed"] is True
        assert updated["reviewer"] == "Alice"
        j_data = json.loads(tmp_json.read_text(encoding="utf-8"))["sources"]["github"]
        assert j_data["reviewed"] is True
        db_row = ctx.database.fetchone(
            "SELECT reviewed, reviewer FROM source_registry WHERE source_id = 'github'"
        )
        assert db_row["reviewed"] == 1
        assert db_row["reviewer"] == "Alice"

        # Revoke resets to unreviewed
        revoked = governance_view.revoke_source_review(
            ctx, "github", json_path=tmp_json, yaml_path=tmp_yaml
        )
        assert revoked["reviewed"] is False
        assert revoked["reviewer"] is None

        # Smoke render
        fake_st = MagicMock()
        fake_st.columns.side_effect = lambda n: [MagicMock() for _ in range(n)]
        fake_st.selectbox.side_effect = lambda label, options, **kw: (
            options[0] if options else None
        )
        fake_st.text_input.return_value = ""
        fake_st.checkbox.return_value = False
        fake_st.button.return_value = False
        monkeypatch.setitem(sys.modules, "streamlit", fake_st)
        governance_view.render(ctx)
        assert fake_st.header.called
    finally:
        ctx.close()
