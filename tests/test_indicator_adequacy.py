"""Tests for Session 5: indicator adequacy, simulation MDC, backfill, and migration 010."""

from __future__ import annotations

import json
import shutil
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from analysis.adequacy import (
    _mann_kendall_power_batch,
    evaluate_indicator_adequacy,
    theil_sen_slope,
)
from database.database import Database
from database.repositories.indicator_repository import IndicatorRepository
from main import main as cli_main
from signal_intelligence.connectors.shared_runtime import GLOBAL_RESPONSE_CACHE
from signal_intelligence.connectors.source_registry import (
    SourceAccessError,
    SourceRegistry,
)
from signal_intelligence.indicator_collector import backfill_indicator


def _make_temp_db(tmp_path: Path) -> Database:
    tmp_path.mkdir(parents=True, exist_ok=True)
    db = Database(tmp_path / "adequacy_test.db")
    db.migrate()
    SourceRegistry().sync_to_database(db)
    return db


def _seed_monthly_series(
    repo: IndicatorRepository,
    ind_id: str,
    values: list[float],
    *,
    start: date = date(2024, 1, 15),
    step_days: int = 30,
) -> None:
    for idx, val in enumerate(values):
        obs_dt = start + timedelta(days=idx * step_days)
        p_start = obs_dt.replace(day=1).isoformat()
        p_end = obs_dt.isoformat()
        repo.append_observation(
            indicator_id=ind_id,
            observed_at=obs_dt.isoformat(),
            period_start=p_start,
            period_end=p_end,
            value=float(val),
            source_url="https://arxiv.org/list/cs.AI/recent",
        )


def test_long_low_noise_adequate_and_short_insufficient_with_reasons(
    tmp_path: Path,
) -> None:
    db = _make_temp_db(tmp_path)
    repo = IndicatorRepository(db)
    repo.register_indicator(
        indicator_id="long_ind",
        name="Long Low Noise",
        definition="Synthetic long series",
        unit="units",
        source_id="arxiv",
        update_frequency="monthly",
        expected_next_update="2027-01-15",
        direction_note="Higher is larger.",
        licence_note="test",
    )
    rng = np.random.default_rng(7)
    long_vals = [100.0 + 0.5 * i + float(rng.normal(0.0, 0.4)) for i in range(25)]
    _seed_monthly_series(repo, "long_ind", long_vals)

    ev_long = evaluate_indicator_adequacy(repo, "long_ind")
    assert ev_long["adequacy_status"] == "adequate"
    assert ev_long["n_observations"] == 25
    assert ev_long["mdc_value"] is not None
    assert ev_long["reasons"]

    repo.register_indicator(
        indicator_id="short_ind",
        name="Short Series",
        definition="Synthetic short series",
        unit="units",
        source_id="arxiv",
        update_frequency="monthly",
        expected_next_update="2027-01-15",
        direction_note="Higher is larger.",
        licence_note="test",
    )
    _seed_monthly_series(repo, "short_ind", [10.0, 11.0, 12.0, 13.0, 14.0])
    ev_short = evaluate_indicator_adequacy(repo, "short_ind")
    assert ev_short["adequacy_status"] == "insufficient"
    joined = " ".join(ev_short["reasons"]).lower()
    assert "observations below minimum" in joined
    assert "history below minimum" in joined
    db.close()


def test_high_missing_or_revision_rate_downgrades_with_reason(tmp_path: Path) -> None:
    db = _make_temp_db(tmp_path)
    repo = IndicatorRepository(db)

    # High missing rate: 20 observations spread across 36 months (~45% missing)
    repo.register_indicator(
        indicator_id="sparse_ind",
        name="Sparse Series",
        definition="High missing rate",
        unit="units",
        source_id="arxiv",
        update_frequency="monthly",
        expected_next_update="2027-01-15",
        direction_note="Higher is larger.",
        licence_note="test",
    )
    for idx in range(20):
        obs_dt = date(2023, 1, 15) + timedelta(days=idx * 55)
        repo.append_observation(
            indicator_id="sparse_ind",
            observed_at=obs_dt.isoformat(),
            period_start=obs_dt.isoformat(),
            period_end=obs_dt.isoformat(),
            value=50.0 + idx * 0.2,
            source_url="https://arxiv.org/",
        )
    ev_sparse = evaluate_indicator_adequacy(repo, "sparse_ind")
    assert ev_sparse["adequacy_status"] == "insufficient"
    assert any("missing rate" in r.lower() for r in ev_sparse["reasons"])

    # High revision rate: 22 periods where 10 periods are revised (> 30% revision rate)
    repo.register_indicator(
        indicator_id="revised_ind",
        name="Heavily Revised Series",
        definition="High revision rate",
        unit="units",
        source_id="arxiv",
        update_frequency="monthly",
        expected_next_update="2027-01-15",
        direction_note="Higher is larger.",
        licence_note="test",
    )
    _seed_monthly_series(repo, "revised_ind", [100.0 + i for i in range(22)])
    for idx in range(10):
        obs_dt = date(2024, 1, 15) + timedelta(days=idx * 30)
        repo.append_observation(
            indicator_id="revised_ind",
            observed_at=obs_dt.isoformat(),
            period_start=obs_dt.replace(day=1).isoformat(),
            period_end=obs_dt.isoformat(),
            value=105.0 + idx,
            source_url="https://arxiv.org/",
        )
    ev_rev = evaluate_indicator_adequacy(repo, "revised_ind")
    assert ev_rev["adequacy_status"] == "insufficient"
    assert any("revision rate" in r.lower() for r in ev_rev["reasons"])
    db.close()


def test_planted_trend_power_above_and_below_mdc_with_fixed_seed(
    tmp_path: Path,
) -> None:
    db = _make_temp_db(tmp_path)
    repo = IndicatorRepository(db)
    repo.register_indicator(
        indicator_id="power_ind",
        name="Power Verification Series",
        definition="Verifies MDC power calibration",
        unit="units",
        source_id="arxiv",
        update_frequency="monthly",
        expected_next_update="2027-01-15",
        direction_note="Higher is larger.",
        licence_note="test",
    )
    rng = np.random.default_rng(123)
    vals = [100.0 + 2.0 * float(rng.normal()) for _ in range(24)]
    _seed_monthly_series(repo, "power_ind", vals)

    ev = evaluate_indicator_adequacy(repo, "power_ind")
    mdc = float(ev["mdc_value"])
    assert mdc > 0.0

    obs = repo.get_observations("power_ind")
    dates = [date.fromisoformat(o["observed_at"][:10]) for o in obs]
    t_years = np.array([(d - dates[0]).days / 365.25 for d in dates], dtype=float)
    y = np.array([float(o["value"]) for o in obs], dtype=float)
    slope, intercept = theil_sen_slope(t_years, y)
    residuals = y - (slope * t_years + intercept)

    pwr_above = _mann_kendall_power_batch(
        t_years,
        residuals,
        mdc * 1.5,
        alpha=0.05,
        n_runs=500,
        rng=np.random.default_rng(42),
    )
    pwr_below = _mann_kendall_power_batch(
        t_years,
        residuals,
        mdc * 0.05,
        alpha=0.05,
        n_runs=500,
        rng=np.random.default_rng(42),
    )
    assert pwr_above >= 0.80
    assert pwr_below <= 0.12
    db.close()


def test_thresholds_stored_and_new_evaluation_appends_row(tmp_path: Path) -> None:
    db = _make_temp_db(tmp_path)
    repo = IndicatorRepository(db)
    repo.register_indicator(
        indicator_id="append_ind",
        name="Append Test",
        definition="Tests append-only adequacy",
        unit="units",
        source_id="arxiv",
        update_frequency="monthly",
        expected_next_update="2027-01-15",
        direction_note="Higher is larger.",
        licence_note="test",
    )
    _seed_monthly_series(repo, "append_ind", [1.0 * i for i in range(22)])

    ev1 = evaluate_indicator_adequacy(
        repo, "append_ind", thresholds_override={"min_observations": 20}
    )
    ev2 = evaluate_indicator_adequacy(
        repo, "append_ind", thresholds_override={"min_observations": 25}
    )
    assert ev1["id"] != ev2["id"]
    assert ev1["thresholds"]["min_observations"] == 20
    assert ev2["thresholds"]["min_observations"] == 25
    assert ev1["adequacy_status"] == "adequate"
    assert ev2["adequacy_status"] == "insufficient"

    hist = repo.get_adequacy_history("append_ind")
    assert len(hist) == 2

    # Trigger blocks UPDATE/DELETE on indicator_adequacy
    blocked = False
    try:
        db.execute(
            "UPDATE indicator_adequacy SET adequacy_status = 'adequate' WHERE id = ?",
            (ev2["id"],),
        )
    except Exception as exc:
        if "append-only" in str(exc).lower() or isinstance(exc, sqlite3.DatabaseError):
            blocked = True
    assert blocked
    db.close()


def test_backfilled_observations_flagged_and_never_counted_as_realtime(
    tmp_path: Path,
) -> None:
    db = _make_temp_db(tmp_path)
    repo = IndicatorRepository(db)
    repo.register_indicator(
        indicator_id="bf_arxiv",
        name="Backfilled Reviewed Indicator",
        definition="Tests backfill flag",
        unit="count",
        source_id="arxiv",
        update_frequency="monthly",
        expected_next_update="2027-01-15",
        direction_note="Higher is larger.",
        licence_note="arXiv",
    )

    # Refuses unreviewed source
    repo.register_indicator(
        indicator_id="bf_unrev",
        name="Unreviewed Blocked Indicator",
        definition="Should be refused",
        unit="count",
        source_id="uspto",
        update_frequency="monthly",
        expected_next_update="2027-01-15",
        direction_note="Higher is larger.",
        licence_note="uspto",
    )
    import json as _ia_json

    from signal_intelligence.connectors.source_registry import SourceRegistry

    ia_reg_path = tmp_path / "ia_registry.json"
    ia_reg_path.write_text(
        _ia_json.dumps(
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
                    },
                    "uspto": {
                        "source_id": "uspto",
                        "display_name": "USPTO",
                        "access_class": "OPEN",
                        "reviewed": False,
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    ia_reg = SourceRegistry(registry_path=ia_reg_path)
    refused = False
    try:
        backfill_indicator(
            indicator_repository=repo, indicator_id="bf_unrev", registry=ia_reg
        )
    except SourceAccessError:
        refused = True
    assert refused

    GLOBAL_RESPONSE_CACHE.clear()
    rows = [
        {
            "observed_at": (date(2024, 1, 15) + timedelta(days=i * 30)).isoformat(),
            "period_start": (date(2024, 1, 1) + timedelta(days=i * 30)).isoformat(),
            "period_end": (date(2024, 1, 15) + timedelta(days=i * 30)).isoformat(),
            "value": 100.0 + i,
            "source_url": "https://arxiv.org/",
            "source_published_at": (
                date(2024, 1, 16) + timedelta(days=i * 30)
            ).isoformat(),
        }
        for i in range(6)
    ]
    bf_res = backfill_indicator(
        indicator_repository=repo,
        indicator_id="bf_arxiv",
        fetchers={"bf_arxiv": lambda ind, reg: rows},
    )
    assert bf_res["appended"] == 6
    obs = repo.get_observations("bf_arxiv")
    assert all(o["backfilled"] == 1 for o in obs)

    ev = evaluate_indicator_adequacy(repo, "bf_arxiv")
    assert ev["n_realtime"] == 0
    assert ev["n_backfilled"] == 6
    db.close()


def test_seasonality_not_tested_under_two_cycles_and_tested_at_two_cycles(
    tmp_path: Path,
) -> None:
    db = _make_temp_db(tmp_path)
    repo = IndicatorRepository(db)
    repo.register_indicator(
        indicator_id="seas_short",
        name="Under 2 Cycles",
        definition="18 monthly points (< 24)",
        unit="units",
        source_id="arxiv",
        update_frequency="monthly",
        expected_next_update="2027-01-15",
        direction_note="Higher is larger.",
        licence_note="test",
    )
    _seed_monthly_series(repo, "seas_short", [10.0 + (i % 12) for i in range(18)])
    ev_short = evaluate_indicator_adequacy(repo, "seas_short")
    assert ev_short["seasonality_status"] == "not testable"
    assert ev_short["seasonality_period"] is None
    assert ev_short["seasonality_strength"] is None

    repo.register_indicator(
        indicator_id="seas_full",
        name="Two Cycles",
        definition="24 monthly points (== 24)",
        unit="units",
        source_id="arxiv",
        update_frequency="monthly",
        expected_next_update="2027-01-15",
        direction_note="Higher is larger.",
        licence_note="test",
    )
    _seed_monthly_series(
        repo,
        "seas_full",
        [10.0 + 5.0 * np.sin(2 * np.pi * i / 12.0) for i in range(24)],
    )
    ev_full = evaluate_indicator_adequacy(repo, "seas_full")
    assert ev_full["seasonality_status"] == "tested"
    assert ev_full["seasonality_period"] == 12
    assert (
        ev_full["seasonality_strength"] is not None
        and ev_full["seasonality_strength"] > 0.5
    )
    db.close()


def test_migration_010_runs_on_copy_of_real_db_and_cli_adequacy_all(
    tmp_path: Path, capsys
) -> None:
    real_db = Path("data/oasios.db")
    if real_db.exists():
        tmp_path.mkdir(parents=True, exist_ok=True)
        copy_db = tmp_path / "oasios_copy_010.db"
        shutil.copy2(real_db, copy_db)
        db = Database(copy_db)
        applied = db.migrate()
        assert (
            10 in applied
            or db.fetchone(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='indicator_adequacy'"
            )
            is not None
        )
        obs_cols = [
            r["name"] for r in db.fetchall("PRAGMA table_info(indicator_observations)")
        ]
        assert "backfilled" in obs_cols
        assert "source_published_at" in obs_cols
        db.close()

        rc_all = cli_main(
            ["indicators", "adequacy", "--all", "--db-path", str(copy_db)]
        )
        assert rc_all == 0
        out = json.loads(capsys.readouterr().out)
        assert out["count"] >= 8

        rc_list = cli_main(["indicators", "list", "--db-path", str(copy_db)])
        assert rc_list == 0
        listed = json.loads(capsys.readouterr().out)
        assert all(i.get("adequacy") is not None for i in listed["indicators"])
