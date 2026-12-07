"""Tests for Session 1: collection_runs, source_coverage, source_events, alerts, and scheduled collection."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager
from database.database import Database
from database.repositories.collection_repository import CollectionRepository
from database.repositories.signal_repository import SignalRepository
from interface import open_services
from interface.dashboard import load_dashboard_overview
from interface.signal_view import load_signals_overview
from main import main as cli_main
from signal_intelligence.connectors.source_registry import (
    SourceAccessError,
    SourceRegistry,
)
from signal_intelligence.scheduled_collector import collect_reviewed_sources


def _make_temp_db(tmp_path: Path) -> Database:
    tmp_path.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "test_session1.db"
    db = Database(db_path)
    db.migrate()
    return db


class _FakeConnector:
    def __init__(
        self,
        items: list[dict] | None = None,
        *,
        error: Exception | None = None,
        rate_limit_events: int = 0,
    ) -> None:
        self._items = items or []
        self._error = error
        self.rate_limit_events = rate_limit_events

    def fetch_signals(self, query: str = "", max_items: int = 10) -> list[dict]:
        if self._error is not None:
            raise self._error
        return list(self._items)[:max_items]


def test_zero_items_creates_alert_and_run_record(tmp_path: Path) -> None:
    db = _make_temp_db(tmp_path)
    sig_repo = SignalRepository(db)
    col_repo = CollectionRepository(db)
    cfg = ConfigManager()
    log = LoggingManager(config_manager=cfg)

    res = collect_reviewed_sources(
        signal_repository=sig_repo,
        collection_repository=col_repo,
        config=cfg,
        logger_manager=log,
        sources=["arxiv"],
        connector_factories={"arxiv": lambda _c, _l, _r: _FakeConnector([])},
    )
    assert res["runs_count"] == 1
    run = res["runs"][0]
    assert run["source_id"] == "arxiv"
    assert run["items_fetched"] == 0
    assert run["items_kept"] == 0
    assert run["review_status_at_run"] == "reviewed"
    assert run["access_class_at_run"] == "OPEN"

    alerts = col_repo.get_alerts(status="open", source_id="arxiv")
    assert len(alerts) == 1
    assert alerts[0]["alert_type"] == "zero_items"
    db.close()


def test_error_run_records_error_text_and_alert(tmp_path: Path) -> None:
    db = _make_temp_db(tmp_path)
    sig_repo = SignalRepository(db)
    col_repo = CollectionRepository(db)
    cfg = ConfigManager()
    log = LoggingManager(config_manager=cfg)

    res = collect_reviewed_sources(
        signal_repository=sig_repo,
        collection_repository=col_repo,
        config=cfg,
        logger_manager=log,
        sources=["arxiv"],
        connector_factories={
            "arxiv": lambda _c, _l, _r: _FakeConnector(
                error=RuntimeError("upstream 503"), rate_limit_events=2
            )
        },
    )
    assert res["runs_count"] == 1
    assert "upstream 503" in (res["runs"][0]["error_text"] or "")
    alerts = col_repo.get_alerts(status="open", source_id="arxiv")
    assert len(alerts) == 1
    assert alerts[0]["alert_type"] == "error_run"
    assert "upstream 503" in alerts[0]["message"]
    db.close()


def test_coverage_anomaly_and_source_event_annotation(tmp_path: Path) -> None:
    db = _make_temp_db(tmp_path)
    col_repo = CollectionRepository(db)

    # Four baseline weeks with ~10 items kept each
    baseline_weeks = [
        ("2026-10-05T10:00:00Z", "2026-10-05T10:01:00Z", 10),
        ("2026-10-12T10:00:00Z", "2026-10-12T10:01:00Z", 10),
        ("2026-10-19T10:00:00Z", "2026-10-19T10:01:00Z", 10),
        ("2026-10-26T10:00:00Z", "2026-10-26T10:01:00Z", 10),
    ]
    for s_at, e_at, kept in baseline_weeks:
        col_repo.record_collection_run(
            source_id="arxiv",
            started_at=s_at,
            ended_at=e_at,
            items_fetched=kept,
            items_kept=kept,
            review_status_at_run="reviewed",
            access_class_at_run="OPEN",
        )

    # Sharp drop in week 5 (1 item kept vs median 10 -> factor 10x > 2.0)
    col_repo.record_collection_run(
        source_id="arxiv",
        started_at="2026-11-02T10:00:00Z",
        ended_at="2026-11-02T10:01:00Z",
        items_fetched=1,
        items_kept=1,
        review_status_at_run="reviewed",
        access_class_at_run="OPEN",
    )
    col_repo.record_source_event(
        source_id="arxiv",
        event_type="query_change",
        event_date="2026-11-02",
        description="Narrowed arXiv category filter to cs.AI",
    )

    cov = col_repo.get_weekly_coverage(weeks=5, anomaly_factor=2.0)
    assert len(cov) == 5
    latest = cov[0]
    assert latest["items_kept"] == 1
    assert latest["trailing_4w_median"] == 10.0
    assert latest["anomaly_flag"] is True
    assert len(latest["events"]) == 1
    assert latest["events"][0]["event_type"] == "query_change"
    assert "Narrowed arXiv" in latest["events"][0]["description"]
    db.close()


def test_scheduled_collector_refuses_unreviewed_and_excluded_and_cli_rejects_flag(
    tmp_path: Path,
) -> None:
    db = _make_temp_db(tmp_path)
    sig_repo = SignalRepository(db)
    col_repo = CollectionRepository(db)
    import json as _sc_json

    reg_path = tmp_path / "sched_registry.json"
    reg_path.write_text(
        _sc_json.dumps(
            {
                "version": "1.0",
                "sources": {
                    "unreviewed_src": {
                        "source_id": "unreviewed_src",
                        "display_name": "Unreviewed",
                        "access_class": "CONDITIONAL",
                        "reviewed": False,
                    },
                    "metaculus": {
                        "source_id": "metaculus",
                        "display_name": "Metaculus",
                        "access_class": "EXCLUDED",
                        "reviewed": True,
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    reg = SourceRegistry(registry_path=reg_path)

    # Unreviewed source must be refused
    unreviewed_sid = next(
        sid
        for sid, e in reg.all_entries().items()
        if not e.reviewed and e.access_class != "EXCLUDED"
    )
    raised = False
    try:
        collect_reviewed_sources(
            signal_repository=sig_repo,
            collection_repository=col_repo,
            registry=reg,
            sources=[unreviewed_sid],
        )
    except SourceAccessError:
        raised = True
    assert raised, f"Expected SourceAccessError for unreviewed source {unreviewed_sid}"

    # Excluded source (metaculus) must be refused even though reviewed=True
    raised_excl = False
    try:
        collect_reviewed_sources(
            signal_repository=sig_repo,
            collection_repository=col_repo,
            registry=reg,
            sources=["metaculus"],
        )
    except SourceAccessError:
        raised_excl = True
    assert raised_excl, "Expected SourceAccessError for excluded source metaculus"
    db.close()

    # CLI must NOT accept --allow-unreviewed on collect
    exit_code = None
    try:
        cli_main(["collect", "--all-reviewed", "--allow-unreviewed"])
    except SystemExit as exc:
        exit_code = exc.code
    assert exit_code == 2


def test_running_same_collection_twice_does_not_double_count_signals(
    tmp_path: Path,
) -> None:
    db = _make_temp_db(tmp_path)
    sig_repo = SignalRepository(db)
    col_repo = CollectionRepository(db)
    cfg = ConfigManager()
    log = LoggingManager(config_manager=cfg)

    sample_items = [
        {
            "title": "Frontier Scaling Benchmarks 2026",
            "summary": "Empirical compute scaling measurements across open evaluation suites.",
            "source_name": "arxiv",
            "source_url": "https://arxiv.org/abs/2612.00001",
            "signal_type": "research",
            "published_at": "2026-12-01T00:00:00Z",
        },
        {
            "title": "Alignment Verification Protocols",
            "summary": "Formal oversight mechanisms for autonomous tool-using agents.",
            "source_name": "arxiv",
            "source_url": "https://arxiv.org/abs/2612.00002",
            "signal_type": "alignment",
            "published_at": "2026-12-02T00:00:00Z",
        },
    ]

    factory = {"arxiv": lambda _c, _l, _r: _FakeConnector(sample_items)}
    first = collect_reviewed_sources(
        signal_repository=sig_repo,
        collection_repository=col_repo,
        config=cfg,
        logger_manager=log,
        sources=["arxiv"],
        connector_factories=factory,
    )
    assert first["runs"][0]["items_fetched"] == 2
    assert first["runs"][0]["items_kept"] == 2
    count_after_first = sig_repo.count()

    second = collect_reviewed_sources(
        signal_repository=sig_repo,
        collection_repository=col_repo,
        config=cfg,
        logger_manager=log,
        sources=["arxiv"],
        connector_factories=factory,
    )
    assert second["runs"][0]["items_fetched"] == 2
    assert second["runs"][0]["items_kept"] == 0
    assert second["runs"][0]["duplicates_count"] == 2
    assert sig_repo.count() == count_after_first
    db.close()


def test_migration_006_runs_on_copy_of_real_db(tmp_path: Path) -> None:
    real_db = Path("data/oasios.db")
    if not real_db.exists():
        return
    tmp_path.mkdir(parents=True, exist_ok=True)
    copy_db = tmp_path / "oasios_copy.db"
    shutil.copy2(real_db, copy_db)

    db = Database(copy_db)
    applied = db.migrate()
    assert (
        6 in applied
        or db.fetchone(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='collection_runs'"
        )
        is not None
    )
    assert (
        db.fetchone(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='source_events'"
        )
        is not None
    )
    assert (
        db.fetchone(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='collection_alerts'"
        )
        is not None
    )
    assert (
        db.fetchone(
            "SELECT name FROM sqlite_master WHERE type='view' AND name='source_coverage'"
        )
        is not None
    )
    db.close()


def test_cli_coverage_and_alerts_and_view_tool_health(tmp_path: Path, capsys) -> None:
    tmp_path.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "cli_test.db"
    ctx = open_services(db_path=str(db_path), with_ollama=False)
    try:
        ctx.collection.record_collection_run(
            source_id="arxiv",
            started_at="2026-12-01T00:00:00Z",
            ended_at="2026-12-01T00:01:00Z",
            items_fetched=0,
            items_kept=0,
            review_status_at_run="reviewed",
            access_class_at_run="OPEN",
        )
        ctx.collection.create_alert(
            source_id="arxiv",
            alert_type="zero_items",
            message="Zero items fetched",
        )
        ov = load_dashboard_overview(ctx)
        assert "tool_health" in ov
        assert len(ov["tool_health"]["weekly_coverage"]) == 1
        assert len(ov["tool_health"]["open_alerts"]) == 1

        sig_data = load_signals_overview(ctx)
        assert "tool_health" in sig_data
        assert len(sig_data["tool_health"]["open_alerts"]) == 1
    finally:
        ctx.close()

    rc_cov = cli_main(["coverage", "--weeks", "4", "--db-path", str(db_path)])
    assert rc_cov == 0
    cov_out = json.loads(capsys.readouterr().out)
    assert cov_out["weeks"] == 4
    assert len(cov_out["coverage"]) == 1

    rc_alerts = cli_main(["alerts", "--status", "open", "--db-path", str(db_path)])
    assert rc_alerts == 0
    alerts_out = json.loads(capsys.readouterr().out)
    assert alerts_out["count"] == 1
