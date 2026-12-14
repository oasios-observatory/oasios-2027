"""Evaluate SignalClassifier precision, recall, accuracy, and unclassified share against a labeled sample."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config_manager import ConfigManager  # noqa: E402
from signal_intelligence.signal_classifier import SignalClassifier  # noqa: E402

DEFAULT_SAMPLE_PATH = ROOT / "data" / "classifier_labeled_sample.json"
DEFAULT_REPORT_PATH = ROOT / "reports" / "classifier_evaluation.json"
DEFAULT_BASELINE_PATH = ROOT / "config" / "classifier_baseline.json"
MIN_CATEGORY_SUPPORT = 5


def load_labeled_signals(sample_path: Path) -> list[dict[str, Any]]:
    """Load labeled signals from a JSON file containing a 'signals' list or a raw list."""
    raw = json.loads(sample_path.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        signals = raw.get("signals") or []
    elif isinstance(raw, list):
        signals = raw
    else:
        raise ValueError(f"Unexpected JSON structure in {sample_path}")
    return [dict(s) for s in signals if isinstance(s, dict)]


def evaluate_predictions(
    pairs: Sequence[tuple[str, str]],
    *,
    min_support: int = MIN_CATEGORY_SUPPORT,
) -> dict[str, Any]:
    """Compute overall accuracy, unclassified share, and per-category precision/recall.

    Categories with support n < min_support have precision, recall, and f1 set to None
    and status='refused_low_support'.
    """
    n = len(pairs)
    if n == 0:
        raise ValueError("Cannot evaluate classifier on an empty sample (n=0).")

    correct = sum(1 for expected, predicted in pairs if expected == predicted)
    unclassified_count = sum(
        1 for _expected, predicted in pairs if predicted == "unclassified"
    )

    true_counts: Counter[str] = Counter(expected for expected, _ in pairs)
    pred_counts: Counter[str] = Counter(predicted for _, predicted in pairs)
    tp_counts: Counter[str] = Counter(
        expected for expected, predicted in pairs if expected == predicted
    )

    all_cats = sorted(set(true_counts.keys()) | set(pred_counts.keys()))
    per_category: dict[str, dict[str, Any]] = {}
    for cat in all_cats:
        support = int(true_counts[cat])
        predicted_n = int(pred_counts[cat])
        tp = int(tp_counts[cat])
        fp = predicted_n - tp
        fn = support - tp

        if support < min_support:
            per_category[cat] = {
                "support": support,
                "predicted_count": predicted_n,
                "tp": tp,
                "fp": fp,
                "fn": fn,
                "precision": None,
                "recall": None,
                "f1": None,
                "status": "refused_low_support",
                "note": f"Support n={support} < {min_support}; per-category precision/recall refused.",
            }
        else:
            precision = round(tp / predicted_n, 4) if predicted_n > 0 else 0.0
            recall = round(tp / support, 4) if support > 0 else 0.0
            f1 = (
                round(2 * precision * recall / (precision + recall), 4)
                if (precision + recall) > 0
                else 0.0
            )
            per_category[cat] = {
                "support": support,
                "predicted_count": predicted_n,
                "tp": tp,
                "fp": fp,
                "fn": fn,
                "precision": precision,
                "recall": recall,
                "f1": f1,
                "status": "reported",
            }

    return {
        "sample_size": n,
        "min_category_support": min_support,
        "correct_count": correct,
        "overall_accuracy": round(correct / n, 4),
        "unclassified_count": unclassified_count,
        "unclassified_share": round(unclassified_count / n, 4),
        "per_category": per_category,
    }


def evaluate_classifier(
    sample_path: Path = DEFAULT_SAMPLE_PATH,
    *,
    output_path: Optional[Path] = DEFAULT_REPORT_PATH,
    label_field: str = "expected_category",
    min_support: int = MIN_CATEGORY_SUPPORT,
    classifier: Optional[SignalClassifier] = None,
) -> dict[str, Any]:
    """Run SignalClassifier over a labeled sample and optionally write JSON report."""
    signals = load_labeled_signals(sample_path)
    clf = classifier or SignalClassifier(config=ConfigManager(load_environment=False))

    pairs: list[tuple[str, str]] = []
    for sig in signals:
        expected = str(sig.get(label_field) or "").strip()
        if not expected:
            raise ValueError(
                f"Signal {sig.get('signal_id', '<unknown>')} is missing '{label_field}'."
            )
        pred = clf.classify_signal(
            {
                "title": str(sig.get("title") or ""),
                "content": str(sig.get("content") or sig.get("description") or ""),
                "signal_type": str(
                    sig.get("signal_type") or sig.get("source_name") or ""
                ),
            }
        ).classification
        pairs.append((expected, pred))

    metrics = evaluate_predictions(pairs, min_support=min_support)
    report: dict[str, Any] = {
        "sample_path": str(sample_path),
        "label_field": label_field,
        **metrics,
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def check_baseline(
    report: dict[str, Any],
    baseline_path: Path = DEFAULT_BASELINE_PATH,
    *,
    tolerance: Optional[float] = None,
) -> tuple[bool, str]:
    """Check whether overall_accuracy meets baseline_accuracy - tolerance."""
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    base_acc = float(baseline["baseline_accuracy"])
    tol = float(tolerance if tolerance is not None else baseline.get("tolerance", 0.05))
    actual_acc = float(report["overall_accuracy"])
    floor = round(base_acc - tol, 4)
    ok = actual_acc >= floor
    msg = (
        f"accuracy={actual_acc:.4f} (n={report['sample_size']}), "
        f"baseline={base_acc:.4f}, tolerance={tol:.4f}, floor={floor:.4f}"
    )
    return ok, msg


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Evaluate SignalClassifier against a labeled sample."
    )
    parser.add_argument(
        "--sample", type=Path, default=DEFAULT_SAMPLE_PATH, help="Labeled sample JSON."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_REPORT_PATH,
        help="Output JSON report path.",
    )
    parser.add_argument(
        "--baseline",
        type=Path,
        default=DEFAULT_BASELINE_PATH,
        help="Baseline JSON path for --check-baseline.",
    )
    parser.add_argument(
        "--tolerance",
        type=float,
        default=None,
        help="Override accuracy drop tolerance.",
    )
    parser.add_argument(
        "--check-baseline",
        action="store_true",
        help="Fail (exit 1) if accuracy drops below baseline - tolerance.",
    )
    args = parser.parse_args()

    report = evaluate_classifier(args.sample, output_path=args.output)
    print(
        f"Evaluated n={report['sample_size']} signals: "
        f"accuracy={report['overall_accuracy']:.4f}, "
        f"unclassified_share={report['unclassified_share']:.4f} "
        f"({report['unclassified_count']}/{report['sample_size']})"
    )
    print(f"Report written to {args.output}")

    if args.check_baseline:
        ok, msg = check_baseline(report, args.baseline, tolerance=args.tolerance)
        print(f"Baseline gate: {'PASS' if ok else 'FAIL'} ({msg})")
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
