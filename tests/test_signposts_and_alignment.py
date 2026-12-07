"""Tests for Session 9: signposts, draft gating, interval uncertainty, discriminating power, and indicator alignment."""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from analysis.pdf_report import generate_pdf_report
from analysis.signpost_evaluator import (
    ALIGNMENT_DISCLAIMER,
    evaluate_all_signposts,
)
from database.database import Database
from database.repositories.claim_repository import ClaimRepository
from database.repositories.hypothesis_repository import HypothesisRepository
from database.repositories.indicator_repository import IndicatorRepository
from database.repositories.signal_repository import SignalRepository
from database.repositories.signpost_repository import (
    SignpostImmutabilityError,
    SignpostRepository,
)
from database.repositories.trend_repository import TrendRepository
from main import main as cli_main
from signal_intelligence.connectors.source_registry import SourceRegistry


def _make_temp_db(tmp_path: Path) -> Database:
    tmp_path.mkdir(parents=True, exist_ok=True)
    db = Database(tmp_path / "signposts_test.db")
    db.migrate()
    SourceRegistry().sync_to_database(db)
    return db


def _make_active_hypothesis(
    hyp_repo: HypothesisRepository, key: str = "sp_hyp_1"
) -> dict:
    return hyp_repo.create_hypothesis(
        hypothesis_key=key,
        title="Indicator bears on archetype",
        cause_type="indicator",
        cause_ref="ind_1",
        effect_type="event",
        effect_ref="archetype_1",
        direction="increases",
        evidence_basis="literature",
        author="mike",
        status="active",
        mechanism="Observable indicator shifts structural regime.",
        rationale="Documented in prior governance analysis.",
    )


def _seed_adequate_indicator(
    ind_repo: IndicatorRepository,
    ind_id: str,
    values: list[float],
    *,
    noise_level: float = 0.2,
    adequacy_status: str = "adequate",
) -> None:
    ind_repo.register_indicator(
        indicator_id=ind_id,
        name=ind_id,
        definition=f"Synthetic {ind_id}",
        unit="units",
        source_id="arxiv",
        update_frequency="monthly",
        expected_next_update="2027-01-15",
        direction_note="Higher is larger.",
        licence_note="test",
    )
    start = date(2024, 1, 15)
    for i, v in enumerate(values):
        dt = start + timedelta(days=i * 30)
        ind_repo.append_observation(
            indicator_id=ind_id,
            observed_at=dt.isoformat(),
            period_start=dt.replace(day=1).isoformat(),
            period_end=dt.isoformat(),
            value=float(v),
            source_url="https://arxiv.org/",
        )
    ind_repo.record_adequacy_evaluation(
        {
            "indicator_id": ind_id,
            "n_observations": len(values),
            "n_realtime": len(values),
            "n_backfilled": 0,
            "history_days": len(values) * 30,
            "expected_interval_days": 30.4,
            "missing_rate": 0.0,
            "revision_rate": 0.0,
            "noise_level": noise_level,
            "mdc_value": 1.0,
            "mdc_unit": "units",
            "mdc_method": "theil_sen_mann_kendall",
            "mdc_alpha": 0.05,
            "mdc_power": 0.80,
            "mdc_runs": 2000,
            "mdc_seed": 42,
            "adequacy_status": adequacy_status,
            "reasons": ["test"],
            "thresholds": {},
        }
    )


def test_signpost_without_definer_or_active_hypothesis_is_draft_and_skipped(
    tmp_path: Path,
) -> None:
    db = _make_temp_db(tmp_path)
    hyp_repo = HypothesisRepository(db)
    sp_repo = SignpostRepository(db)
    ind_repo = IndicatorRepository(db)
    trend_repo = TrendRepository(db)

    active_h = _make_active_hypothesis(hyp_repo, "h_act")
    proposed_h = hyp_repo.create_hypothesis(
        hypothesis_key="h_prop",
        title="Proposed only",
        cause_type="indicator",
        cause_ref="ind_1",
        effect_type="event",
        effect_ref="archetype_1",
        direction="increases",
        evidence_basis="assumption",
        author="unreviewed_import",
        status="proposed",
    )

    # No definer -> draft
    sp1 = sp_repo.create_signpost(
        signpost_key="sp_no_definer",
        archetype_id="archetype_1",
        indicator_id="ind_1",
        direction="supports",
        threshold_operator=">=",
        threshold_value=5.0,
        rationale="Valid rationale text.",
        hypothesis_id=active_h["id"],
        defined_by="",
    )
    assert sp1["status"] == "draft"

    # Proposed (not active) hypothesis -> draft
    sp2 = sp_repo.create_signpost(
        signpost_key="sp_prop_hyp",
        archetype_id="archetype_1",
        indicator_id="ind_1",
        direction="supports",
        threshold_operator=">=",
        threshold_value=5.0,
        rationale="Valid rationale text.",
        hypothesis_id=proposed_h["id"],
        defined_by="mike",
    )
    assert sp2["status"] == "draft"

    ev = evaluate_all_signposts(
        signpost_repository=sp_repo,
        indicator_repository=ind_repo,
        trend_repository=trend_repo,
    )
    assert ev["evaluated_count"] == 0
    db.close()


def test_insufficient_indicator_returns_insufficient_data_and_spanning_interval_gives_uncertain(
    tmp_path: Path,
) -> None:
    db = _make_temp_db(tmp_path)
    hyp_repo = HypothesisRepository(db)
    sp_repo = SignpostRepository(db)
    ind_repo = IndicatorRepository(db)
    trend_repo = TrendRepository(db)

    h = _make_active_hypothesis(hyp_repo, "h_eval")

    # Insufficient indicator
    _seed_adequate_indicator(
        ind_repo, "ind_insuff", [1.0, 2.0, 3.0], adequacy_status="insufficient"
    )
    sp_ins = sp_repo.create_signpost(
        signpost_key="sp_ins",
        archetype_id="archetype_0",
        indicator_id="ind_insuff",
        direction="supports",
        threshold_operator=">=",
        threshold_value=2.0,
        rationale="Checks insufficient data handling.",
        hypothesis_id=h["id"],
        defined_by="mike",
        all_archetypes=["archetype_0", "archetype_1"],
    )

    # Adequate indicator with latest=10.0, noise=2.0 -> 95% interval [6.08, 13.92]
    _seed_adequate_indicator(
        ind_repo, "ind_noisy", [10.0] * 22, noise_level=2.0, adequacy_status="adequate"
    )
    sp_unc = sp_repo.create_signpost(
        signpost_key="sp_unc",
        archetype_id="archetype_1",
        indicator_id="ind_noisy",
        direction="supports",
        threshold_operator=">=",
        threshold_value=11.0,  # Inside [6.08, 13.92] -> uncertain!
        rationale="Checks interval spanning threshold.",
        hypothesis_id=h["id"],
        defined_by="mike",
        all_archetypes=["archetype_0", "archetype_1"],
    )
    sp_trig = sp_repo.create_signpost(
        signpost_key="sp_trig",
        archetype_id="archetype_1",
        indicator_id="ind_noisy",
        direction="supports",
        threshold_operator=">=",
        threshold_value=5.0,  # Entirely below 6.08 -> triggered!
        rationale="Checks interval entirely beyond threshold.",
        hypothesis_id=h["id"],
        defined_by="mike",
        all_archetypes=["archetype_0", "archetype_1"],
    )

    evaluate_all_signposts(
        signpost_repository=sp_repo,
        indicator_repository=ind_repo,
        trend_repository=trend_repo,
    )
    assert sp_repo.get_latest_status(sp_ins["id"])["status"] == "insufficient_data"
    assert sp_repo.get_latest_status(sp_unc["id"])["status"] == "uncertain"
    assert sp_repo.get_latest_status(sp_trig["id"])["status"] == "triggered"
    db.close()


def test_non_discriminating_excluded_and_two_archetypes_aligned_without_normalization(
    tmp_path: Path,
) -> None:
    db = _make_temp_db(tmp_path)
    hyp_repo = HypothesisRepository(db)
    sp_repo = SignpostRepository(db)
    ind_repo = IndicatorRepository(db)
    trend_repo = TrendRepository(db)
    claim_repo = ClaimRepository(db)

    h = _make_active_hypothesis(hyp_repo, "h_disc")
    claim = claim_repo.create_claim(
        title="Compute cluster capacity >= 100k H100 eq",
        indicator="ind_disc",
        threshold_value=10.0,
        threshold_unit="units",
        threshold_direction=">=",
        resolution_date=(date.today() + timedelta(days=90)).isoformat(),
        resolution_source="https://arxiv.org/",
        predicted_outcome="occurred",
        baseline_method="last_value",
        assessed_by="human_expert",
        created_by="mike",
    )
    _seed_adequate_indicator(
        ind_repo, "ind_disc", [20.0] * 22, noise_level=0.1, adequacy_status="adequate"
    )

    # Non-discriminating signpost: same key supports BOTH archetypes
    for arch in ("archetype_0", "archetype_1"):
        sp_repo.create_signpost(
            signpost_key="sp_supports_all",
            archetype_id=arch,
            indicator_id="ind_disc",
            direction="supports",
            threshold_operator=">=",
            threshold_value=10.0,
            rationale="Supports every archetype.",
            hypothesis_id=h["id"],
            defined_by="mike",
            all_archetypes=["archetype_0", "archetype_1"],
        )

    # Discriminating signposts (distinct keys supporting archetype_0 and archetype_1 separately)
    sp_repo.create_signpost(
        signpost_key="sp_arch0_only",
        archetype_id="archetype_0",
        indicator_id="ind_disc",
        direction="supports",
        threshold_operator=">=",
        threshold_value=10.0,
        rationale="Specific to archetype_0.",
        hypothesis_id=h["id"],
        claim_id=claim["id"],
        defined_by="mike",
        all_archetypes=["archetype_0", "archetype_1"],
    )
    sp_repo.create_signpost(
        signpost_key="sp_arch1_only",
        archetype_id="archetype_1",
        indicator_id="ind_disc",
        direction="supports",
        threshold_operator=">=",
        threshold_value=10.0,
        rationale="Specific to archetype_1.",
        hypothesis_id=h["id"],
        defined_by="mike",
        all_archetypes=["archetype_0", "archetype_1"],
    )

    res = evaluate_all_signposts(
        signpost_repository=sp_repo,
        indicator_repository=ind_repo,
        trend_repository=trend_repo,
    )
    align = res["alignment"]
    assert align["disclaimer"] == ALIGNMENT_DISCLAIMER
    assert len(align["non_discriminating_signposts"]) == 2

    by_arch = {a["archetype_id"]: a for a in align["archetypes"]}
    assert by_arch["archetype_0"]["aligned"] is True
    assert by_arch["archetype_1"]["aligned"] is True
    assert by_arch["archetype_0"]["supporting_triggered"] == 1
    assert by_arch["archetype_1"]["supporting_triggered"] == 1
    db.close()


def test_signal_share_classification_confidence_and_no_llm_or_probability_words(
    tmp_path: Path,
) -> None:
    db = _make_temp_db(tmp_path)
    hyp_repo = HypothesisRepository(db)
    sp_repo = SignpostRepository(db)
    ind_repo = IndicatorRepository(db)
    trend_repo = TrendRepository(db)
    sig_repo = SignalRepository(db)

    for i in range(10):
        sig_repo.create(
            title=f"Sig {i}",
            description="desc",
            source_name="arxiv",
            source_url=f"https://arxiv.org/abs/{i}",
            signal_type="research",
            classification="alignment_safety" if i < 7 else "compute_hardware",
            relevance_score=0.8,
            classification_confidence=0.85,
            review_status_at_collection="reviewed",
        )

    h = _make_active_hypothesis(hyp_repo, "h_sig")
    sp = sp_repo.create_signpost(
        signpost_key="sp_sig_share",
        archetype_id="archetype_1",
        indicator_id="signal_share:alignment_safety",
        direction="supports",
        threshold_operator=">=",
        threshold_value=0.3,
        rationale="Signal share of alignment safety.",
        hypothesis_id=h["id"],
        defined_by="mike",
    )
    evaluate_all_signposts(
        signpost_repository=sp_repo,
        indicator_repository=ind_repo,
        trend_repository=trend_repo,
        signal_repository=sig_repo,
    )
    latest = sp_repo.get_latest_status(sp["id"])
    assert latest["uncertainty_label"] == "conditional on the classifier"
    assert latest["interval_low"] is not None

    # No LLM calls and no probability/likelihood/forecast/predict/validated words
    banned = re.compile(
        r"\b(probability|likelihood|forecast\w*|predict\w*|validated|OllamaClient)\b",
        re.IGNORECASE,
    )
    for cf in (
        "analysis/signpost_evaluator.py",
        "interface/signposts_view.py",
        "database/repositories/signpost_repository.py",
        "config/signposts.yaml",
    ):
        for i, line in enumerate(Path(cf).read_text(encoding="utf-8").splitlines(), 1):
            if cf.endswith(".yaml") and line.lstrip().startswith("#"):
                continue
            assert not banned.search(line), f"Disallowed term in {cf}:{i}: {line}"
    db.close()


def test_migration_013_append_only_cli_and_monthly_pdf_report(
    tmp_path: Path, capsys
) -> None:
    real_db = Path("data/oasios.db")
    if not real_db.exists():
        return
    tmp_path.mkdir(parents=True, exist_ok=True)
    copy_db = tmp_path / "oasios_copy_013.db"
    shutil.copy2(real_db, copy_db)

    db = Database(copy_db)
    applied = db.migrate()
    assert (
        13 in applied
        or db.fetchone(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='signposts'"
        )
        is not None
    )

    hyp_repo = HypothesisRepository(db)
    sp_repo = SignpostRepository(db)
    ind_repo = IndicatorRepository(db)
    h = _make_active_hypothesis(hyp_repo, "h_pdf")
    _seed_adequate_indicator(
        ind_repo, "ind_pdf", [15.0] * 22, noise_level=0.1, adequacy_status="adequate"
    )
    sp = sp_repo.create_signpost(
        signpost_key="sp_pdf",
        archetype_id="archetype_0",
        indicator_id="ind_pdf",
        direction="supports",
        threshold_operator=">=",
        threshold_value=10.0,
        rationale="PDF monthly alignment check.",
        hypothesis_id=h["id"],
        defined_by="mike",
    )
    db.close()

    rc_eval = cli_main(["signposts", "evaluate", "--db-path", str(copy_db)])
    assert rc_eval == 0
    ev_out = json.loads(capsys.readouterr().out)
    assert ev_out["evaluated_count"] >= 1

    # Verify append-only on signpost_status
    db_chk = Database(copy_db)
    sp_chk = SignpostRepository(db_chk)
    st = sp_chk.get_latest_status(sp["id"])
    assert st is not None
    blocked = False
    try:
        sp_chk.update_status(st["id"], status="uncertain")
    except SignpostImmutabilityError:
        blocked = True
    assert blocked
    sql_blocked = False
    try:
        db_chk.execute("DELETE FROM signpost_status WHERE id = ?", (st["id"],))
    except Exception as exc:
        if "append-only" in str(exc).lower() or isinstance(exc, sqlite3.DatabaseError):
            sql_blocked = True
    assert sql_blocked
    db_chk.close()

    pdf_out = tmp_path / "monthly_signposts.pdf"
    generate_pdf_report(
        pdf_out, db_path=copy_db, sections=["signposts"], allow_dirty=True
    )
    assert pdf_out.exists() and pdf_out.stat().st_size > 0
