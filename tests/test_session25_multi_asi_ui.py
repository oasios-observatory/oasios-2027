"""Tests for Session 25: Multi-ASI page completion, strata, matrix CSV, quota editor, audit, and Strategic Configuration."""

from __future__ import annotations

import csv
import io
import re
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from analysis.multi_asi_helpers import (
    compute_multi_asi_field_distributions,
    compute_strata_table,
    export_unrated_multi_asi_pairs_csv,
    summarize_matrix_v2,
    update_strata_min_counts,
)
from analysis.narrative_qualitative_audit import (
    audit_narrative_against_parameters,
)
from core.config_manager import ConfigManager
from interface import (
    experiment_view,
    multi_asi_view,
    open_services,
    scenario_view,
)
from parameter_engine.speculative_generator import SpeculativeParameterGenerator

ROOT = Path(__file__).resolve().parents[1]


def test_strata_observed_counts_and_example_exclusion(tmp_path: Path):
    strata_yaml = tmp_path / "strata.yaml"
    strata_yaml.write_text(
        "strata:\n"
        "  - id: ex_stratum\n"
        "    example: true\n"
        "    min_count: 2\n"
        "    values:\n"
        "      number_of_asis: two_to_three\n"
        "      capability_distribution: roughly_equal\n"
        "      inter_asi_alignment: partial\n"
        "      inter_asi_interaction: competitive\n"
        "      control_structure: independent\n"
        "  - id: real_stratum\n"
        "    example: false\n"
        "    min_count: 5\n"
        "    values:\n"
        "      number_of_asis: many\n"
        "      capability_distribution: power_law\n"
        "      inter_asi_alignment: misaligned\n"
        "      inter_asi_interaction: mixed\n"
        "      control_structure: independent\n",
        encoding="utf-8",
    )

    scenarios = [
        {
            "id": "s1",
            "parameter_set_id": "p1",
            "schema_version": "2.0",
            "excluded": False,
        },
        {
            "id": "s2",
            "parameter_set_id": "p2",
            "schema_version": "2.0",
            "excluded": False,
        },
        {
            "id": "s3_excluded",
            "parameter_set_id": "p2",
            "schema_version": "2.0",
            "excluded": True,
        },
        {
            "id": "s4_legacy",
            "parameter_set_id": "p_legacy",
            "schema_version": "1.0",
            "excluded": False,
        },
    ]
    pset_by_id = {
        "p1": {
            "id": "p1",
            "parameters": {
                "multi_asi": {
                    "number_of_asis": "two_to_three",
                    "capability_distribution": "roughly_equal",
                    "inter_asi_alignment": "partial",
                    "inter_asi_interaction": "competitive",
                    "control_structure": "independent",
                }
            },
        },
        "p2": {
            "id": "p2",
            "parameters": {
                "multi_asi": {
                    "number_of_asis": "many",
                    "capability_distribution": "power_law",
                    "inter_asi_alignment": "misaligned",
                    "inter_asi_interaction": "mixed",
                    "control_structure": "independent",
                }
            },
        },
        "p_legacy": {"id": "p_legacy", "parameters": {}},
    }

    res = compute_strata_table(scenarios, pset_by_id, strata_path=strata_yaml)
    assert res["defined_count"] == 1
    assert res["example_count"] == 1
    assert res["total_multi_asi_scenarios"] == 2
    by_id = {r["stratum_id"]: r for r in res["rows"]}
    assert by_id["ex_stratum"]["example"] == "yes"
    assert by_id["ex_stratum"]["observed_count"] == 1
    assert by_id["ex_stratum"]["deficit"] == 1
    assert by_id["real_stratum"]["example"] == "no"
    assert by_id["real_stratum"]["observed_count"] == 1
    assert by_id["real_stratum"]["deficit"] == 4


def test_unrated_pairs_csv_lists_only_unrated_multi_asi_pairs(tmp_path: Path):
    mat_path = tmp_path / "matrix_v2.yaml"
    mat_path.write_text(
        "version: '2.0'\n"
        "rated_by: test\n"
        "rated_at: '2026-12-08'\n"
        "dimensions:\n"
        "  ai_capability_progression.pace:\n"
        "    - gradual\n"
        "    - rapid\n"
        "  multi_asi.number_of_asis:\n"
        "    - one\n"
        "    - many\n"
        "pairs:\n"
        "  - param_a: ai_capability_progression.pace\n"
        "    value_a: gradual\n"
        "    param_b: multi_asi.number_of_asis\n"
        "    value_b: one\n"
        "    rating: consistent\n"
        "    reason: ''\n"
        "  - param_a: ai_capability_progression.pace\n"
        "    value_a: gradual\n"
        "    param_b: multi_asi.number_of_asis\n"
        "    value_b: many\n"
        "    rating: unrated\n"
        "    reason: ''\n"
        "  - param_a: ai_capability_progression.pace\n"
        "    value_a: rapid\n"
        "    param_b: multi_asi.number_of_asis\n"
        "    value_b: one\n"
        "    rating: conditional\n"
        "    reason: 'check'\n"
        "  - param_a: ai_capability_progression.pace\n"
        "    value_a: rapid\n"
        "    param_b: multi_asi.number_of_asis\n"
        "    value_b: many\n"
        "    rating: unrated\n"
        "    reason: ''\n",
        encoding="utf-8",
    )

    summary = summarize_matrix_v2(matrix_path=mat_path)
    assert summary["counts"]["consistent"] == 1
    assert summary["counts"]["unrated"] == 2

    csv_text = export_unrated_multi_asi_pairs_csv(matrix_path=mat_path)
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    assert len(rows) == 2
    for row in rows:
        assert row["rating"] == ""
        assert row["reason"] == ""
        assert row["rated_by"] == ""
        assert row["param_a"].startswith("multi_asi.") or row["param_b"].startswith(
            "multi_asi."
        )


def test_scenarios_without_block_show_not_specified_and_strategic_config(
    tmp_path: Path,
):
    ctx = open_services(db_path=tmp_path / "sc_not_spec.db", with_ollama=False)
    try:
        exp = ctx.experiment_manager.create_experiment(
            name="Legacy vs Multi", generation_method="speculative", random_seed=10
        )
        gen = SpeculativeParameterGenerator(
            config=ConfigManager(load_environment=False)
        )
        p_leg = gen.generate_parameters(random_seed=10)
        p_masi = dict(p_leg)
        p_masi["multi_asi"] = {
            "number_of_asis": "two_to_three",
            "capability_distribution": "one_dominant",
            "inter_asi_alignment": "partial",
            "inter_asi_interaction": "competitive",
            "control_structure": "independent",
        }
        ps_leg = ctx.parameters.create(
            experiment_id=exp["id"],
            generation_method="speculative",
            parameters=p_leg,
            random_seed=10,
        )
        ps_masi = ctx.parameters.create(
            experiment_id=exp["id"],
            generation_method="speculative",
            parameters=p_masi,
            random_seed=11,
        )
        sc_leg = ctx.scenarios.create(
            experiment_id=exp["id"],
            parameter_set_id=ps_leg["id"],
            generation_method="speculative",
            title="Legacy Scenario",
            summary="Legacy summary",
            narrative="A single system emerges.",
            assembled_data={"scenario": {"title": "Legacy Scenario"}},
            random_seed=10,
        )
        sc_masi = ctx.scenarios.create(
            experiment_id=exp["id"],
            parameter_set_id=ps_masi["id"],
            generation_method="speculative",
            title="Two-ASI Scenario",
            summary="Two ASIs 'Nexus' and 'Veritas' compete.",
            narrative="Both 'Nexus' and 'Veritas' emerge independently.",
            assembled_data={"scenario": {"title": "Two-ASI Scenario"}},
            schema_version="2.0",
            random_seed=11,
        )

        rows = scenario_view.load_scenarios_list(ctx)
        by_id = {r["id"]: r for r in rows}
        leg_row = by_id[str(sc_leg["id"])]
        assert leg_row["is_multi_asi"] is False
        assert leg_row["number_of_asis"] == "not specified"
        assert leg_row["capability_distribution"] == "not specified"
        assert leg_row["control_structure"] == "not specified"

        # Distributions exclude legacy scenarios (not counted as single-system 'one')
        dists = compute_multi_asi_field_distributions(
            ctx.scenarios.get_all(),
            {str(p["id"]): p for p in ctx.parameters.get_all()},
        )
        assert dists["n"] == 1
        assert dists["fields"]["number_of_asis"] == [
            {"value": "two_to_three", "count": 1}
        ]

        # Strategic Configuration inspector
        det_m = scenario_view.load_scenario_detail(ctx, str(sc_masi["id"]))
        assert det_m is not None
        strat = det_m["strategic_configuration"]
        assert strat["number_of_asis"] == "two_to_three"
        assert "Nexus" in strat["system_names_in_narrative"]
        assert "Veritas" in strat["system_names_in_narrative"]
        assert strat["entity_count_validator"]["expected_label"] == "multiple"

        # Experiment table shows run_id + run_label
        exp_rows = experiment_view.load_experiments_overview(ctx)
        assert exp_rows[0]["run_id"] == str(exp["id"])[:8]
        assert "Legacy vs Multi" in exp_rows[0]["run_label"]
    finally:
        ctx.close()


def test_quota_editor_requires_name_confirmation_and_warns_below_30(tmp_path: Path):
    strata_yaml = tmp_path / "strata.yaml"
    strata_yaml.write_text(
        "strata:\n"
        "  - id: single_system_baseline\n"
        "    example: false\n"
        "    min_count: 1\n"
        "    values:\n"
        "      number_of_asis: one\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="name"):
        update_strata_min_counts(
            {"single_system_baseline": 30},
            editor_name="",
            confirmed=True,
            strata_path=strata_yaml,
        )

    with pytest.raises(ValueError, match="Confirmation"):
        update_strata_min_counts(
            {"single_system_baseline": 30},
            editor_name="Alice",
            confirmed=False,
            strata_path=strata_yaml,
        )

    res_low = update_strata_min_counts(
        {"single_system_baseline": 10},
        editor_name="Alice",
        confirmed=True,
        strata_path=strata_yaml,
    )
    assert any("not enough for a comparison" in w for w in res_low["warnings"])
    assert "Alice" in strata_yaml.read_text(encoding="utf-8")

    res_ok = update_strata_min_counts(
        {"single_system_baseline": 30},
        editor_name="Alice",
        confirmed=True,
        strata_path=strata_yaml,
    )
    assert res_ok["warnings"] == []


def test_qualitative_narrative_audit_flags_mismatch_and_skips_consistent():
    scenarios = [
        {
            "id": "sc-bad",
            "title": "Contradictory Enforcement",
            "parameter_set_id": "p-bad",
            "narrative": "Despite treaties, fragmented enforcement renders rules ineffective.",
            "excluded": False,
        },
        {
            "id": "sc-good",
            "title": "Consistent Enforcement",
            "parameter_set_id": "p-good",
            "narrative": "Global treaties maintain strong, coordinated oversight.",
            "excluded": False,
        },
    ]
    pset_by_id = {
        "p-bad": {
            "id": "p-bad",
            "parameters": {"governance_regime": {"enforcement_capacity": 0.92}},
        },
        "p-good": {
            "id": "p-good",
            "parameters": {"governance_regime": {"enforcement_capacity": 0.92}},
        },
    }

    report = audit_narrative_against_parameters(scenarios, pset_by_id)
    assert report["total_scenarios_checked"] == 2
    assert report["flagged_scenario_count"] == 1
    assert report["consistent_scenario_count"] == 1
    assert report["findings"][0]["title"] == "Contradictory Enforcement"
    assert report["findings"][0]["matched_word"].lower() in {
        "fragmented",
        "ineffective",
    }


def test_ui_strings_no_validated_and_no_configuration_probability(
    tmp_path: Path, monkeypatch
):
    ui_call_re = re.compile(
        r"""st\.(?:header|subheader|caption|markdown|metric|success|info|warning|error)\(([^)]+)\)"""
    )
    for fname in ("multi_asi_view.py", "scenario_view.py", "experiment_view.py"):
        text = (ROOT / "interface" / fname).read_text(encoding="utf-8")
        for m in ui_call_re.finditer(text):
            arg = m.group(1).replace("outcome['validated']", "")
            assert (
                "validated" not in arg.lower()
            ), f"{fname} UI string has 'validated': {arg}"
            if "configuration" in arg.lower():
                assert (
                    "probability" not in arg.lower() and "likelihood" not in arg.lower()
                )

    # Smoke render updated multi_asi_view and scenario_view
    ctx = open_services(db_path=tmp_path / "s25_smoke.db", with_ollama=False)
    try:
        fake_st = MagicMock()
        fake_st.columns.side_effect = lambda n: [MagicMock() for _ in range(n)]
        fake_st.tabs.side_effect = lambda labels: [MagicMock() for _ in labels]
        fake_st.selectbox.side_effect = lambda label, options, **kw: (
            options[0] if options else None
        )
        fake_st.text_input.return_value = ""
        fake_st.number_input.return_value = 4
        fake_st.checkbox.return_value = False
        fake_st.button.return_value = False
        monkeypatch.setitem(sys.modules, "streamlit", fake_st)
        multi_asi_view.render(ctx)
        scenario_view.render(ctx)
        assert fake_st.header.call_count >= 2
    finally:
        ctx.close()


def test_all_seven_narrative_audit_detectors_and_clean_narrative():
    clean_sc = {
        "id": "sc-clean",
        "title": "Clean Future",
        "generation_method": "speculative",
        "parameter_set_id": "p-clean",
        "narrative": "Over two decades, coordinated institutions guide steady technological progress.",
        "excluded": False,
    }
    clean_pset = {
        "id": "p-clean",
        "parameters": {
            "governance_regime": {"enforcement_capacity": 0.9},
            "alignment_and_control": {
                "alignment_maturity": 0.85,
                "deception_risk": 0.1,
            },
            "multi_asi": {"number_of_asis": "one"},
        },
    }
    clean_res = audit_narrative_against_parameters([clean_sc], {"p-clean": clean_pset})
    assert clean_res["findings_count"] == 0
    assert clean_res["reused_system_names"] == []

    planted = [
        {
            "id": "sc-1",
            "title": "Planted One",
            "generation_method": "speculative",
            "parameter_set_id": "p-1",
            "narrative": (
                "A post_scarcity_commons emerges at a level of 0.817, exceeding 0.383 annually. "
                "This paragraph lists productivity multiplier, automation displacement, "
                "enforcement capacity, and alignment maturity together. "
                "High deception risk persists while OpenAI and China negotiate. "
                "Two competing ASI systems, 'Nexus' and 'Veritas', race ahead."
            ),
            "excluded": False,
        },
        {
            "id": "sc-2",
            "title": "Planted Two",
            "generation_method": "evidence_based",
            "parameter_set_id": "p-2",
            "narrative": "Later, 'Nexus' emerges again as a single system.",
            "excluded": False,
        },
    ]
    psets = {
        "p-1": {
            "id": "p-1",
            "parameters": {
                "governance_regime": {"enforcement_capacity": 0.92},
                "alignment_and_control": {"deception_risk": 0.57},
                "multi_asi": {"number_of_asis": "one"},
            },
        },
        "p-2": {
            "id": "p-2",
            "parameters": {"multi_asi": {"number_of_asis": "one"}},
        },
    }

    res = audit_narrative_against_parameters(planted, psets)
    det = res["counts_by_detector"]
    assert det.get("snake_case_identifiers", 0) >= 1
    assert det.get("raw_parameter_numbers", 0) >= 1
    assert det.get("parameter_checklist_paragraph", 0) >= 1
    assert det.get("numeric_vs_qualitative", 0) >= 1
    assert det.get("ungrounded_real_entity", 0) >= 1
    assert det.get("entity_count_mismatch", 0) >= 1
    assert any(
        r["system_name"] == "Nexus" and r["count"] == 2
        for r in res["reused_system_names"]
    )
    assert "speculative" in res["counts_by_method"]
    assert "one" in res["counts_by_cell"]
    assert res["examples_by_detector"]


def test_fixture_scenarios_echoing_ascent_and_algorithmic_concord():
    """
    Fixture cases from Session 24/25:
    1. 'The Echoing Ascent: A Scenario of Two-ASI Dominance':
       - Expected: raw_parameter_numbers (2.95, 0.705, 0.254, 0.924, 58.5%, 80.8%)
       - Expected: numeric_vs_qualitative ('fragmented' with enforcement_capacity=0.924)
       - Expected: checklist paragraph (if >3 parameter field terms in one paragraph)
    2. 'The Algorithmic Concord: A Gradual ASI Ascent':
       - Expected: clean on numeric_vs_qualitative and snake_case, with system 'Prometheus' extracted.
    """
    echoing_narrative = (
        "The Echoing Ascent: A Scenario of Two-ASI Dominance. "
        "Within 30 years, two emergent Artificial Superintelligences, designated 'Nexus' and 'Veritas', "
        "compete. The productivity multiplier of 2.95 and automation displacement rate of 80.8% "
        "reshape society. Nexus reveals alignment maturity (0.705) and deception risk (0.254). "
        "The compute-cap regime, coupled with the fragmented enforcement capacity (0.924), "
        "leaves societal trust hovering around 58.5%."
    )
    concord_narrative = (
        "The Algorithmic Concord: A Gradual ASI Ascent. "
        "The initial activation of 'Prometheus,' a globally distributed, hybrid collective ASI, "
        "triggers recursive self-improvement over twenty-eight years."
    )
    scenarios = [
        {
            "id": "fix-echo",
            "title": "The Echoing Ascent: A Scenario of Two-ASI Dominance",
            "generation_method": "speculative",
            "parameter_set_id": "p-echo",
            "narrative": echoing_narrative,
            "excluded": False,
        },
        {
            "id": "fix-concord",
            "title": "The Algorithmic Concord: A Gradual ASI Ascent",
            "generation_method": "speculative",
            "parameter_set_id": "p-concord",
            "narrative": concord_narrative,
            "excluded": False,
        },
    ]
    psets = {
        "p-echo": {
            "id": "p-echo",
            "parameters": {
                "governance_regime": {"enforcement_capacity": 0.924},
                "alignment_and_control": {
                    "alignment_maturity": 0.705,
                    "deception_risk": 0.254,
                },
                "multi_asi": {"number_of_asis": "two_to_three"},
            },
        },
        "p-concord": {
            "id": "p-concord",
            "parameters": {
                "governance_regime": {"enforcement_capacity": 0.7},
                "alignment_and_control": {"alignment_maturity": 0.25},
                "multi_asi": {"number_of_asis": "one"},
            },
        },
    }
    res = audit_narrative_against_parameters(scenarios, psets)
    echo_findings = [
        f for f in res["findings"] if f["title"].startswith("The Echoing Ascent")
    ]
    assert any(
        f["detector"] == "numeric_vs_qualitative"
        and f["matched_word"].lower() == "fragmented"
        for f in echo_findings
    )
    assert any(f["detector"] == "raw_parameter_numbers" for f in echo_findings)
    concord_findings = [
        f for f in res["findings"] if f["title"].startswith("The Algorithmic Concord")
    ]
    assert concord_findings == []


def test_rejected_scenarios_filter_validator_breakdown_and_exclusion_from_well_formed(
    tmp_path: Path,
):
    ctx = open_services(db_path=tmp_path / "rej_test.db", with_ollama=False)
    try:
        exp = ctx.experiment_manager.create_experiment(
            name="Rej Exp", generation_method="speculative", random_seed=1
        )
        gen = SpeculativeParameterGenerator(
            config=ConfigManager(load_environment=False)
        )
        p_ok = dict(gen.generate_parameters(random_seed=1))
        p_ok["multi_asi"] = {"number_of_asis": "two_to_three"}
        ps1 = ctx.parameters.create(
            experiment_id=exp["id"],
            generation_method="speculative",
            parameters=p_ok,
            random_seed=1,
        )
        ps2 = ctx.parameters.create(
            experiment_id=exp["id"],
            generation_method="speculative",
            parameters=p_ok,
            random_seed=2,
        )
        ps3 = ctx.parameters.create(
            experiment_id=exp["id"],
            generation_method="speculative",
            parameters=p_ok,
            random_seed=3,
        )

        sc_ok = ctx.scenarios.create(
            experiment_id=exp["id"],
            parameter_set_id=ps1["id"],
            generation_method="speculative",
            title="OK Scenario",
            summary="S",
            narrative="N",
            assembled_data={
                "scenario": {"title": "OK Scenario", "target_horizon_years": 12}
            },
            schema_version="2.0",
            random_seed=1,
        )
        ctx.scenarios.update_status(sc_ok["id"], "validated")
        sc_rej = ctx.scenarios.create(
            experiment_id=exp["id"],
            parameter_set_id=ps2["id"],
            generation_method="speculative",
            title="Rejected Scenario",
            summary="S",
            narrative="N",
            assembled_data={
                "scenario": {"title": "Rejected Scenario", "target_horizon_years": 14}
            },
            schema_version="2.0",
            random_seed=2,
        )
        ctx.scenarios.update_status(sc_rej["id"], "rejected")
        ctx.scenarios.create(
            experiment_id=exp["id"],
            parameter_set_id=ps3["id"],
            generation_method="speculative",
            title="Pending Scenario",
            summary="S",
            narrative="N",
            assembled_data={"scenario": {"title": "Pending Scenario"}},
            schema_version="2.0",
            random_seed=3,
        )
        ctx.scenarios.add_validation_result(
            scenario_id=sc_rej["id"],
            validator_name="ConsistencyValidator",
            validation_stage="consistency",
            passed=False,
            errors=["MULTI_ASI_CARDINALITY_MISMATCH: expected multiple"],
            warnings=[],
            execution_metadata={"iteration": 2},
        )

        # Filters work
        assert [
            r["title"]
            for r in scenario_view.load_scenarios_list(ctx, status_filter="rejected")
        ] == ["Rejected Scenario"]
        assert [
            r["title"]
            for r in scenario_view.load_scenarios_list(ctx, status_filter="pending")
        ] == ["Pending Scenario"]

        all_rows = scenario_view.load_scenarios_list(ctx)
        viz = scenario_view.build_scenario_visualizations(all_rows)
        # Rejected scenarios are excluded from well-formed counts and horizon chart
        assert all(item["status"] != "rejected" for item in viz["status_by_method"])
        titles_in_viz = [h["title"] for h in viz["horizon_distribution"]]
        assert "OK Scenario" in titles_in_viz
        assert "Rejected Scenario" not in titles_in_viz

        rej_sum = scenario_view.build_rejected_summary(ctx, all_rows)
        assert rej_sum["total_rejected"] == 1
        assert rej_sum["by_method"][0]["rejection_rate"] == round(1 / 3, 4)
        assert rej_sum["by_cell"][0]["cell"] == "two_to_three"
        assert rej_sum["grouped_reasons"][0]["validator_name"] == "ConsistencyValidator"
        assert (
            "MULTI_ASI_CARDINALITY_MISMATCH" in rej_sum["grouped_reasons"][0]["message"]
        )

        det = scenario_view.load_scenario_detail(ctx, str(sc_rej["id"]))
        assert det is not None
        vb = det["validator_breakdown"]
        assert len(vb) == 1
        assert vb[0]["validator_name"] == "ConsistencyValidator"
        assert vb[0]["stage"] == "consistency"
        assert vb[0]["iteration"] == 2
        assert "MULTI_ASI_CARDINALITY_MISMATCH" in vb[0]["message"]
    finally:
        ctx.close()
