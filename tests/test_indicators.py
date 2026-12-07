"""Tests for Session 4: world indicators, append-only observations, freshness alerts, and migration 009."""

from __future__ import annotations

import json
import shutil
import sqlite3
from datetime import date
from pathlib import Path

from database.database import Database
from database.repositories.collection_repository import CollectionRepository
from database.repositories.indicator_repository import (
    IndicatorImmutabilityError,
    IndicatorRepository,
)
from interface import open_services
from interface.indicators_view import load_indicators_overview
from main import main as cli_main
from signal_intelligence.connectors.shared_runtime import GLOBAL_RESPONSE_CACHE
from signal_intelligence.connectors.source_registry import (
    SourceAccessError,
    SourceRegistry,
)
from signal_intelligence.indicator_collector import collect_indicators


def _make_temp_db(tmp_path: Path) -> Database:
    tmp_path.mkdir(parents=True, exist_ok=True)
    db = Database(tmp_path / "indicators_test.db")
    db.migrate()
    SourceRegistry().sync_to_database(db)
    return db


def test_observations_are_append_only_and_revisions_append_new_row(
    tmp_path: Path,
) -> None:
    db = _make_temp_db(tmp_path)
    repo = IndicatorRepository(db)
    repo.register_indicator(
        indicator_id="test_arxiv_metric",
        name="Test arXiv Metric",
        definition="Test reviewed indicator",
        unit="count",
        source_id="arxiv",
        update_frequency="monthly",
        expected_next_update="2027-01-15",
        direction_note="Higher means more items.",
        licence_note="arXiv metadata",
    )

    o1 = repo.append_observation(
        indicator_id="test_arxiv_metric",
        observed_at="2026-11-30",
        period_start="2026-11-01",
        period_end="2026-11-30",
        value=100.0,
        source_url="https://arxiv.org/list/cs.AI/2026-11",
    )
    assert o1["created"] is True

    # Repository update/delete forbidden
    upd_err = False
    try:
        repo.update_observation(o1["id"], value=200.0)
    except IndicatorImmutabilityError:
        upd_err = True
    assert upd_err

    del_err = False
    try:
        repo.delete_observation(o1["id"])
    except IndicatorImmutabilityError:
        del_err = True
    assert del_err

    # DB trigger update/delete forbidden
    sql_upd_err = False
    try:
        db.execute(
            "UPDATE indicator_observations SET value = 999.0 WHERE id = ?", (o1["id"],)
        )
    except Exception as exc:
        if "append-only" in str(exc).lower() or isinstance(exc, sqlite3.DatabaseError):
            sql_upd_err = True
    assert sql_upd_err

    sql_del_err = False
    try:
        db.execute("DELETE FROM indicator_observations WHERE id = ?", (o1["id"],))
    except Exception as exc:
        if "append-only" in str(exc).lower() or isinstance(exc, sqlite3.DatabaseError):
            sql_del_err = True
    assert sql_del_err

    # Revised value for the same period appends a new row instead of updating
    o2 = repo.append_observation(
        indicator_id="test_arxiv_metric",
        observed_at="2026-12-05",
        period_start="2026-11-01",
        period_end="2026-11-30",
        value=104.0,
        source_url="https://arxiv.org/list/cs.AI/2026-11",
    )
    assert o2["created"] is True
    assert o2["id"] != o1["id"]
    all_obs = repo.get_observations("test_arxiv_metric")
    assert len(all_obs) == 2
    assert [o["value"] for o in all_obs] == [100.0, 104.0]
    db.close()


def test_unreviewed_indicator_source_cannot_be_collected(tmp_path: Path) -> None:
    import json as _ti_json

    from signal_intelligence.connectors.source_registry import SourceRegistry

    ti_reg_path = tmp_path / "ti_registry.json"
    ti_reg_path.write_text(
        _ti_json.dumps(
            {
                "version": "1.0",
                "sources": {
                    "epoch_ai": {
                        "source_id": "epoch_ai",
                        "display_name": "Epoch AI",
                        "access_class": "OPEN",
                        "reviewed": False,
                    },
                    "stanford_ai_index": {
                        "source_id": "stanford_ai_index",
                        "display_name": "Stanford",
                        "access_class": "OPEN",
                        "reviewed": False,
                    },
                    "eur_lex": {
                        "source_id": "eur_lex",
                        "display_name": "EUR-Lex",
                        "access_class": "OPEN",
                        "reviewed": False,
                    },
                    "eia": {
                        "source_id": "eia",
                        "display_name": "EIA",
                        "access_class": "OPEN",
                        "reviewed": False,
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
    ti_reg = SourceRegistry(registry_path=ti_reg_path)
    db = _make_temp_db(tmp_path)
    repo = IndicatorRepository(db)
    inds = repo.sync_from_config(Path("config/indicators.yaml"), registry=ti_reg)
    assert len(inds) >= 8

    # Any indicator whose source is unreviewed/excluded must be blocked_until_reviewed
    blocked_ids = [
        i["id"]
        for i in inds
        if i["status"] == "blocked_until_reviewed" and i.get("active")
    ]
    assert len(blocked_ids) >= 1
    target_blocked = blocked_ids[0]

    raised = False
    try:
        collect_indicators(
            indicator_repository=repo,
            registry=ti_reg,
            indicator_ids=[target_blocked],
        )
    except SourceAccessError:
        raised = True
    assert raised
    db.close()


def test_missed_update_triggers_freshness_alert(tmp_path: Path) -> None:
    db = _make_temp_db(tmp_path)
    repo = IndicatorRepository(db)
    repo.register_indicator(
        indicator_id="stale_reviewed_ind",
        name="Stale Reviewed Indicator",
        definition="Tests missed update alert",
        unit="count",
        source_id="arxiv",
        update_frequency="monthly",
        expected_next_update="2026-10-01",
        direction_note="Higher is larger.",
        licence_note="arXiv metadata",
    )
    alerts = repo.check_freshness(as_of_date=date(2026, 10, 15), grace_days=7)
    assert len(alerts) == 1
    assert alerts[0]["alert_type"] == "indicator_stale"
    assert alerts[0]["source_id"] == "arxiv"

    col_repo = CollectionRepository(db)
    open_alerts = col_repo.get_alerts(status="open", source_id="arxiv")
    assert any(a["alert_type"] == "indicator_stale" for a in open_alerts)
    db.close()


def test_running_indicator_collection_twice_does_not_duplicate_observations(
    tmp_path: Path,
) -> None:
    db = _make_temp_db(tmp_path)
    repo = IndicatorRepository(db)

    # Create a test-local registry JSON with 4 reviewed OPEN sources (never modifying config/source_registry.json)
    reg_data = json.loads(
        Path("config/source_registry.json").read_text(encoding="utf-8")
    )
    for sid in ("epoch_ai", "eur_lex", "eia", "uspto"):
        reg_data["sources"][sid].update(
            {
                "access_class": "OPEN",
                "reviewed": True,
                "review_date": "2026-12-06",
                "reviewer": "test_human",
                "metadata_allowed": True,
            }
        )
    test_reg_path = tmp_path / "test_registry.json"
    test_reg_path.write_text(json.dumps(reg_data), encoding="utf-8")
    test_reg = SourceRegistry(registry_path=test_reg_path)

    repo.sync_from_config(Path("config/indicators.yaml"), registry=test_reg)
    target_ids = [
        "training_compute_notable_models",
        "binding_ai_regulatory_acts_per_month",
        "data_centre_electricity_demand",
        "ai_patent_filings_per_month",
    ]
    sample_obs = {
        "training_compute_notable_models": [
            {
                "observed_at": "2026-11-30",
                "period_start": "2026-11-01",
                "period_end": "2026-11-30",
                "value": 25.6,
                "source_url": "https://epoch.ai/data/notable-ai-models",
            }
        ],
        "binding_ai_regulatory_acts_per_month": [
            {
                "observed_at": "2026-11-30",
                "period_start": "2026-11-01",
                "period_end": "2026-11-30",
                "value": 3.0,
                "source_url": "https://eur-lex.europa.eu/",
            }
        ],
        "data_centre_electricity_demand": [
            {
                "observed_at": "2026-11-30",
                "period_start": "2026-09-01",
                "period_end": "2026-11-30",
                "value": 180.5,
                "source_url": "https://www.eia.gov/",
            }
        ],
        "ai_patent_filings_per_month": [
            {
                "observed_at": "2026-11-30",
                "period_start": "2026-11-01",
                "period_end": "2026-11-30",
                "value": 420.0,
                "source_url": "https://developer.uspto.gov/",
            }
        ],
    }
    fetchers = {
        iid: (lambda ind, reg, rows=sample_obs[iid]: rows) for iid in target_ids
    }

    GLOBAL_RESPONSE_CACHE.clear()
    first = collect_indicators(
        indicator_repository=repo,
        registry=test_reg,
        indicator_ids=target_ids,
        fetchers=fetchers,
    )
    assert first["collected_count"] == 4
    assert all(r["appended"] == 1 for r in first["collected"])

    second = collect_indicators(
        indicator_repository=repo,
        registry=test_reg,
        indicator_ids=target_ids,
        fetchers=fetchers,
    )
    assert second["collected_count"] == 4
    assert all(
        r["appended"] == 0 and r["deduplicated"] == 1 for r in second["collected"]
    )
    for iid in target_ids:
        assert len(repo.get_observations(iid)) == 1
    db.close()


def test_migration_009_runs_on_copy_of_real_db(tmp_path: Path) -> None:
    real_db = Path("data/oasios.db")
    if not real_db.exists():
        return
    tmp_path.mkdir(parents=True, exist_ok=True)
    copy_db = tmp_path / "oasios_copy_009.db"
    shutil.copy2(real_db, copy_db)

    db = Database(copy_db)
    applied = db.migrate()
    assert (
        9 in applied
        or db.fetchone(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='indicators'"
        )
        is not None
    )
    assert (
        db.fetchone(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='indicator_observations'"
        )
        is not None
    )
    db.close()


def test_cli_indicators_list_show_freshness_and_dashboard_overview(
    tmp_path: Path, capsys
) -> None:
    db_path = tmp_path / "cli_ind.db"
    rc_list = cli_main(["indicators", "list", "--db-path", str(db_path)])
    assert rc_list == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["count"] >= 8

    blocked_items = [
        i for i in listed["indicators"] if i["status"] == "blocked_until_reviewed"
    ]
    assert len(blocked_items) >= 1
    sample_id = blocked_items[0]["id"]

    rc_show = cli_main(["indicators", "show", sample_id, "--db-path", str(db_path)])
    assert rc_show == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["indicator"]["status"] == "blocked_until_reviewed"

    rc_fresh = cli_main(["indicators", "freshness", "--db-path", str(db_path)])
    assert rc_fresh == 0
    fresh_out = json.loads(capsys.readouterr().out)
    assert fresh_out["stale_count"] == 0

    ctx = open_services(db_path=str(db_path), with_ollama=False)
    try:
        ov = load_indicators_overview(ctx)
        assert ov["total"] >= 8
        assert ov["blocked"] == len(blocked_items)
    finally:
        ctx.close()
