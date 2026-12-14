"""Tests for Session 24: Help & Docs page, PAGE_GUIDES, term(), banners, wording audit, and check_docs.py."""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from core.version import APP_VERSION
from interface import (
    banners,
    docs_helper,
    help_view,
    multi_asi_view,
    open_services,
    scenario_view,
)
from interface.ui_guides import PAGE_GUIDES
from tools.check_docs import run_docs_check

ROOT = Path(__file__).resolve().parents[1]

NAV_TO_GUIDE_KEY: dict[str, str] = {
    "Dashboard": "overview",
    "Setup Checklist": "setup",
    "Experiments": "experiments",
    "Scenarios": "scenarios",
    "Signals": "signals",
    "Evolution": "evolution",
    "Analysis": "analysis",
    "Claims": "claims",
    "World Indicators": "indicators",
    "Hypotheses": "hypotheses",
    "Consistency Matrix": "consistency",
    "Trends": "trends",
    "Time-Series Workbench": "workbench",
    "Signposts": "signposts",
    "Review & Releases": "triggers",
    "Stress Test": "wildcards",
    "Source Governance": "governance",
    "Elicitation": "elicitation",
    "Knowledge Graph": "knowledge_graph",
    "Backtesting": "backtesting",
    "Simulation": "simulation",
    "Multi-ASI": "multi_asi",
    "Help & Docs": "help",
}

REQUIRED_GUIDE_KEYS = (
    "purpose",
    "how_to_read",
    "limits",
    "related_terms",
    "workflow",
    "elements",
    "filters",
    "active_guidelines",
)


def test_every_navigation_page_has_complete_guide():
    dash_text = (ROOT / "interface" / "dashboard.py").read_text(encoding="utf-8")
    gm = re.search(
        r"_NAV_GROUPS\s*(?::[^=]+)?=\s*\{(.*?)\n\s*\}",
        dash_text,
        re.DOTALL,
    )
    if gm is not None:
        nav_pages = []
        for list_m in re.finditer(r":\s*\[(.*?)\]", gm.group(1), re.DOTALL):
            nav_pages.extend(re.findall(r'"([^"]+)"', list_m.group(1)))
    else:
        m = re.search(
            r'st\.sidebar\.radio\(\s*"Navigation",\s*\[(.*?)\]',
            dash_text,
            re.DOTALL,
        )
        assert m is not None
        nav_pages = re.findall(r'"([^"]+)"', m.group(1))
    assert "Help & Docs" in nav_pages
    for page in nav_pages:
        assert page in NAV_TO_GUIDE_KEY, f"Missing guide mapping for nav page {page!r}"
        g_key = NAV_TO_GUIDE_KEY[page]
        assert g_key in PAGE_GUIDES, f"Missing PAGE_GUIDES entry {g_key!r}"
        guide = PAGE_GUIDES[g_key]
        for rk in REQUIRED_GUIDE_KEYS:
            assert (
                rk in guide and guide[rk]
            ), f"PAGE_GUIDES[{g_key!r}] missing or empty key {rk!r}"


def test_help_page_renders_docs_search_and_about(tmp_path: Path, monkeypatch):
    ctx = open_services(db_path=tmp_path / "help.db", with_ollama=False)
    try:
        ov = help_view.load_help_overview(ctx)
        # methodology.md is real (>30 lines); any stub/missing doc shows "Document not yet written"
        assert ov["documents"]["methodology"]["is_stub"] is False
        assert ov["documents"]["methodology"]["toc"]
        for doc_info in ov["documents"].values():
            if doc_info["is_stub"]:
                assert doc_info["message"] == "Document not yet written"
            else:
                assert doc_info["message"] is None
                assert doc_info["content"]

        # Explicit stub/missing check on isolated temp root
        stub_root = tmp_path / "stub_docs"
        (stub_root / "docs").mkdir(parents=True)
        (stub_root / "docs" / "installation.md").write_text(
            "# Install\nStub.\n", encoding="utf-8"
        )
        stub_ov = help_view.load_help_overview(ctx, project_root=stub_root)
        assert (
            stub_ov["documents"]["installation"]["message"]
            == "Document not yet written"
        )
        assert (
            stub_ov["documents"]["user_guide"]["message"] == "Document not yet written"
        )

        # Search returns known snippet from docs/methodology.md
        hits = docs_helper.search_docs("possibility space")
        assert len(hits) >= 1
        assert any(h["doc_key"] == "methodology" for h in hits)
        assert any("**possibility space**" in h["snippet"].lower() for h in hits)

        # About metadata + stale review warning
        about = ov["about"]
        assert about["app_version"] == APP_VERSION
        assert about["schema_version"].isdigit()
        assert str(ctx.db_path) == about["db_path"]
        assert all("stale_review" in d for d in about["documents"])

        stale_root = tmp_path / "stale_docs"
        (stale_root / "docs").mkdir(parents=True)
        (stale_root / "docs" / "methodology.md").write_text(
            "---\nversion: 0.1.0\nreviewed: 2020-01-01\n---\n# Method\n"
            + "\n".join(f"Line {i}" for i in range(35)),
            encoding="utf-8",
        )
        stale_ov = help_view.load_help_overview(ctx, project_root=stale_root)
        assert any(d["stale_review"] is True for d in stale_ov["about"]["documents"])

        # Smoke render
        fake_st = MagicMock()
        fake_st.columns.side_effect = lambda n: [MagicMock() for _ in range(n)]
        fake_st.tabs.side_effect = lambda labels: [MagicMock() for _ in labels]
        fake_st.text_input.return_value = "possibility space"
        monkeypatch.setitem(sys.modules, "streamlit", fake_st)
        help_view.render(ctx)
        assert fake_st.header.called
    finally:
        ctx.close()


def test_term_helper_returns_definition_and_fails_on_unknown(tmp_path: Path):
    # Fixture glossary with key terms
    g_path = tmp_path / "GLOSSARY.md"
    g_path.write_text(
        "# Glossary\n\n"
        "- **Indicator alignment**: Independent evidence count per archetype; not probability.\n"
        "- **Well-formed**: Passes structural, semantic, and consistency checks.\n",
        encoding="utf-8",
    )
    res = docs_helper.term("indicator alignment", glossary_path=g_path)
    assert res.label == "Indicator alignment"
    assert "not probability" in res

    with pytest.raises(KeyError, match="missing"):
        docs_helper.term("unknown_nonexistent_term", glossary_path=g_path)


def test_wording_audit_no_validated_or_archetype_probability():
    # Check PAGE_GUIDES prose for "validated" (excluding backticked DB column `scenarios_validated`)
    for key, guide in PAGE_GUIDES.items():
        cleaned = str(guide).replace("scenarios_validated", "")
        assert (
            "validated" not in cleaned.lower()
        ), f"PAGE_GUIDES[{key!r}] still contains 'validated'"

    # Check UI display calls in interface/
    ui_call_re = re.compile(
        r"""st\.(?:header|subheader|caption|markdown|metric|success|info|warning|error)\(([^)]+)\)"""
    )
    for py_file in sorted((ROOT / "interface").glob("*.py")):
        text = py_file.read_text(encoding="utf-8")
        for m in ui_call_re.finditer(text):
            arg = m.group(1)
            arg_no_db = arg.replace("scenarios_validated", "").replace(
                "outcome['validated']", ""
            )
            assert (
                "validated" not in arg_no_db.lower()
            ), f"UI text in {py_file.name} contains 'validated': {arg}"
        # Never use probability or likelihood next to archetype in UI text
        for line_no, line in enumerate(text.splitlines(), start=1):
            low = line.lower()
            if "archetype" in low and ("probability" in low or "likelihood" in low):
                # Allow explicit negation banners ("not probability or likelihood")
                assert (
                    "not probability" in low or "never" in low
                ), f"{py_file.name}:{line_no} pairs archetype with probability/likelihood: {line.strip()}"


def _write_full_doc(
    path: Path, title: str, extra_lines: list[str] | None = None
) -> None:
    lines = [
        "---",
        f"version: {APP_VERSION}",
        "reviewed: 2026-12-07",
        "---",
        f"# {title}",
        "",
    ]
    if extra_lines:
        lines.extend(extra_lines)
    while sum(1 for ln in lines if ln.strip()) < 32:
        lines.append(f"Documentation line {len(lines)} for {title}.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_check_docs_passes_when_complete_and_fails_on_stub_or_missing_button(
    tmp_path: Path,
):
    shutil.copytree(ROOT / "interface", tmp_path / "interface")
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()

    glossary_lines = [
        f"- **{t}**: Definition of {t}." for t in docs_helper.KEY_GLOSSARY_TERMS
    ]
    _write_full_doc(docs_dir / "GLOSSARY.md", "OASIOS Glossary", glossary_lines)
    _write_full_doc(docs_dir / "methodology.md", "OASIOS Methodology")
    _write_full_doc(docs_dir / "installation.md", "Installation")
    _write_full_doc(docs_dir / "experiments.md", "Experiments")
    _write_full_doc(docs_dir / "MULTI_ASI_PROTOCOL.md", "Multi-ASI Protocol")
    _write_full_doc(docs_dir / "TIMESERIES_GUIDE.md", "Time-Series Guide")
    _write_full_doc(
        docs_dir / "USER_GUIDE.md",
        "User Guide",
        [
            "Click **Save Human Review** to persist a source review.",
            "See [Methodology](methodology.md#oasios-methodology) for details.",
        ],
    )

    ok_report = run_docs_check(project_root=tmp_path)
    assert ok_report["ok"] is True, ok_report["errors"]

    # Stub document fails
    (docs_dir / "installation.md").write_text("# Install\nStub.\n", encoding="utf-8")
    stub_report = run_docs_check(project_root=tmp_path)
    assert stub_report["ok"] is False
    assert any("Stub document" in e for e in stub_report["errors"])

    # Restore installation.md, add nonexistent button label to USER_GUIDE.md
    _write_full_doc(docs_dir / "installation.md", "Installation")
    (docs_dir / "USER_GUIDE.md").write_text(
        (docs_dir / "USER_GUIDE.md").read_text(encoding="utf-8")
        + "\nClick **Nonexistent Magic Button** to crash.\n",
        encoding="utf-8",
    )
    btn_report = run_docs_check(project_root=tmp_path)
    assert btn_report["ok"] is False
    assert "Nonexistent Magic Button" in btn_report["missing_controls"]


def test_banners_appear_when_conditions_hold_and_not_otherwise():
    # Exploratory (<30 per condition)
    assert (
        banners.evaluate_exploratory_banner({"speculative": 10, "evidence_based": 35})
        == banners.BANNER_EXPLORATORY
    )
    assert (
        banners.evaluate_exploratory_banner({"speculative": 30, "evidence_based": 35})
        is None
    )
    assert banners.evaluate_exploratory_banner({}) is None

    # Unreviewed sources
    assert (
        banners.evaluate_unreviewed_banner(
            [{"review_status_at_collection": "unreviewed"}]
        )
        == banners.BANNER_UNREVIEWED_SOURCES
    )
    assert (
        banners.evaluate_unreviewed_banner(
            [{"review_status_at_collection": "reviewed"}]
        )
        is None
    )
    assert banners.evaluate_unreviewed_banner(True) == banners.BANNER_UNREVIEWED_SOURCES
    assert banners.evaluate_unreviewed_banner(False) is None

    # Conditional intervals
    assert banners.evaluate_interval_banner(True) == banners.BANNER_INTERVAL_CONDITIONAL
    assert banners.evaluate_interval_banner(False) is None

    # Indicator alignment disclaimer
    assert (
        banners.evaluate_alignment_banner(True)
        == banners.BANNER_ALIGNMENT_NOT_PROBABILITY
    )
    assert banners.evaluate_alignment_banner(False) is None


def test_multi_asi_view_overview_and_smoke_render(tmp_path: Path, monkeypatch):
    ctx = open_services(db_path=tmp_path / "masi.db", with_ollama=False)
    try:
        ov = multi_asi_view.load_multi_asi_overview(ctx)
        assert "exploration" in ov
        assert "three_way" in ov
        assert ov["three_way"]["status"] == "blocked"

        fake_st = MagicMock()
        fake_st.columns.side_effect = lambda n: [MagicMock() for _ in range(n)]
        fake_st.tabs.side_effect = lambda labels: [MagicMock() for _ in labels]
        fake_st.selectbox.side_effect = lambda label, options, **kw: (
            options[0] if options else None
        )
        fake_st.number_input.return_value = 4
        fake_st.button.return_value = False
        monkeypatch.setitem(sys.modules, "streamlit", fake_st)
        multi_asi_view.render(ctx)
        assert fake_st.header.called
    finally:
        ctx.close()


def test_scenario_view_multi_asi_filter_and_columns(tmp_path: Path):
    from core.config_manager import ConfigManager
    from parameter_engine.speculative_generator import SpeculativeParameterGenerator

    ctx = open_services(db_path=tmp_path / "sc_masi.db", with_ollama=False)
    try:
        exp = ctx.experiment_manager.create_experiment(
            name="MASI Filter Exp", generation_method="speculative", random_seed=10
        )
        gen = SpeculativeParameterGenerator(
            config=ConfigManager(load_environment=False)
        )
        p_single = gen.generate_parameters(random_seed=10)
        p_multi = dict(p_single)
        p_multi["multi_asi"] = {
            "number_of_asis": "two_to_three",
            "coordination_regime": "competitive_arms_race",
            "capability_distribution": "asymmetric_leader",
            "governance_scope": "bilateral_treaty",
        }
        ps1 = ctx.parameters.create(
            experiment_id=exp["id"],
            generation_method="speculative",
            parameters=p_single,
            random_seed=10,
        )
        ps2 = ctx.parameters.create(
            experiment_id=exp["id"],
            generation_method="speculative",
            parameters=p_multi,
            random_seed=11,
        )
        ctx.scenarios.create(
            experiment_id=exp["id"],
            parameter_set_id=ps1["id"],
            generation_method="speculative",
            title="Single ASI Scenario",
            summary="Summary 1",
            narrative="Narrative 1",
            assembled_data={"scenario": {"title": "Single ASI Scenario"}},
            random_seed=10,
        )
        ctx.scenarios.create(
            experiment_id=exp["id"],
            parameter_set_id=ps2["id"],
            generation_method="speculative",
            title="Multi ASI Scenario",
            summary="Summary 2",
            narrative="Narrative 2",
            assembled_data={"scenario": {"title": "Multi ASI Scenario"}},
            schema_version="2.0",
            random_seed=11,
        )

        all_rows = scenario_view.load_scenarios_list(ctx, multi_asi_filter="all")
        assert len(all_rows) == 2
        by_title = {r["title"]: r for r in all_rows}
        assert by_title["Single ASI Scenario"]["is_multi_asi"] is False
        assert by_title["Single ASI Scenario"]["number_of_asis"] == "not specified"
        assert by_title["Multi ASI Scenario"]["is_multi_asi"] is True
        assert by_title["Multi ASI Scenario"]["schema_version"] == "2.0"
        assert by_title["Multi ASI Scenario"]["number_of_asis"] == "two_to_three"

        only_m = scenario_view.load_scenarios_list(
            ctx, multi_asi_filter="multi_asi_only"
        )
        assert [r["title"] for r in only_m] == ["Multi ASI Scenario"]

        only_s = scenario_view.load_scenarios_list(
            ctx, multi_asi_filter="single_asi_only"
        )
        assert [r["title"] for r in only_s] == ["Single ASI Scenario"]
    finally:
        ctx.close()


def test_end_to_end_multi_asi_generation_marks_schema_v2_and_uses_multi_asi_prompt(
    tmp_path: Path,
):
    from core.execution_manager import ExecutionManager

    ctx = open_services(db_path=tmp_path / "e2e_masi.db", with_ollama=False)
    try:
        captured_prompts: list[str] = []

        class FakeOllama:
            model = "Gemma3:4b"
            model_digest = "sha256:testdigest"

            def generate_json(self, *, prompt: str, **kwargs):
                captured_prompts.append(prompt)
                return {
                    "scenario": {
                        "title": "Dual-System Parity",
                        "executive_summary": "Two independent ASIs—Aegis and Helios—co-evolve.",
                        "narrative_arcs": {
                            "catalyst": "Aegis and Helios reach capability parity.",
                            "acceleration": "Both systems scale in parallel.",
                            "inflection_point": "A joint treaty binds Aegis and Helios.",
                            "stabilization": "Bipolar coordination stabilizes.",
                        },
                        "implications": {
                            "economic": "Shared productivity gains.",
                            "geopolitical": "Bipolar equilibrium.",
                            "societal": "Dual oversight institutions.",
                            "alignment": "Cross-system verification.",
                        },
                        "wildcards": ["Compute shock"],
                        "target_horizon_years": 15,
                        "emergence_profile": {
                            "takeoff_speed": "moderate_years",
                            "coordination_regime": "cooperative",
                        },
                        "regime_tags": ["bipolar", "treaty"],
                    }
                }

        ctx.ollama_client = FakeOllama()
        ctx.experiment_manager.ollama_client = ctx.ollama_client

        exp = ctx.experiment_manager.create_experiment(
            name="E2E Multi-ASI",
            generation_method="speculative",
            random_seed=42,
        )
        executor = ExecutionManager(ctx.experiment_manager)
        res = executor.run_experiment(
            str(exp["id"]),
            scenario_count=1,
            require_ollama=False,
            multi_asi=True,
        )
        assert res.validated + res.rejected == 1
        assert captured_prompts, "Expected NarrativeGenerator to be called"
        assert "Multi-ASI cardinality and naming rules" in captured_prompts[0]
        assert "Multi-ASI specification (multi_asi):" in captured_prompts[0]

        psets = ctx.parameters.get_by_experiment(str(exp["id"]))
        assert len(psets) == 1
        assert psets[0]["schema_version"] == "2.0"
        assert isinstance(psets[0].get("multi_asi"), dict)

        sc_rows = scenario_view.load_scenarios_list(
            ctx, multi_asi_filter="multi_asi_only"
        )
        assert len(sc_rows) == 1
        assert sc_rows[0]["is_multi_asi"] is True
        assert sc_rows[0]["schema_version"] == "2.0"
        assert sc_rows[0]["number_of_asis"] in ("one", "two_to_three", "many")
    finally:
        ctx.close()
