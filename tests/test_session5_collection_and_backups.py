"""Session 5 tests: continuous collection observability, registry enforcement, and backup pruning."""

from __future__ import annotations

import logging
import shutil
import time
from pathlib import Path

import pytest

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager
from database.database import Database
from database.repositories.collection_repository import CollectionRepository
from database.repositories.signal_repository import SignalRepository
from main import _cmd_backup, _cmd_backups
from signal_intelligence.connectors.source_registry import (
    SourceAccessError,
    SourceRegistry,
)
from signal_intelligence.scheduled_collector import collect_reviewed_sources

ROOT = Path(__file__).resolve().parent.parent


class _FakeConnector:
    def __init__(
        self,
        items: list[dict] | None = None,
        *,
        exc: Exception | None = None,
        rate_limit_events: int = 0,
    ) -> None:
        self._items = items or []
        self._exc = exc
        self.rate_limit_events = rate_limit_events
        self.min_request_interval = 0.0

    def fetch_signals(self, query: str = "", max_items: int = 10) -> list[dict]:
        if self._exc is not None:
            raise self._exc
        return list(self._items)[:max_items]


def _setup_temp_db(
    tmp_path: Path,
) -> tuple[Path, Database, SignalRepository, CollectionRepository]:
    db_path = tmp_path / "test_collect.db"
    shutil.copy2(ROOT / "data" / "fixture_oasios.db", db_path)
    db = Database(str(db_path))
    return db_path, db, SignalRepository(db), CollectionRepository(db)


def test_collect_full_success_and_duplicate_content(tmp_path):
    _, db, sig_repo, col_repo = _setup_temp_db(tmp_path)
    cfg = ConfigManager()
    log = LoggingManager(config_manager=cfg)
    try:
        sample = [
            {
                "title": "Frontier Eval Benchmark",
                "summary": "New evaluation suite for autonomous tool-use safety.",
                "source_name": "arxiv",
                "source_url": "https://arxiv.org/abs/2612.10001",
                "signal_type": "research",
                "published_at": "2026-12-01T00:00:00Z",
            }
        ]
        factory = {"arxiv": lambda _c, _l, _r: _FakeConnector(sample)}
        first = collect_reviewed_sources(
            signal_repository=sig_repo,
            collection_repository=col_repo,
            config=cfg,
            logger_manager=log,
            sources=["arxiv"],
            connector_factories=factory,
        )
        assert first["runs_count"] == 1
        assert first["runs"][0]["items_fetched"] == 1
        assert first["runs"][0]["items_kept"] == 1
        assert first["alerts_created_count"] == 0

        # Duplicate content on second run
        second = collect_reviewed_sources(
            signal_repository=sig_repo,
            collection_repository=col_repo,
            config=cfg,
            logger_manager=log,
            sources=["arxiv"],
            connector_factories=factory,
        )
        assert second["runs"][0]["items_fetched"] == 1
        assert second["runs"][0]["items_kept"] == 0
        assert second["runs"][0]["duplicates_count"] >= 1
    finally:
        db.close()


def _make_isolated_registry(
    tmp_path: Path,
    *,
    reviewed_sources: tuple[str, ...] = ("arxiv", "github", "huggingface"),
    unreviewed_sources: tuple[str, ...] = ("unreviewed_test_source",),
    missing_terms_sources: tuple[str, ...] = (),
    filename: str = "source_registry_test.json",
) -> SourceRegistry:
    import json

    sources: dict[str, dict] = {}
    for sid in reviewed_sources:
        sources[sid] = {
            "display_name": sid,
            "wave": 0,
            "access_class": "OPEN",
            "reviewed": True,
            "review_date": "2026-12-01",
            "reviewer": "test_reviewer",
            "license": "CC-BY-4.0",
            "attribution": f"Test attribution for {sid}.",
            "terms_url": (
                None
                if sid in missing_terms_sources
                else f"https://example.org/{sid}/terms"
            ),
            "metadata_allowed": True,
            "full_text_allowed": False,
            "evidence_type": "primary_data",
            "credibility_score": 0.90,
            "rate_limit_seconds": 1.0,
        }
    for sid in unreviewed_sources:
        sources[sid] = {
            "display_name": sid,
            "wave": 0,
            "access_class": "OPEN",
            "reviewed": False,
            "review_date": None,
            "reviewer": None,
            "license": "Unknown",
            "attribution": f"Test attribution for {sid}.",
            "terms_url": None,
            "metadata_allowed": True,
            "full_text_allowed": False,
            "evidence_type": "primary_data",
            "credibility_score": 0.70,
            "rate_limit_seconds": 1.0,
        }
    reg_path = tmp_path / filename
    reg_path.write_text(json.dumps({"sources": sources}, indent=2), encoding="utf-8")
    return SourceRegistry(registry_path=reg_path)


def test_collect_partial_failure_and_alert_creation(tmp_path):
    _, db, sig_repo, col_repo = _setup_temp_db(tmp_path)
    cfg = ConfigManager()
    log = LoggingManager(config_manager=cfg)
    reg = _make_isolated_registry(
        tmp_path,
        reviewed_sources=("arxiv", "github", "huggingface"),
        unreviewed_sources=(),
        filename="registry_partial.json",
    )
    try:
        factories = {
            "arxiv": lambda _c, _l, _r: _FakeConnector(
                [
                    {
                        "title": "Compute Scaling Note",
                        "summary": "Empirical compute scaling measurements.",
                        "source_name": "arxiv",
                        "source_url": "https://arxiv.org/abs/2612.10002",
                        "signal_type": "research",
                        "published_at": "2026-12-02T00:00:00Z",
                    }
                ]
            ),
            "github": lambda _c, _l, _r: _FakeConnector(
                exc=RuntimeError("503 upstream timeout")
            ),
            "huggingface": lambda _c, _l, _r: _FakeConnector([]),
        }
        res = collect_reviewed_sources(
            signal_repository=sig_repo,
            collection_repository=col_repo,
            config=cfg,
            logger_manager=log,
            registry=reg,
            sources=["arxiv", "github", "huggingface"],
            connector_factories=factories,
            sleep_fn=lambda _s: None,
        )
        assert res["runs_count"] == 3
        alert_types = {a["alert_type"] for a in res["alerts"]}
        assert "error_run" in alert_types
        assert "zero_items" in alert_types
        open_alerts = col_repo.get_alerts(status="open")
        assert len(open_alerts) >= 2
    finally:
        db.close()


def test_collect_enforces_rate_limit_terms_warning_and_refuses_unreviewed(
    tmp_path, caplog
):
    _, db, sig_repo, col_repo = _setup_temp_db(tmp_path)
    cfg = ConfigManager()
    log = LoggingManager(config_manager=cfg)
    reg = _make_isolated_registry(
        tmp_path,
        reviewed_sources=("arxiv", "github"),
        unreviewed_sources=("unreviewed_test_source",),
        filename="registry_unreviewed.json",
    )
    try:
        # Unreviewed/excluded sources must be refused
        with pytest.raises(SourceAccessError):
            collect_reviewed_sources(
                signal_repository=sig_repo,
                collection_repository=col_repo,
                config=cfg,
                logger_manager=log,
                registry=reg,
                sources=["unreviewed_test_source"],
            )

        # Rate limit & missing terms_url warning
        created_connectors: list[_FakeConnector] = []
        sleeps: list[float] = []

        def _make_conn(_c, _l, _r):
            c = _FakeConnector(
                [
                    {
                        "title": "Sample Signal",
                        "summary": "Sample summary text.",
                        "source_name": "arxiv",
                        "source_url": "https://arxiv.org/abs/2612.10003",
                        "signal_type": "research",
                        "published_at": "2026-12-03T00:00:00Z",
                    }
                ]
            )
            created_connectors.append(c)
            return c

        reg_missing_terms = _make_isolated_registry(
            tmp_path,
            reviewed_sources=("arxiv", "github"),
            unreviewed_sources=(),
            missing_terms_sources=("github",),
            filename="source_registry_test.json",
        )

        with caplog.at_level(logging.WARNING):
            res = collect_reviewed_sources(
                signal_repository=sig_repo,
                collection_repository=col_repo,
                config=cfg,
                logger_manager=log,
                registry=reg_missing_terms,
                sources=["arxiv", "github"],
                connector_factories={"arxiv": _make_conn, "github": _make_conn},
                sleep_fn=sleeps.append,
            )

        assert len(created_connectors) == 2
        assert created_connectors[0].min_request_interval >= float(
            reg.get("arxiv").rate_limit_seconds
        )
        assert len(sleeps) == 1
        assert res["warnings_count"] >= 1
        assert any("no terms_url" in r.getMessage() for r in caplog.records)
    finally:
        db.close()


def test_backup_and_backups_prune_with_confirmation(tmp_path, monkeypatch):
    db_path = tmp_path / "oasios.db"
    shutil.copy2(ROOT / "data" / "fixture_oasios.db", db_path)

    # Create 3 distinct backups
    for _ in range(3):
        code, payload = _cmd_backup(str(db_path))
        assert code == 0
        assert Path(payload["backup_path"]).exists()
        time.sleep(0.02)

    code_list, list_payload = _cmd_backups(str(db_path), prune=False)
    assert code_list == 0
    assert list_payload["count"] == 3

    # Declining confirmation aborts without deleting
    monkeypatch.setattr("builtins.input", lambda _prompt: "n")
    code_abort, abort_payload = _cmd_backups(
        str(db_path), prune=True, keep=1, assume_yes=False
    )
    assert code_abort == 1
    assert abort_payload["status"] == "aborted"
    assert len(abort_payload["would_delete"]) == 2
    assert _cmd_backups(str(db_path))[1]["count"] == 3

    # Confirming deletes the 2 oldest and keeps 1
    monkeypatch.setattr("builtins.input", lambda _prompt: "y")
    code_ok, ok_payload = _cmd_backups(
        str(db_path), prune=True, keep=1, assume_yes=False
    )
    assert code_ok == 0
    assert len(ok_payload["deleted"]) == 2
    assert _cmd_backups(str(db_path))[1]["count"] == 1
