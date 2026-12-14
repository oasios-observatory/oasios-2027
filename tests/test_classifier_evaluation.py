"""Tests for Task 4: Classifier evaluation report and accuracy precision gate."""

from __future__ import annotations

import json
from pathlib import Path

from tools.evaluate_classifier import (
    DEFAULT_BASELINE_PATH,
    DEFAULT_SAMPLE_PATH,
    check_baseline,
    evaluate_classifier,
    evaluate_predictions,
)


def test_evaluate_classifier_writes_report_and_refuses_low_support(
    tmp_path: Path,
) -> None:
    report_path = tmp_path / "classifier_evaluation.json"
    evaluate_classifier(DEFAULT_SAMPLE_PATH, output_path=report_path)

    assert report_path.exists()
    written = json.loads(report_path.read_text(encoding="utf-8"))
    assert written["sample_size"] == 55
    assert 0.0 <= written["unclassified_share"] <= 1.0
    assert 0.0 <= written["overall_accuracy"] <= 1.0

    for cat, stats in written["per_category"].items():
        if stats["support"] < 5:
            assert (
                stats["precision"] is None
            ), f"{cat} has n={stats['support']} < 5 but reported precision"
            assert (
                stats["recall"] is None
            ), f"{cat} has n={stats['support']} < 5 but reported recall"
            assert stats["status"] == "refused_low_support"
        else:
            assert stats["precision"] is not None
            assert stats["recall"] is not None
            assert stats["status"] == "reported"


def test_evaluate_predictions_min_support_boundary() -> None:
    pairs = [("alignment_and_safety", "alignment_and_safety")] * 4 + [
        ("capability_scaling", "capability_scaling")
    ] * 5
    res = evaluate_predictions(pairs, min_support=5)
    assert res["sample_size"] == 9
    assert res["per_category"]["alignment_and_safety"]["precision"] is None
    assert res["per_category"]["alignment_and_safety"]["recall"] is None
    assert (
        res["per_category"]["alignment_and_safety"]["status"] == "refused_low_support"
    )
    assert res["per_category"]["capability_scaling"]["precision"] == 1.0
    assert res["per_category"]["capability_scaling"]["recall"] == 1.0
    assert res["per_category"]["capability_scaling"]["status"] == "reported"


def test_classifier_accuracy_meets_stored_baseline(tmp_path: Path) -> None:
    report = evaluate_classifier(
        DEFAULT_SAMPLE_PATH, output_path=tmp_path / "eval.json"
    )
    ok, msg = check_baseline(report, DEFAULT_BASELINE_PATH)
    assert ok, f"Classifier accuracy dropped below baseline gate: {msg}"

    # Verify gate fails when accuracy drops beyond tolerance
    degraded = dict(report, overall_accuracy=0.10)
    ok_bad, _ = check_baseline(degraded, DEFAULT_BASELINE_PATH)
    assert not ok_bad
