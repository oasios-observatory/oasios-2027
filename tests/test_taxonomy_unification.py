"""Characterization tests for unified signal taxonomy (config/taxonomy.yaml)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from analysis.canonical_counts import (
    LEGACY_TAXONOMY_ALIASES,
    resolve_taxonomy_category,
)
from core.config_manager import ConfigManager
from signal_intelligence.connectors.credibility import (
    _TAXONOMY_KEYWORDS,
    ASI_TAXONOMY_CATEGORIES,
    classify_asi_taxonomy,
)
from signal_intelligence.signal_classifier import SignalClassifier

ROOT = Path(__file__).resolve().parent.parent


def test_taxonomy_loaded_from_single_yaml_source() -> None:
    cfg = ConfigManager(load_environment=False)
    taxonomy = cfg.load_taxonomy()
    assert tuple(taxonomy["categories"].keys()) == ASI_TAXONOMY_CATEGORIES
    assert SignalClassifier.DEFAULT_CATEGORIES == taxonomy["categories"]
    assert _TAXONOMY_KEYWORDS == taxonomy["categories"]
    assert LEGACY_TAXONOMY_ALIASES == taxonomy["legacy_aliases"]
    assert resolve_taxonomy_category("ai_capability") == "capability_scaling"


def test_both_classifiers_agree_on_kg_labeled_sample() -> None:
    sample_path = ROOT / "data" / "kg_labeled_sample.json"
    data = json.loads(sample_path.read_text(encoding="utf-8"))
    signals = data.get("signals", [])
    assert len(signals) >= 50

    clf = SignalClassifier(config=ConfigManager(load_environment=False))
    for sig in signals:
        title = str(sig.get("title") or "")
        content = str(sig.get("content") or "")
        source_name = str(sig.get("source_name") or "")
        cls_res = clf.classify_signal(
            {"title": title, "content": content, "signal_type": source_name}
        ).classification
        cred_res = classify_asi_taxonomy(title, content, source_name)
        assert cls_res == cred_res, (
            f"Disagreement on signal {sig.get('signal_id')}: "
            f"SignalClassifier={cls_res} vs classify_asi_taxonomy={cred_res}"
        )


def test_both_classifiers_agree_on_fixture_db_signals() -> None:
    fixture_db = ROOT / "data" / "fixture_oasios.db"
    conn = sqlite3.connect(str(fixture_db))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT id, title, content, source_name, signal_type FROM signals"
        ).fetchall()
    finally:
        conn.close()

    assert len(rows) > 0
    clf = SignalClassifier(config=ConfigManager(load_environment=False))
    for r in rows:
        title = str(r["title"] or "")
        content = str(r["content"] or "")
        source_or_type = str(r["source_name"] or r["signal_type"] or "")
        cls_res = clf.classify_signal(
            {"title": title, "content": content, "signal_type": source_or_type}
        ).classification
        cred_res = classify_asi_taxonomy(title, content, source_or_type)
        assert cls_res == cred_res, (
            f"Disagreement on fixture signal {r['id']}: "
            f"SignalClassifier={cls_res} vs classify_asi_taxonomy={cred_res}"
        )
