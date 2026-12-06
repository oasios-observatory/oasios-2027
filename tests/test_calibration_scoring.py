"""Tests for Session 13: Claims calibration, proper scoring rules, baselines, and slicing."""

from __future__ import annotations

import math
from datetime import date, timedelta
from pathlib import Path

from database.database import Database
from database.repositories.claim_repository import ClaimRepository
from forecasting.scoring import (
    UNCERTAINTY_LABEL,
    brier_score,
    compute_reliability_table,
    log_score,
    plot_calibration_curve,
    score_claims,
    skill_score,
)


def _future_date(days: int = 30) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def test_known_examples_brier_and_log_scores() -> None:
    probs = [0.8, 0.2, 0.5]
    outcomes = [1, 0, 1]
    # Brier: ((0.8-1)^2 + (0.2-0)^2 + (0.5-1)^2) / 3 = (0.04 + 0.04 + 0.25) / 3 = 0.11
    bs = brier_score(probs, outcomes)
    assert abs(bs - 0.11) < 1e-9

    expected_ls = -(math.log(0.8) + math.log(0.8) + math.log(0.5)) / 3.0
    ls = log_score(probs, outcomes)
    assert abs(ls - expected_ls) < 1e-9

    # Skill score vs 50% baseline (Brier=0.25): 1 - 0.11/0.25 = 0.56
    ss = skill_score(bs, 0.25)
    assert ss is not None and abs(ss - 0.56) < 1e-9
    assert skill_score(bs, 0.0) is None

    # Negative tests
    for bad_probs, bad_outcomes in [
        ([], []),
        ([0.5], [1, 0]),
        ([-0.1], [1]),
        ([1.1], [0]),
        ([0.5], [2]),
    ]:
        try:
            brier_score(bad_probs, bad_outcomes)
            raise AssertionError("Expected ValueError")
        except ValueError:
            pass
        try:
            log_score(bad_probs, bad_outcomes)
            raise AssertionError("Expected ValueError")
        except ValueError:
            pass


def test_calibrated_vs_biased_synthetic_sets(tmp_path: Path) -> None:
    # Perfectly calibrated synthetic set across 5 bins (n=200)
    cal_probs: list[float] = []
    cal_outcomes: list[int] = []
    for p, total, pos in [
        (0.1, 40, 4),
        (0.3, 40, 12),
        (0.5, 40, 20),
        (0.7, 40, 28),
        (0.9, 40, 36),
    ]:
        cal_probs.extend([p] * total)
        cal_outcomes.extend([1] * pos + [0] * (total - pos))

    rel_cal = compute_reliability_table(
        cal_probs, cal_outcomes, num_bins=5, min_resolved=20
    )
    assert rel_cal["status"] == "ok"
    assert rel_cal["uncertainty_label"] == UNCERTAINTY_LABEL
    assert len(rel_cal["bins"]) == 5
    for b in rel_cal["bins"]:
        assert b["ci_low"] <= b["mean_predicted"] <= b["ci_high"]
        assert abs(b["observed_frequency"] - b["mean_predicted"]) < 1e-9

    plot_file = plot_calibration_curve(rel_cal, tmp_path / "cal_curve.png")
    assert plot_file is not None and plot_file.exists() and plot_file.stat().st_size > 0

    # Biased (overconfident) synthetic set: predicts 0.85, observed 0.40 (n=100)
    bias_probs = [0.85] * 100
    bias_outcomes = [1] * 40 + [0] * 60
    rel_bias = compute_reliability_table(
        bias_probs, bias_outcomes, num_bins=10, min_resolved=20
    )
    assert rel_bias["status"] == "ok"
    b = rel_bias["bins"][0]
    assert b["mean_predicted"] > b["ci_high"]  # clear overconfidence bias


def test_fewer_than_minimum_claims_returns_insufficient_data(tmp_path: Path) -> None:
    rel = compute_reliability_table([0.7, 0.3], [1, 0], min_resolved=20)
    assert rel["status"] == "insufficient_data"
    assert "insufficient data" in rel["message"]
    assert rel["bins"] == []
    assert plot_calibration_curve(rel, tmp_path / "refused.png") is None


def test_llm_claims_scored_separately_from_human_and_external() -> None:
    db = Database(":memory:")
    db.initialize()
    try:
        repo = ClaimRepository(db)

        # 1. LLM-assessed claim (high Brier error: p=0.9, did_not_occur -> BS=0.81)
        c_llm = repo.create_claim(
            title="LLM-assessed compute milestone",
            indicator="FLOPs frontier",
            threshold_value=1e26,
            threshold_unit="FLOPs",
            threshold_direction=">=",
            resolution_date=_future_date(20),
            resolution_source="https://epochai.org/data",
            predicted_outcome="occurred",
            predicted_probability=0.9,
            baseline_method="base_rate",
            baseline_value=0.5,
            assessed_by="llm",
            model_digest="sha256:gemma3_4b_pinned",
            prompt_hash="hash_prompt_01",
            archetype="Accelerated Singularity",
        )
        repo.resolve_claim(
            claim_id=c_llm["id"],
            outcome="did_not_occur",
            source_url="https://epochai.org/data",
            recorded_by="Mike",
        )

        # 2. Human-expert claim (low Brier error: p=0.8, occurred -> BS=0.04)
        c_hum = repo.create_claim(
            title="Human-expert EU AI Act milestone",
            indicator="EU AI Act guidance count",
            threshold_value=1,
            threshold_unit="documents",
            threshold_direction=">=",
            resolution_date=_future_date(45),
            resolution_source="https://digital-strategy.ec.europa.eu/",
            predicted_outcome="occurred",
            predicted_probability=0.8,
            baseline_method="last_value",
            baseline_value=0.5,
            assessed_by="human_expert",
            archetype="Coordinated Governance",
        )
        repo.resolve_claim(
            claim_id=c_hum["id"],
            outcome="occurred",
            source_url="https://digital-strategy.ec.europa.eu/",
            recorded_by="Mike",
        )

        # 3. External claim (p=0.2, did_not_occur -> BS=0.04)
        c_ext = repo.create_claim(
            title="External Metaculus benchmark claim",
            indicator="SWE-bench Verified top score",
            threshold_value=80.0,
            threshold_unit="percent",
            threshold_direction=">=",
            resolution_date=_future_date(120),
            resolution_source="https://www.swebench.com/",
            predicted_outcome="did_not_occur",
            predicted_probability=0.2,
            baseline_method="naive_extrapolation",
            baseline_value=0.3,
            assessed_by="external_forecast",
            archetype="Accelerated Singularity",
        )
        repo.resolve_claim(
            claim_id=c_ext["id"],
            outcome="did_not_occur",
            source_url="https://www.swebench.com/",
            recorded_by="Mike",
        )

        scored = score_claims(repo.list_claims(status="all"), min_resolved_for_curve=20)
        assert scored["llm_assessed"]["n"] == 1
        assert abs(scored["llm_assessed"]["brier_score"] - 0.81) < 1e-6
        assert scored["human_and_external"]["n"] == 2
        assert abs(scored["human_and_external"]["brier_score"] - 0.04) < 1e-6

        assert scored["slices"]["assessed_by"]["llm"]["n"] == 1
        assert scored["slices"]["assessed_by"]["human_expert"]["n"] == 1
        assert scored["slices"]["assessed_by"]["external_forecast"]["n"] == 1
        assert scored["slices"]["time_horizon"]["<30d"]["n"] == 1
        assert scored["slices"]["time_horizon"]["30-90d"]["n"] == 1
        assert scored["slices"]["time_horizon"][">90d"]["n"] == 1
        assert scored["slices"]["archetype"]["Accelerated Singularity"]["n"] == 2
        assert scored["slices"]["archetype"]["Coordinated Governance"]["n"] == 1
        assert scored["reliability"]["status"] == "insufficient_data"
        assert scored["small_n_warning"] is not None
    finally:
        db.close()


def test_exclusions_corrections_and_hit_only_claims() -> None:
    db = Database(":memory:")
    db.initialize()
    try:
        repo = ClaimRepository(db)

        # Unresolved claim (excluded)
        repo.create_claim(
            title="Open unresolved claim",
            indicator="arXiv cs.AI papers",
            threshold_value=5000,
            threshold_unit="papers",
            threshold_direction=">=",
            resolution_date=_future_date(30),
            resolution_source="https://arxiv.org/list/cs.AI/recent",
            predicted_outcome="occurred",
            predicted_probability=0.6,
            baseline_method="naive_extrapolation",
        )

        # Ambiguous claim (excluded from Brier/log)
        c_amb = repo.create_claim(
            title="Ambiguous resolution claim",
            indicator="Model release count",
            threshold_value=3,
            threshold_unit="models",
            threshold_direction=">=",
            resolution_date=_future_date(30),
            resolution_source="https://huggingface.co/",
            predicted_outcome="occurred",
            predicted_probability=0.7,
            baseline_method="base_rate",
        )
        repo.resolve_claim(
            claim_id=c_amb["id"],
            outcome="ambiguous",
            source_url="https://huggingface.co/",
            recorded_by="Mike",
        )

        # Corrected claim: initially did_not_occur, then corrected to occurred
        c_corr = repo.create_claim(
            title="Corrected resolution claim",
            indicator="NIST AI RMF profile",
            threshold_value=1,
            threshold_unit="publication",
            threshold_direction=">=",
            resolution_date=_future_date(30),
            resolution_source="https://www.nist.gov/itl/ai-risk-management-framework",
            predicted_outcome="occurred",
            predicted_probability=0.9,
            baseline_method="base_rate",
        )
        r1 = repo.resolve_claim(
            claim_id=c_corr["id"],
            outcome="did_not_occur",
            source_url="https://www.nist.gov/",
            recorded_by="Mike",
        )
        repo.resolve_claim(
            claim_id=c_corr["id"],
            outcome="occurred",
            source_url="https://www.nist.gov/",
            recorded_by="Mike",
            supersedes_id=r1["id"],
            notes="Published on addendum page",
        )

        # Claim without probability -> hit/miss only
        c_noprob = repo.create_claim(
            title="No probability hit-only claim",
            indicator="GPQA Diamond open-weight score",
            threshold_value=65.0,
            threshold_unit="percent",
            threshold_direction=">=",
            resolution_date=_future_date(30),
            resolution_source="https://huggingface.co/",
            predicted_outcome="occurred",
            predicted_probability=None,
            baseline_method="last_value",
        )
        repo.resolve_claim(
            claim_id=c_noprob["id"],
            outcome="occurred",
            source_url="https://huggingface.co/",
            recorded_by="Mike",
        )

        scored = score_claims(repo.list_claims(status="all"), min_resolved_for_curve=20)
        assert scored["total_claims"] == 4
        assert scored["excluded_unresolved"] == 1
        assert scored["excluded_non_binary"] == 1
        assert scored["n_resolved_probabilistic"] == 1
        # Latest resolution for c_corr is occurred (y=1) with p=0.9 -> BS=0.01
        assert abs(scored["overall"]["brier_score"] - 0.01) < 1e-6
        assert len(scored["correction_histories"]) == 1
        assert scored["correction_histories"][0]["resolution_count"] == 2
        assert scored["correction_histories"][0]["latest_outcome"] == "occurred"

        assert scored["n_resolved_hit_only"] == 1
        assert scored["hit_only"]["hits"] == 1
        assert scored["hit_only"]["misses"] == 0
        assert scored["hit_only"]["hit_rate"] == 1.0
    finally:
        db.close()
