"""Tests for the unified OASIOS main.py CLI entry point."""

from __future__ import annotations

import contextlib
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import main as oasios_main
from database.database import Database


def test_main_health_scrape_analyze(tmp_path):
    db_file = tmp_path / "test_main.db"
    db = Database(database_path=str(db_file))
    db.initialize()
    db.close()

    # 1. health
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = oasios_main.main(["health", "--db-path", str(db_file)])
    assert rc == 0
    health_out = json.loads(buf.getvalue())
    assert health_out["status"] == "ok"
    assert "resource_telemetry" in health_out
    assert health_out["database"]["experiments"] == 0

    # 2. scrape seed_records
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = oasios_main.main(
            ["scrape", "--source", "seed_records", "--db-path", str(db_file)]
        )
    assert rc == 0
    scrape_out = json.loads(buf.getvalue())
    assert scrape_out["persisted_count"] >= 1

    # 3. analyze
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = oasios_main.main(["analyze", "--db-path", str(db_file)])
    assert rc == 0
    analyze_out = json.loads(buf.getvalue())
    assert isinstance(analyze_out, dict)
