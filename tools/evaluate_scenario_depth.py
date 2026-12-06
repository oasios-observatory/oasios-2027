"""Read-only evaluation of stored OASIOS scenario depth and parameter fidelity."""

from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.database import Database


def _word_count(text: Any) -> int:
    if not isinstance(text, str):
        return 0
    return len(re.findall(r"[A-Za-z0-9_]+", text))


def _sentence_count(text: Any) -> int:
    if not isinstance(text, str) or not text.strip():
        return 0
    parts = [s.strip() for s in re.split(r"[.!?]+(?:\s+|$)", text.strip()) if s.strip()]
    return len(parts)


def _flatten_strings(obj: Any) -> list[str]:
    out: list[str] = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, list):
        for item in obj:
            out.extend(_flatten_strings(item))
    elif isinstance(obj, dict):
        for val in obj.values():
            out.extend(_flatten_strings(val))
    return out


def _safe_json(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def evaluate_database(db_path: Path) -> dict[str, Any]:
    db = Database(database_path=str(db_path))
    try:
        rows = db.fetchall(
            """
            SELECT
                s.id AS scenario_id,
                s.experiment_id,
                s.parameter_set_id,
                s.status,
                s.prompt_version,
                s.model_name,
                s.random_seed,
                s.title,
                s.summary,
                s.narrative,
                s.structured_data,
                p.parameters_json
            FROM scenarios s
            LEFT JOIN parameter_sets p ON s.parameter_set_id = p.id
            ORDER BY s.rowid ASC
            """
        )
    finally:
        db.close()

    total_words_list: list[int] = []
    summary_sentences_list: list[int] = []
    arc_avg_sentences_list: list[float] = []
    fidelity_hits: list[float] = []
    per_scenario: list[dict[str, Any]] = []

    for row in rows:
        record = dict(row)
        structured = _safe_json(record.get("structured_data"))
        params = _safe_json(record.get("parameters_json")) or _safe_json(
            structured.get("parameters")
        )

        summary_text = record.get("summary") or structured.get("summary") or ""
        narrative_obj = (
            _safe_json(record.get("narrative"))
            or structured.get("narrative")
            or record.get("narrative")
            or ""
        )

        narrative_strings = _flatten_strings(narrative_obj)
        all_text_chunks = [
            str(record.get("title") or ""),
            str(summary_text),
        ] + narrative_strings
        combined_text = "\n".join(chunk for chunk in all_text_chunks if chunk).lower()

        total_words = sum(_word_count(chunk) for chunk in all_text_chunks)
        total_words_list.append(total_words)

        sum_sent = _sentence_count(summary_text)
        summary_sentences_list.append(sum_sent)

        arcs = narrative_obj.get("arcs") if isinstance(narrative_obj, dict) else None
        if isinstance(arcs, list) and arcs:
            arc_sents = [
                _sentence_count(a.get("description") if isinstance(a, dict) else a)
                for a in arcs
            ]
            mean_arc_sent = sum(arc_sents) / len(arc_sents)
            arc_avg_sentences_list.append(mean_arc_sent)
        else:
            mean_arc_sent = 0.0

        # Check lightweight lexical/value fidelity against key parameter attributes
        checks = 0
        matched = 0
        for section_key, field_key in (
            ("ai_capability_progression", "pace"),
            ("ai_capability_progression", "horizon_years"),
            ("technological_development", "compute_scaling"),
            ("technological_development", "hardware_bottleneck"),
            ("geopolitical_competition", "polarity"),
            ("asi_emergence", "takeoff_speed"),
        ):
            sec = params.get(section_key)
            if (
                isinstance(sec, dict)
                and field_key in sec
                and sec[field_key] is not None
            ):
                checks += 1
                token = str(sec[field_key]).replace("_", " ").lower()
                raw_token = str(sec[field_key]).lower()
                if token in combined_text or raw_token in combined_text:
                    matched += 1

        fidelity_ratio = (matched / checks) if checks else 0.0
        fidelity_hits.append(fidelity_ratio)

        per_scenario.append(
            {
                "scenario_id": record.get("scenario_id"),
                "status": record.get("status"),
                "model": record.get("model_name"),
                "prompt_version": record.get("prompt_version"),
                "seed": record.get("random_seed"),
                "words": total_words,
                "summary_sentences": sum_sent,
                "mean_arc_sentences": round(mean_arc_sent, 2),
                "parameter_token_fidelity": round(fidelity_ratio, 3),
            }
        )

    def _stats(vals: list[float | int]) -> dict[str, float]:
        if not vals:
            return {"count": 0, "min": 0.0, "median": 0.0, "mean": 0.0, "max": 0.0}
        return {
            "count": len(vals),
            "min": round(float(min(vals)), 3),
            "median": round(float(statistics.median(vals)), 3),
            "mean": round(float(statistics.mean(vals)), 3),
            "max": round(float(max(vals)), 3),
        }

    return {
        "database": str(db_path),
        "word_count": _stats(total_words_list),
        "summary_sentences": _stats(summary_sentences_list),
        "mean_arc_sentences": _stats(arc_avg_sentences_list),
        "parameter_token_fidelity": _stats(fidelity_hits),
        "scenarios": per_scenario,
    }


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(
        description="Evaluate stored OASIOS scenario depth and fidelity."
    )
    parser.add_argument("positional_db", nargs="?", default=None)
    parser.add_argument("--db-path", default=None)
    args = parser.parse_args()
    db_arg = Path(args.db_path or args.positional_db or "data/oasios.db")
    report = evaluate_database(db_arg)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
