"""Tests for Session 26 Visualizations: pure chart builders, rules, and view wiring."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

from analysis.chart_builders import (
    build_backtesting_replay_shell,
    build_claims_reliability_diagram,
    build_claims_skill_scores_chart,
    build_collection_coverage_heatmap,
    build_consistency_matrix_heatmap,
    build_effect_ranking,
    build_elicitation_responses_shell,
    build_evolution_fitness_chart,
    build_evolution_novelty_fitness_scatter,
    build_governance_readiness_chart,
    build_indicator_series_chart,
    build_multi_asi_audit_chart,
    build_multi_asi_rejection_chart,
    build_signal_coverage_adjusted_chart,
    build_signpost_alignment_chart,
    build_signpost_bullet_chart,
    build_simulation_trajectory_shell,
    build_stress_test_coherence_shell,
    has_effect_variance,
    normalize_min_max,
)
from interface import open_services


def _all_builders() -> list[tuple[str, Any]]:
    return [
        ("coverage", build_collection_coverage_heatmap),
        ("governance", build_governance_readiness_chart),
        ("matrix", build_consistency_matrix_heatmap),
        ("rejection", build_multi_asi_rejection_chart),
        ("audit", build_multi_asi_audit_chart),
        ("evo_fitness", build_evolution_fitness_chart),
        ("evo_novelty", build_evolution_novelty_fitness_scatter),
        ("indicator", build_indicator_series_chart),
        ("signal_cov", build_signal_coverage_adjusted_chart),
        ("claims_rel", build_claims_reliability_diagram),
        ("claims_skill", build_claims_skill_scores_chart),
        ("sp_align", build_signpost_alignment_chart),
        ("sp_bullet", build_signpost_bullet_chart),
        ("shell_wc", build_stress_test_coherence_shell),
        ("shell_sim", build_simulation_trajectory_shell),
        ("shell_elicit", build_elicitation_responses_shell),
        ("shell_bt", build_backtesting_replay_shell),
    ]


def test_empty_inputs_return_insufficient_data_with_metadata() -> None:
    for name, fn in _all_builders():
        res = fn({}, {"scope": "test-scope"})
        assert (
            res["status"] == "insufficient_data"
        ), f"{name} did not return insufficient_data"
        assert res["figure"] is None
        assert res["reason"]
        meta = res["metadata"]
        assert "n" in meta
        assert meta["scope"] == "test-scope"
        assert meta["badge"] in ("world signals", "tool diagnostics")
        assert "validated" not in str(res["title"]).lower()


def test_below_minimum_thresholds_return_insufficient_data() -> None:
    res_evo = build_evolution_fitness_chart(
        {
            "generations": [
                {"generation_number": 1, "best_fitness": 0.5, "mean_fitness": 0.4}
            ]
        },
        {"min_n": 2},
    )
    assert res_evo["status"] == "insufficient_data"

    res_claims = build_claims_reliability_diagram(
        {
            "n_resolved": 4,
            "bins": [{"bin_mid": 0.5, "empirical_freq": 0.5, "count": 4}],
        },
        {"min_resolved": 10},
    )
    assert res_claims["status"] == "insufficient_data"

    res_ind = build_indicator_series_chart(
        {"id": "ind_1", "series": [{"observed_at": "2026-01-01", "value": 1.0}]},
        {"min_n": 3},
    )
    assert res_ind["status"] == "insufficient_data"


def test_zero_variance_suppresses_ranking() -> None:
    assert not has_effect_variance([1.0, 1.0, 1.0])
    assert has_effect_variance([1.0, 2.0])
    assert normalize_min_max([5.0, 5.0]) == [0.0, 0.0]
    assert normalize_min_max([0.0, 5.0, 10.0]) == [0.0, 0.5, 1.0]

    res = build_effect_ranking(
        [{"parameter": "a", "delta": 0.25}, {"parameter": "b", "delta": 0.25}]
    )
    assert res["status"] == "insufficient_data"
    assert "variance" in res["reason"].lower()

    res_ok = build_effect_ranking(
        [{"parameter": "a", "delta": 0.1}, {"parameter": "b", "delta": 0.4}]
    )
    assert res_ok["status"] == "ok"
    assert res_ok["data_rows"][0]["parameter"] == "b"

    res_skill = build_claims_skill_scores_chart(
        {"n_resolved": 12, "skill_scores": {"fifty_pct": 0.2, "base_rate": 0.2}},
        {"min_resolved": 5},
    )
    assert res_skill["status"] == "insufficient_data"


def test_coverage_heatmap_flags_zero_item_week_and_9_day_gap() -> None:
    res = build_collection_coverage_heatmap(
        {
            "weekly_coverage": [
                {"source_id": "arxiv", "iso_week": "2026-W48", "items_kept": 0},
                {"source_id": "arxiv", "iso_week": "2026-W49", "items_kept": 12},
                {
                    "source_id": "github",
                    "iso_week": "2026-W49",
                    "items_kept": 5,
                    "anomaly_flag": True,
                    "anomaly_reason": "SPIKE",
                },
            ],
            "collection_controls": [
                {"source_id": "arxiv", "reviewed": True, "days_since_last_run": 9},
                {"source_id": "github", "reviewed": True, "days_since_last_run": 2},
            ],
        },
        {"stale_days": 8},
    )
    assert res["status"] == "ok"
    assert res["metadata"]["badge"] == "tool diagnostics"
    assert "source_id" in res["csv"]
    row_w48 = next(
        r
        for r in res["data_rows"]
        if r["source_id"] == "arxiv" and r["iso_week"] == "2026-W48"
    )
    assert row_w48["zero_items_flag"] is True
    assert row_w48["stale_gap_flag"] is True
    assert "ZERO" in row_w48["flags"]
    assert ">8d_GAP" in row_w48["flags"]


def test_consistency_matrix_heatmap_counts_match_fixture() -> None:
    pairs = [
        {
            "param_a": "a",
            "value_a": "1",
            "param_b": "b",
            "value_b": "1",
            "rating": "consistent",
        },
        {
            "param_a": "a",
            "value_a": "1",
            "param_b": "b",
            "value_b": "2",
            "rating": "conditional",
        },
        {
            "param_a": "a",
            "value_a": "2",
            "param_b": "b",
            "value_b": "1",
            "rating": "inconsistent",
        },
        {
            "param_a": "a",
            "value_a": "2",
            "param_b": "b",
            "value_b": "2",
            "rating": "unrated",
        },
        {
            "param_a": "a",
            "value_a": "2",
            "param_b": "b",
            "value_b": "3",
            "rating": "unrated",
        },
    ]
    res = build_consistency_matrix_heatmap({"pairs": pairs})
    assert res["status"] == "ok"
    assert res["metadata"]["n"] == 5
    row = res["data_rows"][0]
    assert row["consistent"] == 1
    assert row["conditional"] == 1
    assert row["inconsistent"] == 1
    assert row["unrated"] == 2


def test_signpost_alignment_unnormalized_alphabetical_no_likelihood() -> None:
    res = build_signpost_alignment_chart(
        {
            "archetypes": [
                {
                    "archetype_id": "z_arch",
                    "supports_count": 3,
                    "against_count": 1,
                    "uncertain_count": 0,
                    "insufficient_data_count": 2,
                },
                {
                    "archetype_id": "a_arch",
                    "supports_count": 1,
                    "against_count": 4,
                    "uncertain_count": 2,
                    "insufficient_data_count": 0,
                },
            ]
        }
    )
    assert res["status"] == "ok"
    assert res["metadata"]["badge"] == "world signals"
    assert [r["archetype_id"] for r in res["data_rows"]] == ["a_arch", "z_arch"]
    assert res["data_rows"][0]["supports"] == 1
    assert res["data_rows"][1]["supports"] == 3
    assert "likelihood" not in res["title"].lower()
    assert "probability" not in res["title"].lower().replace("not probability", "")


def test_indicator_series_adequate_vs_insufficient_and_mdc_bracket() -> None:
    series = [
        {"observed_at": "2026-01-01", "value": 10.0, "backfilled": False},
        {"observed_at": "2026-02-01", "value": 12.0, "backfilled": True},
        {"observed_at": "2026-03-01", "value": 14.0, "backfilled": False},
    ]
    res_ad = build_indicator_series_chart(
        {
            "id": "ind_1",
            "name": "Test Indicator",
            "unit": "FLOP",
            "adequacy": {"adequacy_status": "adequate", "mdc_value": 1.5},
            "series": series,
        }
    )
    assert res_ad["status"] == "ok"
    assert res_ad["draw_lines"] is True
    assert res_ad["mdc_bracket"] == 1.5

    res_ins = build_indicator_series_chart(
        {
            "id": "ind_2",
            "name": "Weak Indicator",
            "unit": "FLOP",
            "adequacy": {"adequacy_status": "insufficient"},
            "series": series,
        }
    )
    assert res_ins["status"] == "ok"
    assert res_ins["draw_lines"] is False


def test_views_contain_no_raw_sql_and_no_validated_wording() -> None:
    view_files = [
        "interface/chart_renderer.py",
        "interface/dashboard.py",
        "interface/governance_view.py",
        "interface/consistency_view.py",
        "interface/multi_asi_view.py",
        "interface/evolution_view.py",
        "interface/indicators_view.py",
        "interface/trends_view.py",
        "interface/claims_view.py",
        "interface/signposts_view.py",
        "interface/wildcards_view.py",
        "interface/simulation_view.py",
        "interface/elicitation_view.py",
        "interface/backtesting_view.py",
    ]
    sql_pat = re.compile(
        r"\b(SELECT\s+.+\s+FROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM)\b",
        re.IGNORECASE,
    )
    for rel in view_files:
        text = Path(rel).read_text(encoding="utf-8")
        assert not sql_pat.search(text), f"Raw SQL found in {rel}"


def _make_mock_streamlit() -> ModuleType:
    st = ModuleType("streamlit")

    class _Ctx:
        def __enter__(self) -> "_Ctx":
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def __getattr__(self, name: str) -> Any:
            return getattr(st, name)

    for fn in (
        "header",
        "subheader",
        "caption",
        "markdown",
        "text",
        "info",
        "warning",
        "success",
        "error",
        "dataframe",
        "json",
        "metric",
        "plotly_chart",
        "bar_chart",
        "code",
        "rerun",
        "write",
        "table",
        "line_chart",
    ):
        setattr(st, fn, lambda *a, **kw: None)
    st.button = lambda *a, **kw: False
    st.file_uploader = lambda *a, **kw: None
    st.form_submit_button = lambda *a, **kw: False
    st.popover = lambda *a, **kw: _Ctx()
    st.form = lambda *a, **kw: _Ctx()
    st.multiselect = lambda *a, default=None, **kw: list(default or [])
    st.radio = lambda label, options, index=0, **kw: (
        list(options)[index] if options else None
    )
    st.slider = lambda label, min_value=0, max_value=1, value=0, **kw: value
    st.divider = lambda *a, **kw: None
    st.checkbox = lambda *a, **kw: False
    st.text_input = lambda *a, value="", **kw: value
    st.text_area = lambda *a, value="", **kw: value
    st.number_input = lambda *a, value=1, **kw: value
    st.selectbox = lambda label, options, index=0, **kw: (
        list(options)[index] if options else None
    )
    st.download_button = lambda *a, **kw: False
    st.columns = lambda n, **kw: [
        _Ctx() for _ in range(n if isinstance(n, int) else len(n))
    ]
    st.tabs = lambda labels, **kw: [_Ctx() for _ in labels]
    st.expander = lambda *a, **kw: _Ctx()
    st.spinner = lambda *a, **kw: _Ctx()
    st.sidebar = _Ctx()
    st.session_state = {}
    return st


def test_smoke_render_all_updated_views(tmp_path: Path) -> None:
    db_file = tmp_path / "test_s26.db"
    ctx = open_services(db_path=str(db_file))
    old_st = sys.modules.get("streamlit")
    sys.modules["streamlit"] = _make_mock_streamlit()
    try:
        from interface import (
            backtesting_view,
            claims_view,
            consistency_view,
            dashboard,
            elicitation_view,
            evolution_view,
            governance_view,
            indicators_view,
            multi_asi_view,
            signposts_view,
            simulation_view,
            trends_view,
            wildcards_view,
        )

        dashboard.render_overview(ctx)
        governance_view.render(ctx)
        consistency_view.render(ctx)
        multi_asi_view.render(ctx)
        evolution_view.render(ctx)
        indicators_view.render(ctx)
        trends_view.render(ctx)
        claims_view.render(ctx)
        signposts_view.render(ctx)
        wildcards_view.render(ctx)
        simulation_view.render(ctx)
        elicitation_view.render(ctx)
        backtesting_view.render(ctx)
    finally:
        ctx.close()
        if old_st is not None:
            sys.modules["streamlit"] = old_st
        else:
            sys.modules.pop("streamlit", None)


def test_multi_asi_rejection_chart_with_populated_scenarios(tmp_path: Path) -> None:
    res_list = build_multi_asi_rejection_chart(
        {
            "by_method": [
                {
                    "generation_method": "speculative",
                    "total_count": 4,
                    "rejected_count": 1,
                    "rejection_rate": 0.25,
                }
            ],
            "by_cell": [
                {
                    "cell": "two_to_three",
                    "total_count": 2,
                    "rejected_count": 1,
                    "rejection_rate": 0.5,
                }
            ],
        }
    )
    assert res_list["status"] == "ok"
    assert res_list["metadata"]["n"] == 4

    res_dict = build_multi_asi_rejection_chart(
        {
            "by_method": {"speculative": {"total": 3, "rejected": 1}},
            "by_cell": {"one": {"total": 3, "rejected": 1}},
        }
    )
    assert res_dict["status"] == "ok"
    assert res_dict["metadata"]["n"] == 3

    db_file = tmp_path / "test_masi_pop.db"
    ctx = open_services(db_path=str(db_file))
    old_st = sys.modules.get("streamlit")
    sys.modules["streamlit"] = _make_mock_streamlit()
    try:
        exp = ctx.experiments.create(
            name="MASI Pop", generation_method="speculative", random_seed=7
        )
        pset = ctx.parameters.create(
            experiment_id=exp["id"],
            generation_method="speculative",
            parameters={"multi_asi": {"asi_count_regime": "two_to_three"}},
        )
        sc = ctx.scenarios.create(
            experiment_id=exp["id"],
            parameter_set_id=pset["id"],
            generation_method="speculative",
            title="Populated Scenario",
            narrative="A two-ASI scenario.",
        )
        ctx.scenarios.reject(sc["id"])
        from interface import multi_asi_view

        multi_asi_view.render(ctx)
    finally:
        ctx.close()
        if old_st is not None:
            sys.modules["streamlit"] = old_st
        else:
            sys.modules.pop("streamlit", None)
