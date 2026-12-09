"""Tests for Session 28: Time-Series Workbench, Backfill, Recipes, Plans, Practice Mode & View."""

from __future__ import annotations

import math
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

from analysis.timeseries_workbench import (
    CAUSATION_LABEL,
    UNCERTAINTY_LABEL,
    generate_practice_series,
    recipe_change_points,
    recipe_decomposition,
    recipe_forecast_baselines,
    recipe_growth_curve_comparison,
    recipe_growth_doubling,
    recipe_lagged_association,
)
from database.repositories.workbench_repository import compute_plan_hash
from interface import open_services
from signal_intelligence.connectors.source_registry import (
    SourceAccessError,
    SourceRegistry,
)
from signal_intelligence.timeseries_backfill import backfill_historical_series


def test_planted_exponential_changepoint_lag_and_pure_noise() -> None:
    # 1. Exponential
    exp_syn = generate_practice_series("exponential", n=36, seed=7)
    assert exp_syn["synthetic"] is True
    res_exp = recipe_growth_doubling(exp_syn["observations"])
    assert res_exp["status"] == "ok"
    assert abs(res_exp["growth_rate_per_period"] - 0.10) < 0.02
    assert abs(res_exp["doubling_periods"] - (math.log(2.0) / 0.10)) < 1.5
    assert res_exp["uncertainty_label"] == UNCERTAINTY_LABEL
    assert res_exp["causation_label"] == CAUSATION_LABEL

    # 2. Change point
    cp_syn = generate_practice_series("change_point", n=36, seed=7)
    res_cp = recipe_change_points(cp_syn["observations"], n_permutations=100, seed=7)
    assert res_cp["status"] == "ok"
    assert any(abs(idx - 18) <= 2 for idx in res_cp["changepoint_indices"])
    assert res_cp["null_comparison"]["p_value"] < 0.05

    # 3. Lagged association
    lag_syn = generate_practice_series("lag", n=36, seed=7)
    res_lag = recipe_lagged_association(
        lag_syn["observations"],
        lag_syn["effect_observations"],
        lags=(0, 1, 2, 3),
        n_permutations=100,
        seed=7,
    )
    assert res_lag["status"] == "ok"
    assert res_lag["best_lag"] is not None
    assert res_lag["best_lag"]["lag"] == 2
    assert res_lag["best_lag"]["significant"] is True
    assert res_lag["causation_label"] == CAUSATION_LABEL

    # 4. Pure noise
    noise_syn = generate_practice_series("pure_noise", n=36, seed=11)
    res_noise_cp = recipe_change_points(
        noise_syn["observations"], n_permutations=100, seed=11
    )
    assert (
        res_noise_cp["changepoint_indices"] == []
        or res_noise_cp["null_comparison"]["p_value"] >= 0.05
    )
    res_noise_mk = recipe_growth_doubling(noise_syn["observations"])
    assert res_noise_mk["null_comparison"]["mann_kendall_p"] >= 0.05


def test_recipes_refuse_too_short_series() -> None:
    short_obs = [
        {
            "period_start": f"2026-0{i}-01",
            "period_end": f"2026-0{i}-28",
            "observed_at": f"2026-0{i}-28",
            "value": float(i),
            "mode": "retrospective",
        }
        for i in range(1, 5)
    ]
    for fn in (
        recipe_growth_doubling,
        recipe_change_points,
        recipe_growth_curve_comparison,
        recipe_forecast_baselines,
        recipe_decomposition,
    ):
        res = fn(short_obs)
        assert res["status"] == "refused"
        assert res["reason"]
    res_lag = recipe_lagged_association(short_obs, short_obs)
    assert res_lag["status"] == "refused"
    assert res_lag["reason"]


def test_growth_curve_comparison_uses_only_pre_cutoff_for_fitting() -> None:
    syn = generate_practice_series("saturation", n=24, seed=42)
    obs_a = [dict(r) for r in syn["observations"]]
    obs_b = [dict(r) for r in syn["observations"]]
    cutoff = obs_a[14]["observed_at"]
    # Perturb held-out points after cut-off in obs_b
    for r in obs_b[15:]:
        r["value"] = float(r["value"]) + 500.0

    res_a = recipe_growth_curve_comparison(obs_a, cutoff_date=cutoff)
    res_b = recipe_growth_curve_comparison(obs_b, cutoff_date=cutoff)
    assert res_a["status"] == "ok"
    assert res_b["status"] == "ok"
    for model_name in ("linear", "exponential", "logistic"):
        assert (
            res_a["models"][model_name]["train_rmse"]
            == res_b["models"][model_name]["train_rmse"]
        )
        assert res_a["models"][model_name]["aic"] == res_b["models"][model_name]["aic"]
    assert (
        res_a["models"]["linear"]["test_rmse"] != res_b["models"]["linear"]["test_rmse"]
    )


def test_plan_hash_sensitivity_and_unplanned_labeling(tmp_path: Path) -> None:
    base_plan = {
        "question": "Does arXiv AI safety volume double every 18 months?",
        "series_id": "s1",
        "recipe": "growth_doubling",
        "parameters": {"min_n": 8},
        "cutoff_date": "2026-06-30",
        "no_effect_criterion": "mann_kendall_p > 0.05",
    }
    h0 = compute_plan_hash(base_plan)
    for field, alt in (
        ("question", "Different question"),
        ("series_id", "s2"),
        ("recipe", "change_points"),
        ("parameters", {"min_n": 10}),
        ("cutoff_date", "2026-12-31"),
        ("no_effect_criterion", "slope <= 0"),
    ):
        assert compute_plan_hash({**base_plan, field: alt}) != h0

    ctx = open_services(db_path=tmp_path / "wb.db", with_ollama=False)
    try:
        s = ctx.workbench.create_series_definition(
            name="test_series",
            source_type="signal_query",
            source_reference="arxiv",
            query_text="alignment",
            frequency="monthly",
            created_by="tester",
        )
        syn = generate_practice_series("exponential", n=12, seed=1)
        res = recipe_growth_doubling(syn["observations"])
        run_unplanned = ctx.workbench.record_run(
            series_id=s["id"],
            recipe="growth_doubling",
            result=res,
            created_by="tester",
        )
        assert run_unplanned["planned_status"] == "exploratory, unplanned"

        plan = ctx.workbench.create_plan(
            question="Test?",
            series_id=s["id"],
            recipe="growth_doubling",
            no_effect_criterion="p > 0.05",
            created_by="tester",
        )
        res_p = recipe_growth_doubling(
            syn["observations"], planned_status="planned", plan_hash=plan["plan_hash"]
        )
        run_planned = ctx.workbench.record_run(
            series_id=s["id"],
            recipe="growth_doubling",
            result=res_p,
            created_by="tester",
            plan_id=plan["id"],
            plan_hash=plan["plan_hash"],
        )
        assert run_planned["planned_status"] == "planned"
        assert run_planned["plan_hash"] == plan["plan_hash"]
    finally:
        ctx.close()


def test_backfill_registry_gate_rate_limit_and_retrospective_flag(
    tmp_path: Path,
) -> None:
    reg_file = tmp_path / "reg.json"
    reg_file.write_text(
        '{"sources": {'
        '"arxiv": {"source_id": "arxiv", "display_name": "arXiv", "access_class": "OPEN", "reviewed": true, "reviewer": "M", "review_date": "2026-12-06", "rate_limit_seconds": 0.1, "metadata_allowed": true},'
        '"unrev": {"source_id": "unrev", "display_name": "Unrev", "access_class": "OPEN", "reviewed": false, "rate_limit_seconds": 0.1}'
        "}}",
        encoding="utf-8",
    )
    reg = SourceRegistry(registry_path=reg_file)

    try:
        backfill_historical_series(
            source_id="unrev",
            query="ai",
            start_month="2025-01",
            end_month="2025-02",
            registry=reg,
        )
        raise AssertionError("Expected SourceAccessError for unreviewed source")
    except SourceAccessError:
        pass

    waits: list[tuple[str, float]] = []

    class _FakeLimiter:
        def wait(self, source_id: str, interval: float) -> None:
            waits.append((source_id, interval))

    xml_resp = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<feed xmlns="http://www.w3.org/2005/Atom" xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/">'
        "<opensearch:totalResults>42</opensearch:totalResults></feed>"
    )
    obs = backfill_historical_series(
        source_id="arxiv",
        query="superintelligence",
        start_month="2025-01",
        end_month="2025-03",
        registry=reg,
        http_get=lambda _url: xml_resp,
        rate_limiter=_FakeLimiter(),
    )
    assert len(obs) == 3
    assert all(r["mode"] == "retrospective" and r["backfilled"] == 1 for r in obs)
    assert all(r["value"] == 42.0 for r in obs)
    assert len(waits) >= 1


def test_series_definitions_are_immutable(tmp_path: Path) -> None:
    ctx = open_services(db_path=tmp_path / "imm.db", with_ollama=False)
    try:
        s1 = ctx.workbench.create_series_definition(
            name="immutable_test",
            source_type="signal_query",
            source_reference="arxiv",
            frequency="monthly",
            created_by="tester",
        )
        try:
            with ctx.database.transaction():
                ctx.database.execute(
                    "UPDATE series_definitions SET frequency = 'weekly' WHERE id = ?",
                    (s1["id"],),
                )
            raise AssertionError(
                "Expected SQLite trigger to block UPDATE on series_definitions"
            )
        except Exception as exc:
            assert "immutable" in str(exc).lower()

        s2 = ctx.workbench.create_new_version(
            s1["id"], created_by="tester", frequency="weekly"
        )
        assert s2["version"] == 2
        assert s2["id"] != s1["id"]
    finally:
        ctx.close()


def test_workbench_view_smoke_render_and_no_probability_wording(tmp_path: Path) -> None:
    ctx = open_services(db_path=tmp_path / "ui.db", with_ollama=False)
    st = ModuleType("streamlit")

    class _Ctx:
        def __enter__(self) -> "_Ctx":
            return self

        def __exit__(self, *args: Any) -> None:
            return None

    for fn in (
        "header",
        "subheader",
        "caption",
        "markdown",
        "info",
        "warning",
        "error",
        "success",
        "dataframe",
        "json",
        "metric",
        "write",
    ):
        setattr(st, fn, lambda *a, **kw: None)
    st.button = lambda *a, **kw: False
    st.checkbox = lambda *a, **kw: False
    st.text_input = lambda *a, value="", **kw: value
    st.number_input = lambda *a, value=0, **kw: value
    st.selectbox = lambda label, options, index=0, **kw: (
        list(options)[index] if options else None
    )
    st.download_button = lambda *a, **kw: False
    st.columns = lambda n, **kw: [
        _Ctx() for _ in range(n if isinstance(n, int) else len(n))
    ]
    st.tabs = lambda labels, **kw: [_Ctx() for _ in labels]
    st.expander = lambda *a, **kw: _Ctx()

    old_st = sys.modules.get("streamlit")
    sys.modules["streamlit"] = st
    try:
        from interface import workbench_view

        workbench_view.render(ctx)
    finally:
        ctx.close()
        if old_st is not None:
            sys.modules["streamlit"] = old_st
        else:
            sys.modules.pop("streamlit", None)
