"""Read-only rule-based Multi-ASI audit of existing active scenarios (Part A, no LLM calls)."""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import Any, Optional, Sequence

SINGLE_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "single_system_phrase",
        re.compile(
            r"\b(a single|one single|the sole|a unitary|monolithic|single[- ]system|"
            r"single[- ]actor|one[- ]actor|sole sovereign|single sovereign)\s+"
            r"(asi|superintelligence|system|entity|intelligence|model|breakout|power|actor)?\b",
            re.IGNORECASE,
        ),
    ),
    ("unipolar_term", re.compile(r"\buni-?polar\b", re.IGNORECASE)),
    (
        "sole_asi_term",
        re.compile(r"\bsole\s+(asi|superintelligence|hegemon|system)\b", re.IGNORECASE),
    ),
)

MULTIPLE_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "multiple_systems_phrase",
        re.compile(
            r"\b(the\s+)?(two|three|four|five|several|multiple|many|competing|rival|"
            r"divergent|autonomous|independent)\s+"
            r"(asi|superintelligent|superintelligence|frontier|independent)?\s*"
            r"(systems|asis|superintelligences|collectives|agents|models|factions|poles|actors)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "competing_collectives_phrase",
        re.compile(
            r"\b(competing|rival|contending)\s+(collectives|systems|asis|superintelligences|actors)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "multipolar_bipolar_term",
        re.compile(r"\b(multi-?polar|bi-?polar|polycentric)\b", re.IGNORECASE),
    ),
    (
        "race_dynamics_phrase",
        re.compile(r"\b(arms race|peer competitors|competing powers)\b", re.IGNORECASE),
    ),
)

EXPLICIT_CONTRADICTION_PAIRS: tuple[
    tuple[str, re.Pattern[str], re.Pattern[str]], ...
] = (
    (
        "multipolar_and_unipolar",
        re.compile(r"\b(multi-?polar|bi-?polar)\b", re.IGNORECASE),
        re.compile(r"\buni-?polar\b", re.IGNORECASE),
    ),
    (
        "sole_and_competing_systems",
        re.compile(
            r"\b(the sole|a single|one single)\s+(asi|superintelligence|system)\b",
            re.IGNORECASE,
        ),
        re.compile(
            r"\b(two|three|several|multiple|competing|rival)\s+(asi|superintelligence|independent)?\s*(systems|asis|collectives|superintelligences)\b",
            re.IGNORECASE,
        ),
    ),
)


def classify_narrative_multi_asi(text: str) -> dict[str, Any]:
    """Classify a scenario narrative into single, multiple, unclear, or contradictory."""
    clean = str(text or "")
    single_hits: list[str] = []
    multiple_hits: list[str] = []
    contradiction_hits: list[str] = []

    for rule_name, pat in SINGLE_RULES:
        if pat.search(clean):
            single_hits.append(rule_name)

    for rule_name, pat in MULTIPLE_RULES:
        if pat.search(clean):
            multiple_hits.append(rule_name)

    for cname, pat_a, pat_b in EXPLICIT_CONTRADICTION_PAIRS:
        if pat_a.search(clean) and pat_b.search(clean):
            contradiction_hits.append(cname)

    if contradiction_hits or (single_hits and multiple_hits):
        label = "contradictory"
    elif multiple_hits:
        label = "multiple"
    elif single_hits:
        label = "single"
    else:
        label = "unclear"

    return {
        "label": label,
        "single_rules": single_hits,
        "multiple_rules": multiple_hits,
        "contradiction_rules": contradiction_hits,
        "all_rules": single_hits + multiple_hits + contradiction_hits,
    }


def _bootstrap_proportion_ci(
    labels: Sequence[str],
    target_label: str,
    *,
    n_boot: int = 1000,
    seed: int = 42,
) -> list[float]:
    n = len(labels)
    if n == 0:
        return [0.0, 0.0]
    rng = random.Random(int(seed))
    props: list[float] = []
    for _ in range(n_boot):
        sample = [labels[rng.randrange(n)] for _ in range(n)]
        props.append(sum(1 for x in sample if x == target_label) / n)
    props.sort()
    lo_idx = max(0, int(0.025 * n_boot))
    hi_idx = min(n_boot - 1, int(0.975 * n_boot))
    return [round(props[lo_idx], 4), round(props[hi_idx], 4)]


def _cross_tab(
    records: Sequence[dict[str, Any]], field: str, *, seed: int = 42
) -> dict[str, Any]:
    groups: dict[str, list[str]] = {}
    for rec in records:
        key = str(rec.get(field) or "unknown")
        groups.setdefault(key, []).append(str(rec["rule_label"]))

    table: dict[str, Any] = {}
    for grp, labels in sorted(groups.items()):
        n = len(labels)
        counts = {
            lbl: sum(1 for x in labels if x == lbl)
            for lbl in ("single", "multiple", "unclear", "contradictory")
        }
        cis = {
            lbl: _bootstrap_proportion_ci(labels, lbl, seed=seed)
            for lbl in ("single", "multiple", "unclear", "contradictory")
        }
        table[grp] = {
            "n": n,
            "counts": counts,
            "bootstrap_95ci": cis,
            "uncertainty_label": "conditional on the model structure, which is assumed",
        }
    return table


def run_multi_asi_audit(
    db_path: Path,
    *,
    sample_csv_path: Optional[Path] = Path("data/multi_asi_label_sample.csv"),
    sample_size: int = 40,
    seed: int = 42,
) -> dict[str, Any]:
    """Run read-only rule-based audit on a temporary copy of db_path."""
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    with tempfile.TemporaryDirectory() as tmpdir:
        copy_db = Path(tmpdir) / "audit_copy.db"
        shutil.copy2(db_path, copy_db)
        conn = sqlite3.connect(f"file:{copy_db}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                """
                SELECT sc.id, sc.title, sc.summary, sc.narrative,
                       sc.assembled_data_json, sc.status,
                       ps.parameters_json
                FROM scenarios sc
                LEFT JOIN parameter_sets ps ON ps.id = sc.parameter_set_id
                WHERE COALESCE(sc.excluded, 0) = 0
                ORDER BY sc.created_at ASC, sc.id ASC
                """
            ).fetchall()
        finally:
            conn.close()

    audited: list[dict[str, Any]] = []
    for r in rows:
        params = {}
        try:
            params = json.loads(r["parameters_json"] or "{}")
        except json.JSONDecodeError:
            params = {}
        tc = params.get("technological_concentration") or {}
        arch = params.get("ai_architecture") or {}
        em = params.get("asi_emergence") or {}

        text_blob = " ".join(
            part
            for part in [
                str(r["title"] or ""),
                str(r["summary"] or ""),
                str(r["narrative"] or ""),
            ]
            if part
        )
        cls_res = classify_narrative_multi_asi(text_blob)
        audited.append(
            {
                "scenario_id": str(r["id"]),
                "title": str(r["title"] or ""),
                "summary": str(r["summary"] or ""),
                "rule_label": cls_res["label"],
                "matched_rules": ",".join(cls_res["all_rules"]),
                "market_structure": tc.get("market_structure") or "unknown",
                "ai_architecture": arch.get("paradigm") or "unknown",
                "takeoff_speed": em.get("takeoff_speed") or "unknown",
            }
        )

    counts = {
        lbl: sum(1 for x in audited if x["rule_label"] == lbl)
        for lbl in ("single", "multiple", "unclear", "contradictory")
    }

    if sample_csv_path is not None:
        rng = random.Random(int(seed))
        indices = list(range(len(audited)))
        rng.shuffle(indices)
        chosen = [audited[i] for i in indices[: min(int(sample_size), len(audited))]]
        sample_csv_path.parent.mkdir(parents=True, exist_ok=True)
        with sample_csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(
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
            writer.writeheader()
            for item in chosen:
                writer.writerow(
                    {
                        "scenario_id": item["scenario_id"],
                        "title": item["title"],
                        "summary": item["summary"],
                        "rule_label": item["rule_label"],
                        "matched_rules": item["matched_rules"],
                        "human_label": "",
                    }
                )

    return {
        "database": str(db_path),
        "total_active_scenarios": len(audited),
        "classification_counts": counts,
        "rules_recorded": {
            "single": [name for name, _ in SINGLE_RULES],
            "multiple": [name for name, _ in MULTIPLE_RULES],
            "contradictory": [name for name, _, _ in EXPLICIT_CONTRADICTION_PAIRS]
            + ["both_single_and_multiple_present"],
        },
        "cross_tabulations": {
            "market_structure": _cross_tab(audited, "market_structure", seed=seed),
            "ai_architecture": _cross_tab(audited, "ai_architecture", seed=seed),
            "takeoff_speed": _cross_tab(audited, "takeoff_speed", seed=seed),
        },
        "sample_csv_path": str(sample_csv_path) if sample_csv_path else None,
        "sample_csv_rows": (
            min(int(sample_size), len(audited)) if sample_csv_path else 0
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only rule-based Multi-ASI audit of active scenarios."
    )
    parser.add_argument("--db", type=Path, default=Path("data/oasios.db"))
    parser.add_argument(
        "--sample-out",
        type=Path,
        default=Path("data/multi_asi_label_sample.csv"),
    )
    parser.add_argument("--sample-size", type=int, default=40)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)

    result = run_multi_asi_audit(
        args.db,
        sample_csv_path=args.sample_out,
        sample_size=int(args.sample_size),
        seed=int(args.seed),
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
