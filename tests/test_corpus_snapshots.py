"""Tests for Session 3: corpus snapshots, hash verification, full-text stripping, and report reproducibility."""

from __future__ import annotations

import gzip
import json
import shutil
from pathlib import Path

import base64
import re
import zlib

from analysis.pdf_report import generate_pdf_report
from database.database import Database
from database.repositories.signal_repository import SignalRepository
from database.repositories.snapshot_repository import SnapshotRepository
from main import main as cli_main
from signal_intelligence.connectors.source_registry import SourceRegistry


def _make_temp_db(tmp_path: Path) -> Database:
    tmp_path.mkdir(parents=True, exist_ok=True)
    db = Database(tmp_path / "snapshots_test.db")
    db.migrate()
    SourceRegistry().sync_to_database(db)
    return db


def _extract_pdf_text(pdf_path: Path) -> str:
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(pdf_path))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except ImportError:
        pass
    data = pdf_path.read_bytes()
    chunks: list[str] = []
    for raw in re.findall(rb"stream[\r\n]+(.*?)endstream", data, flags=re.DOTALL):
        s = raw.strip(b"\r\n")
        if s.endswith(b"~>"):
            s = s[:-2].strip()
        dec = None
        try:
            dec = zlib.decompress(base64.a85decode(s, adobe=False))
        except Exception:
            try:
                dec = zlib.decompress(s)
            except Exception:
                pass
        if dec:
            for m in re.findall(rb"\(([^()\\]*(?:\\.[^()\\]*)*)\)", dec):
                chunks.append(m.decode("latin-1", errors="replace"))
    return "\n".join(chunks)


def test_snapshot_verify_passes_and_fails_after_one_byte_change(tmp_path: Path) -> None:
    db = _make_temp_db(tmp_path)
    sig_repo = SignalRepository(db)
    sig_repo.create(
        title="Open Compute Scaling Benchmark 2026",
        description="Public benchmark release",
        source_name="arxiv",
        source_url="https://arxiv.org/abs/2612.01000",
        signal_type="research",
        classification="compute_scaling",
        relevance_score=0.8,
        classification_confidence=0.9,
        review_status_at_collection="reviewed",
    )
    snap_repo = SnapshotRepository(db)
    snap = snap_repo.create_snapshot(
        label="baseline-test", snapshots_dir=tmp_path / "snaps"
    )

    ok = snap_repo.verify_snapshot(snap["id"])
    assert ok["valid"] is True

    # Flip one byte in the gzipped snapshot file
    fpath = Path(snap["file_path"])
    raw = bytearray(fpath.read_bytes())
    raw[-1] ^= 0x01
    fpath.write_bytes(bytes(raw))

    bad = snap_repo.verify_snapshot(snap["id"])
    assert bad["valid"] is False
    assert bad["actual_hash"] != bad["expected_hash"]
    db.close()


def test_no_full_text_stored_for_full_text_disallowed_sources(tmp_path: Path) -> None:
    db = _make_temp_db(tmp_path)
    sig_repo = SignalRepository(db)

    # arxiv has full_text_allowed = False in config/source_registry.json
    sig_repo.create(
        title="arXiv Restricted Full Text Test",
        description="Metadata summary only",
        source_name="arxiv",
        source_url="https://arxiv.org/abs/2612.02000",
        signal_type="research",
        classification="compute_scaling",
        relevance_score=0.7,
        classification_confidence=0.8,
        content="RESTRICTED_ARXIV_FULL_TEXT_DO_NOT_ARCHIVE",
        metadata={"full_text": "RESTRICTED_META_TEXT"},
        review_status_at_collection="reviewed",
    )
    # Register an explicit full_text_allowed=1 source in the temp DB so test is independent of local registry edits
    with db.transaction():
        db.execute(
            """
            INSERT OR REPLACE INTO source_registry (
                source_id, display_name, access_class, reviewed, metadata_allowed, full_text_allowed, rate_limit_seconds, notes
            ) VALUES ('open_fulltext_test', 'Open Fulltext Test', 'OPEN', 1, 1, 1, 1.0, 'unit test open fulltext')
            """
        )
    sig_repo.create(
        title="Open Full Text Allowed Test",
        description="Open text entry",
        source_name="open_fulltext_test",
        source_url="https://example.org/open",
        signal_type="research",
        classification="compute_scaling",
        relevance_score=0.7,
        classification_confidence=0.8,
        content="ALLOWED_OPEN_FULL_TEXT",
        review_status_at_collection="reviewed",
    )

    snap_repo = SnapshotRepository(db)
    snap = snap_repo.create_snapshot(
        label="fulltext-gate", snapshots_dir=tmp_path / "snaps"
    )
    payload = snap_repo.load_snapshot_payload(snap["id"])

    by_title = {s["title"]: s for s in payload["signals"]}
    assert by_title["arXiv Restricted Full Text Test"]["content"] is None
    assert "full_text" not in by_title["arXiv Restricted Full Text Test"]["metadata"]
    assert (
        by_title["Open Full Text Allowed Test"]["content"] == "ALLOWED_OPEN_FULL_TEXT"
    )

    # Also inspect raw gzipped JSONL bytes to confirm restricted string is absent
    with gzip.open(snap["file_path"], "rt", encoding="utf-8") as fh:
        raw_text = fh.read()
    assert "RESTRICTED_ARXIV_FULL_TEXT_DO_NOT_ARCHIVE" not in raw_text
    assert "RESTRICTED_META_TEXT" not in raw_text
    db.close()


def test_report_from_snapshot_reproducible_and_isolated_from_live_db_writes(
    tmp_path: Path,
) -> None:
    db = _make_temp_db(tmp_path)
    db_path = tmp_path / "snapshots_test.db"
    sig_repo = SignalRepository(db)
    sig_repo.create(
        title="Snapshot Baseline Signal Alpha",
        description="Initial corpus signal before snapshot",
        source_name="arxiv",
        source_url="https://arxiv.org/abs/2612.03001",
        signal_type="research",
        classification="compute_scaling",
        relevance_score=0.85,
        classification_confidence=0.9,
        review_status_at_collection="reviewed",
    )
    snap_repo = SnapshotRepository(db)
    snap = snap_repo.create_snapshot(
        label="repro-test", snapshots_dir=tmp_path / "snaps"
    )
    db.close()

    pdf1 = tmp_path / "report_1.pdf"
    generate_pdf_report(
        pdf1,
        db_path=db_path,
        sections=["dashboard", "signals"],
        reviewed_only=True,
        allow_dirty=True,
        snapshot_id=snap["id"],
    )
    text1 = _extract_pdf_text(pdf1)
    assert (
        snap["id"] in text1.replace("\n", "").replace(" ", "")
        or snap["id"][:8] in text1
    )
    assert snap["content_hash"][:16] in text1
    assert "n=1 signals in active scope" in text1.replace("\n", " ")

    # Add a brand-new reviewed signal to the live database AFTER the snapshot
    db2 = Database(db_path)
    SignalRepository(db2).create(
        title="POST_SNAPSHOT_LIVE_SIGNAL_SHOULD_NOT_APPEAR",
        description="Added after snapshot was frozen",
        source_name="arxiv",
        source_url="https://arxiv.org/abs/2612.03099",
        signal_type="research",
        classification="compute_scaling",
        relevance_score=0.95,
        classification_confidence=0.95,
        review_status_at_collection="reviewed",
    )
    db2.close()

    pdf2 = tmp_path / "report_2.pdf"
    generate_pdf_report(
        pdf2,
        db_path=db_path,
        sections=["dashboard", "signals"],
        reviewed_only=True,
        allow_dirty=True,
        snapshot_id=snap["id"],
    )
    text2 = _extract_pdf_text(pdf2)

    assert text1 == text2
    assert "n=2 signals in active scope" not in text2.replace("\n", " ")


def test_migration_008_runs_on_copy_of_real_db(tmp_path: Path) -> None:
    real_db = Path("data/oasios.db")
    if not real_db.exists():
        return
    tmp_path.mkdir(parents=True, exist_ok=True)
    copy_db = tmp_path / "oasios_copy_008.db"
    shutil.copy2(real_db, copy_db)

    db = Database(copy_db)
    applied = db.migrate()
    assert (
        8 in applied
        or db.fetchone(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='corpus_snapshots'"
        )
        is not None
    )
    cols = [r["name"] for r in db.fetchall("PRAGMA table_info(experiments)")]
    assert "snapshot_id" in cols
    assert (
        db.fetchone(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='report_runs'"
        )
        is not None
    )
    assert (
        db.fetchone(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='analysis_runs'"
        )
        is not None
    )
    db.close()


def test_cli_snapshot_create_list_verify_export_and_analyze(
    tmp_path: Path, capsys
) -> None:
    db = _make_temp_db(tmp_path)
    db_path = tmp_path / "snapshots_test.db"
    SignalRepository(db).create(
        title="CLI Snapshot Signal",
        description="Test signal",
        source_name="arxiv",
        source_url="https://arxiv.org/abs/2612.04000",
        signal_type="research",
        classification="compute_scaling",
        relevance_score=0.8,
        classification_confidence=0.8,
        review_status_at_collection="reviewed",
    )
    db.close()

    rc_create = cli_main(
        [
            "snapshot",
            "create",
            "--label",
            "cli-snap",
            "--out-dir",
            str(tmp_path / "snaps"),
            "--db-path",
            str(db_path),
        ]
    )
    assert rc_create == 0
    created = json.loads(capsys.readouterr().out)
    sid = created["id"]

    rc_list = cli_main(["snapshot", "list", "--db-path", str(db_path)])
    assert rc_list == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["count"] == 1

    rc_verify = cli_main(["snapshot", "verify", sid, "--db-path", str(db_path)])
    assert rc_verify == 0
    verified = json.loads(capsys.readouterr().out)
    assert verified["valid"] is True

    export_dest = tmp_path / "exported.jsonl"
    rc_export = cli_main(
        [
            "snapshot",
            "export",
            sid,
            "--output",
            str(export_dest),
            "--db-path",
            str(db_path),
        ]
    )
    assert rc_export == 0
    capsys.readouterr()
    assert export_dest.exists() and export_dest.stat().st_size > 0

    rc_analyze = cli_main(["analyze", "--snapshot", sid, "--db-path", str(db_path)])
    assert rc_analyze == 0
    ana = json.loads(capsys.readouterr().out)
    assert ana["snapshot_id"] == sid
