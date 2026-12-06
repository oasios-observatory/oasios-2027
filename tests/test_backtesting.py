"""Tests for Session 14: As-of backtesting, leakage guard, revision isolation, and reproducibility."""

from __future__ import annotations

import re
import uuid
from datetime import date, timedelta
from pathlib import Path

from analysis.backtesting import (
    AsOfIndicatorRepository,
    compute_plan_hash,
    load_backtest_plan,
    run_backtest,
)
from analysis.trend_detection import build_indicator_series
from database.database import Database
from database.repositories.backtest_repository import (
    BacktestLeakageError,
    BacktestRepository,
    assert_no_future_leakage,
)
from database.repositories.indicator_repository import IndicatorRepository


def _setup_indicator(db: Database, indicator_id: str = "ind_bt_1") -> None:
    with db.transaction():
        db.execute(
            """
            INSERT OR IGNORE INTO source_registry (
                source_id, display_name, access_class, reviewed
            ) VALUES ('src_bt', 'Backtest Source', 'OPEN', 1)
            """
        )
        db.execute(
            """
            INSERT INTO indicators (
                id, name, definition, unit, source_id, update_frequency,
                direction_note, licence_note, active, status
            ) VALUES (?, 'Backtest Indicator', 'Test series', 'score', 'src_bt', 'weekly',
                      'Higher is more', 'CC-BY', 1, 'active')
            """,
            (indicator_id,),
        )


def _insert_obs(
    db: Database,
    *,
    indicator_id: str,
    observed_at: str,
    fetched_at: str,
    value: float,
    backfilled: int = 0,
    period_start: str | None = None,
    period_end: str | None = None,
) -> None:
    oid = str(uuid.uuid4())
    ps = period_start or observed_at[:10]
    pe = period_end or observed_at[:10]
    with db.transaction():
        db.execute(
            """
            INSERT INTO indicator_observations (
                id, indicator_id, observed_at, period_start, period_end,
                value, source_url, fetched_at, content_hash, backfilled
            )
            VALUES (?, ?, ?, ?, ?, ?, 'https://example.org/data', ?, ?, ?)
            """,
            (
                oid,
                indicator_id,
                observed_at,
                ps,
                pe,
                float(value),
                fetched_at,
                f"hash_{oid}",
                int(backfilled),
            ),
        )


def test_seeded_future_data_triggers_leakage_guard() -> None:
    # Direct leakage guard check
    try:
        assert_no_future_leakage(
            [
                {
                    "id": "obs-future",
                    "fetched_at": "2026-06-02T00:00:00Z",
                    "observed_at": "2026-05-01",
                    "value": 42.0,
                }
            ],
            "2026-06-01",
        )
        raise AssertionError("Expected BacktestLeakageError")
    except BacktestLeakageError:
        pass

    # Integration check: if a buggy query returns a future row, AsOfIndicatorRepository fails
    db = Database(":memory:")
    db.initialize()
    try:
        _setup_indicator(db)

        class _LeakyBacktestRepo(BacktestRepository):
            def load_as_of_observations(self, indicator_id: str, **kwargs):  # type: ignore[override]
                return {
                    "observations": [
                        {
                            "id": "leaked-1",
                            "indicator_id": indicator_id,
                            "observed_at": "2026-05-01",
                            "fetched_at": "2026-07-01T00:00:00Z",
                            "value": 100.0,
                            "backfilled": 0,
                        }
                    ],
                    "excluded_backfilled": 0,
                }

        adapter = AsOfIndicatorRepository(
            indicator_repo=IndicatorRepository(db),
            backtest_repo=_LeakyBacktestRepo(db),
            as_of_date="2026-06-01",
        )
        try:
            adapter.get_observations("ind_bt_1")
            raise AssertionError("Expected BacktestLeakageError")
        except BacktestLeakageError:
            pass
    finally:
        db.close()


def test_revised_values_appended_later_do_not_appear_in_earlier_as_of_runs() -> None:
    db = Database(":memory:")
    db.initialize()
    try:
        _setup_indicator(db)
        # Original observation fetched 2026-02-01
        _insert_obs(
            db,
            indicator_id="ind_bt_1",
            observed_at="2026-01-31",
            period_start="2026-01-01",
            period_end="2026-01-31",
            fetched_at="2026-02-01T12:00:00Z",
            value=10.0,
        )
        # Revised observation for the same period fetched 2026-04-01
        _insert_obs(
            db,
            indicator_id="ind_bt_1",
            observed_at="2026-01-31",
            period_start="2026-01-01",
            period_end="2026-01-31",
            fetched_at="2026-04-01T12:00:00Z",
            value=99.0,
        )

        bt_repo = BacktestRepository(db)
        ind_repo = IndicatorRepository(db)

        early = AsOfIndicatorRepository(
            indicator_repo=ind_repo,
            backtest_repo=bt_repo,
            as_of_date="2026-03-01",
        )
        s_early = build_indicator_series(early, "ind_bt_1")
        assert list(s_early["values"]) == [10.0]

        late = AsOfIndicatorRepository(
            indicator_repo=ind_repo,
            backtest_repo=bt_repo,
            as_of_date="2026-05-01",
        )
        s_late = build_indicator_series(late, "ind_bt_1")
        assert list(s_late["values"]) == [99.0]
    finally:
        db.close()


def test_backfilled_observations_excluded_and_counted() -> None:
    db = Database(":memory:")
    db.initialize()
    try:
        _setup_indicator(db)
        start = date(2026, 1, 1)
        for i in range(15):
            d = (start + timedelta(days=7 * i)).isoformat()
            _insert_obs(
                db,
                indicator_id="ind_bt_1",
                observed_at=d,
                fetched_at=f"{d}T00:00:00Z",
                value=float(i + 1),
                backfilled=1 if i < 3 else 0,
            )

        plan_excl = {
            "plan_version": "1.0",
            "as_of_dates": ["2026-05-01"],
            "horizon_days": 60,
            "include_backfilled": False,
            "methods": {
                "trend": {"min_length": 10, "alpha": 0.05, "n_null": 50, "seed": 42}
            },
        }
        res_excl = run_backtest(db, plan_override=plan_excl, persist=False)
        assert res_excl["excluded_backfilled_count"] == 3
        assert res_excl["adequacy_by_indicator"][0]["n_observations"] == 12

        plan_incl = {**plan_excl, "include_backfilled": True}
        res_incl = run_backtest(db, plan_override=plan_incl, persist=False)
        assert res_incl["excluded_backfilled_count"] == 0
        assert res_incl["adequacy_by_indicator"][0]["n_observations"] == 15
    finally:
        db.close()


def test_reproducible_results_and_hit_false_alarm_metrics() -> None:
    db = Database(":memory:")
    db.initialize()
    try:
        _setup_indicator(db)
        # 16 weekly upward points before 2026-06-01, and 6 continuing upward points in (2026-06-01, 2026-09-01]
        start = date(2026, 1, 1)
        for i in range(22):
            d = (start + timedelta(days=7 * i)).isoformat()
            _insert_obs(
                db,
                indicator_id="ind_bt_1",
                observed_at=d,
                fetched_at=f"{d}T00:00:00Z",
                value=10.0 + 2.5 * i,
            )

        plan = load_backtest_plan("config/backtest_plan.yaml")
        plan["as_of_dates"] = ["2026-05-15"]
        plan["horizon_days"] = 90
        expected_hash = compute_plan_hash(plan)

        r1 = run_backtest(db, plan_override=plan, persist=True)
        r2 = run_backtest(db, plan_override=plan, persist=True)

        assert r1["plan_hash"] == expected_hash
        assert r2["plan_hash"] == expected_hash
        assert r1["n_evaluated"] == r2["n_evaluated"] == 1
        assert r1["hits"] == r2["hits"]
        assert r1["false_alarms"] == r2["false_alarms"]
        assert r1["hit_rate"] == r2["hit_rate"]
        assert r1["false_alarm_rate"] == r2["false_alarm_rate"]
        assert r1["outcomes"][0]["outcome"] == r2["outcomes"][0]["outcome"]
        assert "conditional on the model structure" in r1["uncertainty_label"]
    finally:
        db.close()


def test_no_banned_terms_in_backtest_modules() -> None:
    banned = re.compile(r"\b(forecast\w*|predict\w*|validated)\b", re.IGNORECASE)
    for cf in (
        "database/migrations/017_backtest_runs.sql",
        "database/repositories/backtest_repository.py",
        "analysis/backtesting.py",
        "config/backtest_plan.yaml",
    ):
        text = Path(cf).read_text(encoding="utf-8")
        assert not banned.search(text), f"Banned term found in {cf}"
