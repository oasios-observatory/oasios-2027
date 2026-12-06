"""Evaluate precision, recall, and F1 of Knowledge Graph entity matching on a labeled sample."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from signal_intelligence.knowledge_graph import (
    DEFAULT_ENTITIES_PATH,
    KnowledgeGraphExtractor,
    load_entity_specs,
)


def evaluate_accuracy(
    sample_path: Path,
    *,
    entities_config_path: Path = DEFAULT_ENTITIES_PATH,
    resolved_only: bool = False,
) -> dict[str, Any]:
    """Compute micro-averaged precision, recall, and F1 against expected_entities."""
    if not sample_path.exists():
        raise FileNotFoundError(f"Labeled sample file not found: {sample_path}")
    payload = json.loads(sample_path.read_text(encoding="utf-8"))
    signals = payload.get("signals") if isinstance(payload, dict) else payload
    if not isinstance(signals, list):
        raise ValueError("Invalid labeled sample format: expected list of signals.")

    extractor = KnowledgeGraphExtractor(load_entity_specs(entities_config_path))

    tp = 0
    fp = 0
    fn = 0
    per_signal_mismatches: list[dict[str, Any]] = []

    for item in signals:
        expected = {
            str(x).strip()
            for x in (item.get("expected_entities") or [])
            if str(x).strip()
        }
        cands = extractor.extract_rule_mentions(
            title=str(item.get("title") or ""),
            description=str(item.get("description") or ""),
            content=str(item.get("content") or ""),
        )
        if resolved_only:
            matched = {
                c.canonical_name for c in cands if c.resolution_status == "resolved"
            }
        else:
            matched = {c.canonical_name for c in cands}

        cur_tp = len(matched & expected)
        cur_fp = len(matched - expected)
        cur_fn = len(expected - matched)
        tp += cur_tp
        fp += cur_fp
        fn += cur_fn

        if cur_fp > 0 or cur_fn > 0:
            per_signal_mismatches.append(
                {
                    "signal_id": item.get("signal_id"),
                    "title": item.get("title"),
                    "expected": sorted(expected),
                    "matched": sorted(matched),
                    "false_positives": sorted(matched - expected),
                    "false_negatives": sorted(expected - matched),
                }
            )

    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else 0.0
    recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else 0.0
    f1 = (
        round(2 * precision * recall / (precision + recall), 4)
        if (precision + recall) > 0
        else 0.0
    )

    return {
        "sample_file": str(sample_path),
        "signal_count": len(signals),
        "resolved_only": resolved_only,
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "mismatch_count": len(per_signal_mismatches),
        "mismatches": per_signal_mismatches[:20],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Evaluate precision and recall of Knowledge Graph entity matching."
    )
    parser.add_argument(
        "--sample",
        type=Path,
        default=Path("data/kg_labeled_sample.json"),
        help="Path to hand-labeled sample JSON file (>= 50 signals).",
    )
    parser.add_argument(
        "--entities",
        type=Path,
        default=DEFAULT_ENTITIES_PATH,
        help="Path to entities YAML config.",
    )
    parser.add_argument(
        "--resolved-only",
        action="store_true",
        help="Score only auto-resolved matches (excluding pending_review ambiguous matches).",
    )
    args = parser.parse_args(argv)

    result = evaluate_accuracy(
        args.sample,
        entities_config_path=args.entities,
        resolved_only=bool(args.resolved_only),
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
