"""Unit tests for core/resource_manager.py."""

from core.resource_manager import ResourceManager


def test_resource_manager_snapshot_and_summary():
    rm = ResourceManager(min_free_mb=1536.0)
    snap = rm.snapshot("start")
    assert snap.label == "start"
    assert snap.process_rss_mb >= 0.0

    summary = rm.summary()
    assert summary["sample_count"] == 1
    assert summary["peak_rss_mb"] >= 0.0


def test_should_unload_model_respects_threshold(monkeypatch):
    rm = ResourceManager(min_free_mb=2048.0)
    monkeypatch.setattr(rm, "_read_system_available_mb", lambda: 1024.0)
    assert rm.should_unload_model() is True

    monkeypatch.setattr(rm, "_read_system_available_mb", lambda: 4096.0)
    assert rm.should_unload_model() is False
