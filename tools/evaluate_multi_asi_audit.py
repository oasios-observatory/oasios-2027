"""Evaluate precision and recall of Multi-ASI audit rules against human_label CSV."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

LABELS = ("single", "multiple", "unclear", "contradictory")


def evaluate_multi_asi_labels(sample_csv_path: Path) -> dict[str, Any]:
    """Compute per-class and macro precision/recall against non-empty human_label rows."""
    if not sample_csv_path.exists():
        raise FileNotFoundError(f"Sample CSV not found: {sample_csv_path}")

    with sample_csv_path.open("r", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    labeled = [r for r in rows if str(r.get("human_label") or "").strip()]
    if not labeled:
        return {
            "sample_csv": str(sample_csv_path),
            "total_rows": len(rows),
            "labeled_count": 0,
            "message": "No human_label entries filled in yet; populate human_label and re-run.",
            "per_class": {},
            "accuracy": None,
        }

    per_class: dict[str, dict[str, Any]] = {}
    correct = 0
    for r in labeled:
        if (
            str(r.get("rule_label") or "").strip()
            == str(r.get("human_label") or "").strip()
        ):
            correct += 1

    for lbl in LABELS:
        tp = sum(
            1
            for r in labeled
            if r["rule_label"].strip() == lbl and r["human_label"].strip() == lbl
        )
        fp = sum(
            1
            for r in labeled
            if r["rule_label"].strip() == lbl and r["human_label"].strip() != lbl
        )
        fn = sum(
            1
            for r in labeled
            if r["rule_label"].strip() != lbl and r["human_label"].strip() == lbl
        )
        prec = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None
        rec = round(tp / (tp + fn), 4) if (tp + fn) > 0 else None
        per_class[lbl] = {
            "support": tp + fn,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": prec,
            "recall": rec,
        }

    return {
        "sample_csv": str(sample_csv_path),
        "total_rows": len(rows),
        "labeled_count": len(labeled),
        "accuracy": round(correct / len(labeled), 4),
        "per_class": per_class,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Evaluate Multi-ASI rule precision and recall against human labels."
    )
    parser.add_argument(
        "--sample",
        type=Path,
        default=Path("data/multi_asi_label_sample.csv"),
    )
    args = parser.parse_args(argv)
    print(json.dumps(evaluate_multi_asi_labels(args.sample), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
