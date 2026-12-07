"""Tests for Session 20 Part A: Read-only Multi-ASI narrative audit and label evaluation."""

from __future__ import annotations

import csv
import re
from pathlib import Path

from tools.audit_multi_asi import classify_narrative_multi_asi, run_multi_asi_audit
from tools.evaluate_multi_asi_audit import evaluate_multi_asi_labels


def test_rule_classification_single_multiple_unclear_contradictory() -> None:
    assert (
        classify_narrative_multi_asi(
            "A single superintelligence achieved unipolar dominance."
        )["label"]
        == "single"
    )
    assert (
        classify_narrative_multi_asi(
            "The two systems engaged in multipolar competition across borders."
        )["label"]
        == "multiple"
    )
    assert (
        classify_narrative_multi_asi(
            "Economic productivity shifted gradually over a decade."
        )["label"]
        == "unclear"
    )
    assert (
        classify_narrative_multi_asi(
            "The world remained multi-polar, unipolar control emerged simultaneously."
        )["label"]
        == "contradictory"
    )


def test_audit_writes_40_row_sample_with_empty_human_label(tmp_path: Path) -> None:
    sample_csv = tmp_path / "sample.csv"
    res = run_multi_asi_audit(
        Path("data/oasios.db"),
        sample_csv_path=sample_csv,
        sample_size=40,
        seed=42,
    )
    assert res["total_active_scenarios"] >= 40
    assert sample_csv.exists()
    with sample_csv.open("r", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 40
    assert all(r["human_label"] == "" for r in rows)


def test_evaluate_multi_asi_labels_precision_and_recall(tmp_path: Path) -> None:
    csv_path = tmp_path / "labeled.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(
            fh,
            fieldnames=[
                "scenario_id",
                "title",
                "summary",
                "rule_label",
                "matched_rules",
                "human_label",
            ],
        )
        w.writeheader()
        w.writerow(
            {
                "scenario_id": "1",
                "title": "A",
                "summary": "A",
                "rule_label": "single",
                "matched_rules": "",
                "human_label": "single",
            }
        )
        w.writerow(
            {
                "scenario_id": "2",
                "title": "B",
                "summary": "B",
                "rule_label": "multiple",
                "matched_rules": "",
                "human_label": "multiple",
            }
        )
        w.writerow(
            {
                "scenario_id": "3",
                "title": "C",
                "summary": "C",
                "rule_label": "single",
                "matched_rules": "",
                "human_label": "multiple",
            }
        )

    ev = evaluate_multi_asi_labels(csv_path)
    assert ev["labeled_count"] == 3
    assert ev["per_class"]["single"]["precision"] == 0.5
    assert ev["per_class"]["single"]["recall"] == 1.0
    assert ev["per_class"]["multiple"]["precision"] == 1.0
    assert ev["per_class"]["multiple"]["recall"] == 0.5


def test_no_banned_terms_in_part_a_tools() -> None:
    banned = re.compile(r"\b(forecast\w*|predict\w*|validated)\b", re.IGNORECASE)
    for cf in ("tools/audit_multi_asi.py", "tools/evaluate_multi_asi_audit.py"):
        assert not banned.search(Path(cf).read_text(encoding="utf-8")), cf
