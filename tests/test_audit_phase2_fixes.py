"""Phase 2 audit regression tests: canonical counts, wording, guides, taxonomy, charts, help, and safeguards."""

from __future__ import annotations

import ast
import inspect
import shutil
from pathlib import Path

from analysis import chart_builders
from analysis.canonical_counts import (
    LEGACY_TAXONOMY_ALIASES,
    TAXONOMY_INFLUENCE_MAP,
    get_canonical_archetype_summary,
    get_canonical_matrix_summary,
    get_canonical_registry_counts,
    get_canonical_scenario_counts,
    get_canonical_signal_counts,
    get_canonical_strata_counts,
    resolve_taxonomy_category,
)
from analysis.report_findings import evaluate_report_findings
from interface import open_services
from interface.analysis_view import load_analysis_overview
from interface.dashboard import load_dashboard_overview
from interface.docs_helper import (
    discover_help_documents,
    get_about_metadata,
    is_doc_older_than_app,
)
from interface.governance_view import load_governance_overview
from interface.multi_asi_view import load_multi_asi_overview
from interface.signal_view import load_signals_overview
from interface.ui_guides import PAGE_GUIDES
from parameter_engine.evidence_generator import _CLASSIFICATION_DELTAS
from signal_intelligence.connectors.credibility import ASI_TAXONOMY_CATEGORIES


def test_canonical_counts_consistency_across_views(tmp_path: Path) -> None:
    """Dashboard, views, and canonical helpers agree on all counts for a fixture database."""
    src_db = Path("data/fixture_oasios.db")
    assert src_db.exists(), "Expected data/fixture_oasios.db fixture"
    db_copy = tmp_path / "fixture.db"
    shutil.copy2(src_db, db_copy)

    ctx = open_services(db_path=str(db_copy), with_ollama=False)
    try:
        sc_canon = get_canonical_scenario_counts(ctx)
        sig_canon = get_canonical_signal_counts(ctx, reviewed_only=True)
        reg_canon = get_canonical_registry_counts(ctx)
        mat_canon = get_canonical_matrix_summary()
        strata_canon = get_canonical_strata_counts(ctx)
        arch_canon = get_canonical_archetype_summary(ctx)

        dash = load_dashboard_overview(ctx)
        assert dash["counts"]["scenarios_total"] == sc_canon["total"]
        assert dash["counts"]["scenarios_validated"] == sc_canon["well_formed"]
        assert dash["counts"]["scenarios_rejected"] == sc_canon["rejected"]
        assert dash["counts"]["signals"] == sig_canon["total"]

        gov = load_governance_overview(ctx)
        assert gov["total"] == reg_canon["total"]
        assert gov["reviewed"] == reg_canon["reviewed"]
        assert gov["open_count"] == reg_canon["open"]
        assert gov["excluded_count"] == reg_canon["excluded"]

        masi = load_multi_asi_overview(ctx)
        assert masi["matrix_summary"]["counts"] == mat_canon["counts"]
        assert masi["strata_summary"]["rows"] == strata_canon["rows"]

        sig_view = load_signals_overview(ctx, reviewed_only=True)
        assert sig_view["total_count"] == sig_canon["total"]
        assert sig_view["corroborated_groups"] == sig_canon["corroborated_groups"]

        ana_view = load_analysis_overview(ctx)
        assert (ana_view["archetypes"] or {}).get("k") == arch_canon.get("k")
    finally:
        ctx.close()


def test_no_validated_in_ui_strings() -> None:
    """UI guides and user-facing selectbox options must not expose 'validated'."""
    for key, guide in PAGE_GUIDES.items():
        for field_name, val in guide.items():
            text = " ".join(val) if isinstance(val, list) else str(val)
            assert (
                "validated" not in text.lower()
            ), f"PAGE_GUIDES[{key!r}][{field_name!r}] contains 'validated'"

    for py_path in sorted(Path("interface").glob("*.py")):
        tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr == "selectbox":
                    for arg in node.args:
                        if isinstance(arg, ast.List):
                            for elt in arg.elts:
                                if isinstance(elt, ast.Constant) and isinstance(
                                    elt.value, str
                                ):
                                    assert (
                                        elt.value.lower() != "validated"
                                    ), f"{py_path.name} selectbox still lists 'validated'"


def test_every_page_has_complete_guide() -> None:
    """All 23 sidebar pages have a complete guide with all 6 required keys."""
    expected_pages = {
        "overview",
        "setup",
        "experiments",
        "scenarios",
        "signals",
        "evolution",
        "analysis",
        "claims",
        "indicators",
        "hypotheses",
        "consistency",
        "trends",
        "workbench",
        "signposts",
        "triggers",
        "wildcards",
        "governance",
        "elicitation",
        "knowledge_graph",
        "backtesting",
        "simulation",
        "multi_asi",
        "help",
    }
    assert expected_pages.issubset(set(PAGE_GUIDES.keys()))
    required_keys = (
        "purpose",
        "how_to_read",
        "limits",
        "workflow",
        "related_terms",
        "controls",
    )
    for page_key in expected_pages:
        guide = PAGE_GUIDES[page_key]
        for rk in required_keys:
            assert guide.get(rk), f"Guide {page_key!r} missing {rk!r}"


def test_taxonomy_labels_map_to_influence_or_none() -> None:
    """Every 15-category label maps to an influence-model entry or 'none', and aliases resolve."""
    for cat in (*ASI_TAXONOMY_CATEGORIES, "unclassified"):
        assert cat in TAXONOMY_INFLUENCE_MAP
        entry = TAXONOMY_INFLUENCE_MAP[cat]["influence_entry"]
        assert entry == "none" or entry in _CLASSIFICATION_DELTAS

    for legacy, canonical in LEGACY_TAXONOMY_ALIASES.items():
        assert resolve_taxonomy_category(legacy) == canonical
        assert canonical in (*ASI_TAXONOMY_CATEGORIES, "unclassified")


def test_chart_builders_empty_and_metadata() -> None:
    """All chart builders return insufficient_data on empty data and include n, scope, and label metadata."""
    for fn_name, fn in inspect.getmembers(chart_builders, inspect.isfunction):
        if not fn_name.startswith("build_"):
            continue
        res = fn([]) if fn_name == "build_effect_ranking" else fn({})
        assert (
            res.get("status") == "insufficient_data"
        ), f"{fn_name} did not return insufficient_data on empty input"
        meta = res.get("metadata") or {}
        for k in ("n", "scope", "label_type", "badge"):
            assert k in meta, f"{fn_name} missing metadata[{k!r}]"

    masi_res = chart_builders.build_multi_asi_rejection_chart(
        {
            "by_method": {"direct": {"total": 4, "rejected": 1}},
            "by_cell": {"two_to_three": {"total": 3, "rejected": 0}},
        },
        {"scope": "test"},
    )
    assert masi_res["status"] == "ok"
    labels = [r["label"] for r in masi_res["data_rows"]]
    assert any(lbl.startswith("Method:") for lbl in labels)
    assert any(lbl.startswith("Cell:") for lbl in labels)
    assert masi_res["spec"]["x_key"] == "label"

    cov_res = chart_builders.build_signal_coverage_adjusted_chart(
        {
            "series": [
                {
                    "period": "2026-W47",
                    "classification": "compute_and_hardware",
                    "share": 0.5,
                },
                {
                    "period": "2026-W48",
                    "classification": "compute_and_hardware",
                    "share": 0.4,
                },
                {
                    "period": "2026-W49",
                    "classification": "alignment_and_safety",
                    "share": 0.6,
                },
            ]
        },
        {"scope": "test"},
    )
    assert cov_res["status"] == "ok"
    assert "share" in cov_res["spec"]["y_keys"]


def test_help_docs_discovery_and_version_checks() -> None:
    """All docs/*.md files are discovered and version comparison detects older docs."""
    docs_map = discover_help_documents()
    rel_paths = {v["rel_path"] for v in docs_map.values()}
    for md in Path("docs").glob("*.md"):
        assert f"docs/{md.name}" in rel_paths

    assert is_doc_older_than_app("0.1.0", "0.2.0") is True
    assert is_doc_older_than_app("0.2.0", "0.2.0") is False
    assert is_doc_older_than_app(None, "0.2.0") is True
    about = get_about_metadata()
    assert len(about["documents"]) == len(docs_map)


def test_write_views_include_safeguards() -> None:
    """All write-capable views enforce acting person, confirmation, and writable DB checks."""
    write_views = [
        "backtesting_view.py",
        "claims_view.py",
        "consistency_view.py",
        "dashboard.py",
        "elicitation_view.py",
        "evolution_view.py",
        "experiment_view.py",
        "governance_view.py",
        "hypotheses_view.py",
        "indicators_view.py",
        "knowledge_graph_view.py",
        "multi_asi_view.py",
        "signal_view.py",
        "signposts_view.py",
        "simulation_view.py",
        "trends_view.py",
        "triggers_view.py",
        "wildcards_view.py",
        "workbench_view.py",
    ]
    for fname in write_views:
        txt = (Path("interface") / fname).read_text(encoding="utf-8")
        assert "assert_writable_db" in txt, f"{fname} missing assert_writable_db"
        assert "require_acting_person" in txt, f"{fname} missing require_acting_person"
        assert "require_confirmation" in txt, f"{fname} missing require_confirmation"


def test_next_actions_rule_based(tmp_path: Path) -> None:
    """Next actions panel produces deterministic rule-based actions on fixture DB."""
    db_copy = tmp_path / "fixture.db"
    shutil.copy2("data/fixture_oasios.db", db_copy)
    ctx = open_services(db_path=str(db_copy), with_ollama=False)
    try:
        actions = evaluate_report_findings(ctx, reviewed_only=True).get("next_actions")
        assert isinstance(actions, list)
        assert len(actions) >= 1
    finally:
        ctx.close()
