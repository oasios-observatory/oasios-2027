"""Tests for Session 8: trend detection, adequacy/MDC gating, BH correction, and coverage-adjusted series."""

from __future__ import annotations

import json
import shutil
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from analysis.trend_detection import (
    apply_multiple_comparison_safeguards,
    build_coverage_adjusted_signal_series,
    detect_bursts,
    detect_changepoints_binseg,
    evaluate_series_trend,
    null_permutation_fpr,
    run_trend_detection,
)
from database.database import Database
from database.repositories.collection_repository import CollectionRepository
from database.repositories.indicator_repository import IndicatorRepository
from database.repositories.signal_repository import SignalRepository
from database.repositories.trend_repository import (
    TrendImmutabilityError,
    TrendRepository,
)
from interface import open_services
from interface.trends_view import load_trends_overview
from main import main as cli_main
from signal_intelligence.connectors.source_registry import SourceRegistry


def _make_temp_db(tmp_path: Path) -> Database:
    tmp_path.mkdir(parents=True, exist_ok=True)
    db = Database(tmp_path / "trends_test.db")
    db.migrate()
    SourceRegistry().sync_to_database(db)
    return db


def test_planted_linear_trend_and_level_shift_detected() -> None:
    rng = np.random.default_rng(11)
    t_years = np.arange(25, dtype=float) / 12.0
    linear_y = 10.0 + 6.0 * t_years + rng.normal(0.0, 0.2, size=25)

    raw = evaluate_series_trend(
        run_id="r1",
        scope="world_indicator",
        series_id="lin_series",
        t_years=t_years,
        values=linear_y,
        adequacy_status="adequate",
        mdc_value=1.0,
    )
    fin = apply_multiple_comparison_safeguards([raw])[0]
    assert fin["status_label"] == "trend_detected"
    assert fin["survives_correction"] is True
    assert fin["interval_label"] == "conditional on the model structure"

    shift_y = np.concatenate(
        [
            10.0 + rng.normal(0.0, 0.2, size=12),
            25.0 + rng.normal(0.0, 0.2, size=12),
        ]
    )
    cps = detect_changepoints_binseg(shift_y)
    assert 12 in cps["changepoints"]
    assert cps["max_shift"] >= 10.0

    burst_y = np.concatenate([np.full(14, 5.0), np.full(4, 20.0)])
    bursts = detect_bursts(
        burst_y, baseline_window=12, recent_window=4, z_threshold=2.0
    )
    assert len(bursts["burst_windows"]) >= 1


def test_shuffled_copies_false_positive_rate_controlled() -> None:
    rng = np.random.default_rng(22)
    vals = rng.normal(0.0, 1.0, size=30)
    fpr = null_permutation_fpr(vals, alpha=0.05, n_null=200, seed=42)
    assert fpr <= 0.08


def test_short_series_and_insufficient_indicator_return_insufficient_data() -> None:
    t_short = np.arange(10, dtype=float) / 12.0
    y_short = np.arange(10, dtype=float)
    res_short = evaluate_series_trend(
        run_id="r2",
        scope="world_indicator",
        series_id="short",
        t_years=t_short,
        values=y_short,
        adequacy_status="adequate",
        min_length=20,
    )
    assert res_short["status_label"] == "insufficient_data"
    assert res_short["p_value_raw"] is None

    t_long = np.arange(25, dtype=float) / 12.0
    y_long = np.arange(25, dtype=float)
    res_insuff = evaluate_series_trend(
        run_id="r2",
        scope="world_indicator",
        series_id="insuff_ind",
        t_years=t_long,
        values=y_long,
        adequacy_status="insufficient",
        min_length=20,
    )
    assert res_insuff["status_label"] == "insufficient_data"
    assert res_insuff["p_value_raw"] is None


def test_planted_change_below_vs_above_mdc() -> None:
    t_years = np.arange(24, dtype=float) / 12.0
    y_small = 100.0 + 0.5 * t_years
    r_below = evaluate_series_trend(
        run_id="r3",
        scope="world_indicator",
        series_id="below_mdc_ind",
        t_years=t_years,
        values=y_small,
        adequacy_status="adequate",
        mdc_value=5.0,
    )
    y_large = 100.0 + 4.0 * t_years
    r_above = evaluate_series_trend(
        run_id="r3",
        scope="world_indicator",
        series_id="above_mdc_ind",
        t_years=t_years,
        values=y_large,
        adequacy_status="adequate",
        mdc_value=1.0,
    )
    fin = apply_multiple_comparison_safeguards([r_below, r_above])
    assert fin[0]["below_mdc"] is True
    assert fin[0]["status_label"] == "below_detectable_change"
    assert fin[1]["below_mdc"] is False
    assert fin[1]["status_label"] == "trend_detected"


def test_trend_disappearing_after_bh_correction_marked_not_significant() -> None:
    candidates = [
        {
            "run_id": "r4",
            "scope": "world_indicator",
            "series_id": "borderline",
            "n": 24,
            "method": "theil_sen_mann_kendall",
            "p_value_raw": 0.03,
            "below_mdc": False,
            "status_label": "pending",
        }
    ]
    for k in range(9):
        candidates.append(
            {
                "run_id": "r4",
                "scope": "world_indicator",
                "series_id": f"noise_{k}",
                "n": 24,
                "method": "theil_sen_mann_kendall",
                "p_value_raw": 0.90,
                "below_mdc": False,
                "status_label": "pending",
            }
        )
    fin = apply_multiple_comparison_safeguards(candidates, alpha=0.05)
    assert fin[0]["p_value_adjusted"] > 0.05
    assert fin[0]["survives_correction"] is False
    assert fin[0]["status_label"] == "not_significant"


def test_coverage_adjusted_signal_builder_divides_by_source_week_total(
    tmp_path: Path,
) -> None:
    db = _make_temp_db(tmp_path)
    sig_repo = SignalRepository(db)
    col_repo = CollectionRepository(db)
    trend_repo = TrendRepository(db)

    # Week 1 (2026-11-02): 1 alignment_safety out of 10 total arxiv signals -> share = 0.10
    for i in range(10):
        cls = "alignment_safety" if i == 0 else "compute_hardware"
        sig_repo.create(
            title=f"W1 Signal {i}",
            description="desc",
            source_name="arxiv",
            source_url=f"https://arxiv.org/abs/w1_{i}",
            collection_date="2026-11-02",
            signal_type="research",
            classification=cls,
            relevance_score=0.8,
            review_status_at_collection="reviewed",
        )

    # Week 2 (2026-11-09): 1 alignment_safety out of 2 total arxiv signals -> share = 0.50
    for i in range(2):
        cls = "alignment_safety" if i == 0 else "compute_hardware"
        sig_repo.create(
            title=f"W2 Signal {i}",
            description="desc",
            source_name="arxiv",
            source_url=f"https://arxiv.org/abs/w2_{i}",
            collection_date="2026-11-09",
            signal_type="research",
            classification=cls,
            relevance_score=0.8,
            review_status_at_collection="reviewed",
        )

    col_repo.record_source_event(
        source_id="arxiv",
        event_type="query_change",
        event_date="2026-11-09",
        description="Narrowed query",
    )

    cov_s = build_coverage_adjusted_signal_series(
        trend_repo, col_repo, "alignment_safety"
    )
    assert len(cov_s["values"]) == 2
    assert np.allclose(cov_s["values"], [0.10, 0.50])
    assert len(cov_s["source_events"]) == 1
    db.close()


def test_marginal_indicator_label_migration_012_and_cli_trends(
    tmp_path: Path, capsys
) -> None:
    db = _make_temp_db(tmp_path)
    db_path = tmp_path / "trends_test.db"
    ind_repo = IndicatorRepository(db)
    col_repo = CollectionRepository(db)
    trend_repo = TrendRepository(db)

    ind_repo.register_indicator(
        indicator_id="marginal_ind",
        name="Marginal Indicator",
        definition="Synthetic marginal indicator",
        unit="units",
        source_id="arxiv",
        update_frequency="monthly",
        expected_next_update="2027-01-15",
        direction_note="Higher is larger.",
        licence_note="test",
    )
    start = date(2024, 1, 15)
    for i in range(22):
        dt = start + timedelta(days=i * 30)
        ind_repo.append_observation(
            indicator_id="marginal_ind",
            observed_at=dt.isoformat(),
            period_start=dt.replace(day=1).isoformat(),
            period_end=dt.isoformat(),
            value=10.0 + 2.0 * i,
            source_url="https://arxiv.org/",
        )
    ind_repo.record_adequacy_evaluation(
        {
            "indicator_id": "marginal_ind",
            "n_observations": 22,
            "n_realtime": 22,
            "n_backfilled": 0,
            "history_days": 630,
            "expected_interval_days": 30.4,
            "missing_rate": 0.0,
            "revision_rate": 0.0,
            "noise_level": 0.1,
            "mdc_value": 1.0,
            "mdc_unit": "units",
            "mdc_method": "theil_sen_mann_kendall",
            "mdc_alpha": 0.05,
            "mdc_power": 0.80,
            "mdc_runs": 2000,
            "mdc_seed": 42,
            "adequacy_status": "marginal",
            "reasons": ["observations close to minimum"],
            "thresholds": {},
        }
    )

    out = run_trend_detection(
        indicator_repository=ind_repo,
        collection_repository=col_repo,
        trend_repository=trend_repo,
        n_null=50,
    )
    ind_row = next(r for r in out["results"] if r["series_id"] == "marginal_ind")
    assert ind_row["adequacy_label"] == "marginal data"

    # Append-only enforcement
    upd_blocked = False
    try:
        trend_repo.update_trend_result(ind_row["id"], status_label="not_significant")
    except TrendImmutabilityError:
        upd_blocked = True
    assert upd_blocked

    sql_blocked = False
    try:
        db.execute("DELETE FROM trend_results WHERE id = ?", (ind_row["id"],))
    except Exception as exc:
        if "append-only" in str(exc).lower() or isinstance(exc, sqlite3.DatabaseError):
            sql_blocked = True
    assert sql_blocked
    db.close()

    ctx = open_services(db_path=str(db_path), with_ollama=False)
    try:
        ov = load_trends_overview(ctx)
        assert any(r["adequacy_label"] == "marginal data" for r in ov["world_signals"])
    finally:
        ctx.close()

    real_db = Path("data/oasios.db")
    if real_db.exists():
        copy_db = tmp_path / "oasios_copy_012.db"
        shutil.copy2(real_db, copy_db)
        rc = cli_main(["trends", "run", "--null-runs", "20", "--db-path", str(copy_db)])
        assert rc == 0
        cli_out = json.loads(capsys.readouterr().out)
        assert cli_out["count"] >= 1
