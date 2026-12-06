"""Tests for Session 10: review triggers, digest-pinned refresh, cost guards, and release comparison."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from analysis.pdf_report import generate_pdf_report
from analysis.release_refresh import (
    UNCERTAINTY_LABEL,
    RefreshConfigError,
    compare_releases,
    run_scheduled_refresh,
)
from database.database import Database
from database.repositories.signal_repository import SignalRepository
from database.repositories.trigger_repository import (
    TriggerRepository,
    TriggerValidationError,
)
from interface import open_services
from main import main as cli_main
from signal_intelligence.connectors.source_registry import SourceRegistry


def _make_temp_db(tmp_path: Path) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "session10_test.db"
    db = Database(db_path)
    db.migrate()
    SourceRegistry().sync_to_database(db)
    db.close()
    return db_path


def _write_refresh_cfg(
    path: Path,
    *,
    digest: str = "sha256:abc123pinned",
    matrix: str | None = None,
    spec_count: int = 3,
) -> Path:
    cfg = {
        "cadence": "monthly",
        "model_name": "Gemma3:4b",
        "model_digest": digest,
        "prompt_version": "v1.0",
        "influence_model_version": "influence-v1.0",
        "consistency_matrix_version": matrix,
        "max_scenarios_per_release": 10,
        "max_scenarios_per_month": 20,
        "methods": {
            "speculative": {
                "count": spec_count,
                "seeds": [2000 + i for i in range(spec_count)],
            },
            "evidence_based": {"count": 2, "seeds": [3000, 3001]},
        },
    }
    path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return path


def test_trigger_does_not_start_generation_and_refuses_insufficient_or_below_mdc(
    tmp_path: Path,
) -> None:
    db_path = _make_temp_db(tmp_path)
    db = Database(db_path)
    repo = TriggerRepository(db)

    # Refuses insufficient, below_mdc, or non-surviving trends
    assert (
        repo.create_trigger_from_trend(
            {"id": "t1", "adequacy_status": "insufficient", "survives_correction": True}
        )
        is None
    )
    assert (
        repo.create_trigger_from_trend(
            {
                "id": "t2",
                "status_label": "insufficient_data",
                "survives_correction": True,
            }
        )
        is None
    )
    assert (
        repo.create_trigger_from_trend(
            {
                "id": "t3",
                "adequacy_status": "adequate",
                "below_mdc": True,
                "survives_correction": True,
            }
        )
        is None
    )
    assert (
        repo.create_trigger_from_trend(
            {
                "id": "t4",
                "adequacy_status": "adequate",
                "below_mdc": False,
                "survives_correction": False,
            }
        )
        is None
    )

    # Surviving adequate trend above MDC creates open trigger without starting any experiment
    tr = repo.create_trigger_from_trend(
        {
            "id": "t_ok",
            "series_id": "ind_x",
            "adequacy_status": "adequate",
            "mdc_value": 1.0,
            "below_mdc": False,
            "survives_correction": True,
            "statistic": 2.5,
            "p_value_adjusted": 0.01,
            "interval_low": 1.5,
            "interval_high": 3.5,
        }
    )
    assert tr is not None
    assert tr["status"] == "open"
    assert db.fetchone("SELECT COUNT(*) AS c FROM experiments")["c"] == 0

    # Signpost triggers: ignore insufficient_data and unchanged status
    sp = {"id": "sp1", "signpost_key": "k1", "archetype_id": "archetype_1"}
    assert (
        repo.create_trigger_from_signpost(
            sp,
            None,
            {
                "id": "s1",
                "status": "insufficient_data",
                "adequacy_status": "insufficient",
            },
        )
        is None
    )
    assert (
        repo.create_trigger_from_signpost(
            sp,
            {"status": "triggered"},
            {"id": "s2", "status": "triggered", "adequacy_status": "adequate"},
        )
        is None
    )
    sp_tr = repo.create_trigger_from_signpost(
        sp,
        {"status": "not_triggered"},
        {
            "id": "s3",
            "status": "triggered",
            "adequacy_status": "adequate",
            "evidence_value": 12.0,
        },
    )
    assert sp_tr is not None and sp_tr["status"] == "open"

    # Human reviewer required to decide trigger
    bad_rev = False
    try:
        repo.decide_trigger(tr["id"], decision="accepted", reviewer="auto", note="nope")
    except TriggerValidationError:
        bad_rev = True
    assert bad_rev

    decided = repo.decide_trigger(
        tr["id"], decision="accepted", reviewer="mike", note="Schedule review"
    )
    assert decided["status"] == "accepted"
    assert decided["reviewer"] == "mike"
    db.close()


def test_refresh_refuses_unpinned_model_and_enforces_cost_guard(tmp_path: Path) -> None:
    db_path = _make_temp_db(tmp_path)
    ctx = open_services(db_path=str(db_path), with_ollama=False)
    try:
        snap = ctx.snapshots.create_snapshot(
            label="s10-snap", snapshots_dir=tmp_path / "snaps"
        )
        cfg_unpinned = _write_refresh_cfg(tmp_path / "unpinned.yaml", digest="latest")
        refused_unpinned = False
        try:
            run_scheduled_refresh(
                ctx, snapshot_id=snap["id"], config_path=cfg_unpinned, dry_run=True
            )
        except RefreshConfigError:
            refused_unpinned = True
        assert refused_unpinned

        cfg_over = _write_refresh_cfg(
            tmp_path / "over_budget.yaml", digest="sha256:pinned123", spec_count=12
        )
        refused_budget = False
        try:
            run_scheduled_refresh(
                ctx, snapshot_id=snap["id"], config_path=cfg_over, dry_run=True
            )
        except RefreshConfigError:
            refused_budget = True
        assert refused_budget
    finally:
        ctx.close()


def test_refresh_reproduces_identical_parameter_sets_and_release_comparison(
    tmp_path: Path,
) -> None:
    db_path = _make_temp_db(tmp_path)
    db = Database(db_path)
    SignalRepository(db).create(
        title="Reviewed Signal 1",
        description="desc",
        source_name="arxiv",
        source_url="https://arxiv.org/abs/1",
        signal_type="research",
        classification="alignment_safety",
        relevance_score=0.85,
        classification_confidence=0.9,
        review_status_at_collection="reviewed",
    )
    db.close()

    ctx = open_services(db_path=str(db_path), with_ollama=False)
    try:
        snap = ctx.snapshots.create_snapshot(
            label="rel-snap", snapshots_dir=tmp_path / "snaps"
        )
        cfg1 = _write_refresh_cfg(
            tmp_path / "r1.yaml",
            digest="sha256:pinned_gemma3_4b_v1",
            matrix=None,
            spec_count=2,
        )

        dry = run_scheduled_refresh(
            ctx, snapshot_id=snap["id"], config_path=cfg1, dry_run=True
        )
        assert dry["dry_run"] is True
        assert dry["total_planned_scenarios"] == 4

        rel1 = run_scheduled_refresh(
            ctx, snapshot_id=snap["id"], config_path=cfg1, dry_run=False
        )
        rel2 = run_scheduled_refresh(
            ctx, snapshot_id=snap["id"], config_path=cfg1, dry_run=False
        )
        ps1 = [p["parameters"] for p in rel1["release"]["parameter_sets"]]
        ps2 = [p["parameters"] for p in rel2["release"]["parameter_sets"]]
        assert ps1 == ps2

        # Third release with changed consistency matrix & digest -> flagged in comparison
        cfg_changed = _write_refresh_cfg(
            tmp_path / "r3.yaml",
            digest="sha256:pinned_gemma3_4b_v2",
            matrix="config/consistency_matrix.yaml",
            spec_count=2,
        )
        rel3 = run_scheduled_refresh(
            ctx, snapshot_id=snap["id"], config_path=cfg_changed, dry_run=False
        )
        comp = compare_releases(
            ctx, rel1["release_id"], rel3["release_id"], n_bootstrap=20, seed=42
        )
        assert comp["settings_changed"] is True
        assert "cannot be attributed to the world" in comp["attribution_warning"]
        assert comp["uncertainty"]["label"] == UNCERTAINTY_LABEL
        assert len(comp["uncertainty"]["corpus_resampling_95ci"]) == 2
        assert len(comp["uncertainty"]["influence_strength_sweep_range"]) == 2
        assert len(comp["uncertainty"]["model_seed_sampling_95ci"]) == 2
    finally:
        ctx.close()


def test_migration_014_cli_dry_run_and_pdf_releases_section(
    tmp_path: Path, capsys
) -> None:
    real_db = Path("data/oasios.db")
    if not real_db.exists():
        return
    tmp_path.mkdir(parents=True, exist_ok=True)
    copy_db = tmp_path / "oasios_copy_014.db"
    shutil.copy2(real_db, copy_db)

    ctx = open_services(db_path=str(copy_db), with_ollama=False)
    try:
        snap = ctx.snapshots.create_snapshot(
            label="cli-s10", snapshots_dir=tmp_path / "snaps"
        )
        cfg = _write_refresh_cfg(
            tmp_path / "cli_r.yaml", digest="sha256:pinned_cli", spec_count=2
        )
    finally:
        ctx.close()

    rc_dry = cli_main(
        [
            "refresh",
            "--snapshot",
            snap["id"],
            "--config",
            str(cfg),
            "--dry-run",
            "--db-path",
            str(copy_db),
        ]
    )
    assert rc_dry == 0
    dry_out = json.loads(capsys.readouterr().out)
    assert dry_out["dry_run"] is True

    rc_trig = cli_main(["triggers", "list", "--db-path", str(copy_db)])
    assert rc_trig == 0
    capsys.readouterr()

    pdf_out = tmp_path / "releases_report.pdf"
    generate_pdf_report(
        pdf_out, db_path=copy_db, sections=["releases"], allow_dirty=True
    )
    assert pdf_out.exists() and pdf_out.stat().st_size > 0
