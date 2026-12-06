"""Idempotent signal backfill script (dry-run by default; creates .bak-<timestamp> before mutating)."""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from signal_intelligence.connectors.credibility import (
    count_corroboration_by_group,
    tag_signal_credibility,
)
from signal_intelligence.connectors.source_registry import SourceRegistry
from signal_intelligence.signal_classifier import SignalClassifier


def backfill_signals(db_path: Path, *, apply: bool = False) -> dict[str, Any]:
    """Backfill taxonomy_category, classification, credibility, attribution, and review status."""
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    backup_path: Path | None = None
    if apply:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_path = db_path.with_name(f"{db_path.name}.bak-{ts}")
        shutil.copy2(db_path, backup_path)

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    classifier = SignalClassifier()
    registry = SourceRegistry()
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(signals)").fetchall()}
    has_review_col = "review_status_at_collection" in cols

    rows = conn.execute("SELECT * FROM signals").fetchall()
    will_update = 0
    unclassified_count = 0
    updated_records: list[dict[str, Any]] = []

    for row in rows:
        rec = dict(row)
        src = str(rec.get("source_name") or "unknown").lower()
        meta = json.loads(rec.get("metadata_json") or "{}")
        cls_res = classifier.classify_signal(
            {
                "title": rec.get("title") or "",
                "content": rec.get("content") or rec.get("description") or "",
                "source": src,
                "signal_type": rec.get("signal_type") or "",
            }
        )
        if cls_res.classification == classifier.FALLBACK_CATEGORY:
            unclassified_count += 1

        tagged = tag_signal_credibility(
            {
                "title": rec.get("title") or "",
                "content": rec.get("content") or rec.get("description") or "",
                "url": rec.get("source_url") or "",
                "source": src,
                "published_at": rec.get("publication_date"),
                "taxonomy_category": cls_res.classification,
                "metadata": meta,
            },
            source_name=src,
        )
        # Preserve original host-distinction in independence_group per source so cross-source stories count separately
        tagged["independence_group"] = f"{src}:{tagged['story_fingerprint']}"
        tagged["metadata"]["independence_group"] = tagged["independence_group"]
        review_status = registry.review_status_for(src)
        tagged["metadata"]["review_status_at_collection"] = review_status
        tagged["evidence_direction"] = cls_res.evidence_direction
        tagged["metadata"]["evidence_direction"] = cls_res.evidence_direction

        needs_update = (
            rec.get("classification") != cls_res.classification
            or meta.get("taxonomy_category") != cls_res.classification
            or not meta.get("independence_group")
            or not meta.get("attribution")
            or meta.get("review_status_at_collection") != review_status
            or meta.get("evidence_direction") != cls_res.evidence_direction
        )
        if needs_update:
            will_update += 1
            if apply:
                new_meta_json = json.dumps(tagged["metadata"], ensure_ascii=False)
                if has_review_col:
                    conn.execute(
                        "UPDATE signals SET classification = ?, metadata_json = ?, review_status_at_collection = ? WHERE id = ?",
                        (
                            cls_res.classification,
                            new_meta_json,
                            review_status,
                            rec["id"],
                        ),
                    )
                else:
                    conn.execute(
                        "UPDATE signals SET classification = ?, metadata_json = ? WHERE id = ?",
                        (cls_res.classification, new_meta_json, rec["id"]),
                    )
        updated_records.append({**rec, **tagged, "source_name": src})

    if apply:
        conn.commit()
    conn.close()

    corrob = count_corroboration_by_group(updated_records)
    corroborated_groups = sum(1 for v in corrob.values() if v["corroborated"])
    total = len(rows)
    unclassified_pct = round((100.0 * unclassified_count / total), 2) if total else 0.0

    return {
        "database": str(db_path),
        "dry_run": not apply,
        "backup_path": str(backup_path) if backup_path else None,
        "total_signals": total,
        "signals_to_update": will_update,
        "unclassified_count": unclassified_count,
        "unclassified_pct": unclassified_pct,
        "total_story_clusters": len(corrob),
        "corroborated_groups": corroborated_groups,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Backfill legacy signals with 15-category taxonomy and corroboration metadata."
    )
    parser.add_argument("--db-path", default="data/oasios.db")
    parser.add_argument(
        "--apply",
        action="store_true",
        default=False,
        help="Apply changes (default is --dry-run).",
    )
    args = parser.parse_args()
    print(json.dumps(backfill_signals(Path(args.db_path), apply=args.apply), indent=2))


if __name__ == "__main__":
    main()
