"""OASIOS Expert Elicitation Aggregation, Anonymization, and Independence Tracking."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional, Sequence

from database.repositories.elicitation_repository import ElicitationRepository


def _quantile(sorted_vals: Sequence[float], q: float) -> float:
    """Linear-interpolation quantile on a non-empty sorted sequence."""
    n = len(sorted_vals)
    if n == 1:
        return float(sorted_vals[0])
    pos = q * (n - 1)
    lo = int(pos)
    hi = min(n - 1, lo + 1)
    frac = pos - lo
    return float(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac)


def _point_value(resp: dict[str, Any]) -> tuple[float, bool]:
    if resp.get("probability") is not None:
        return (float(resp["probability"]), False)
    lo = float(resp["range_low"])
    hi = float(resp["range_high"])
    return ((lo + hi) / 2.0, True)


def _summarize_group(
    group_resps: Sequence[dict[str, Any]], *, min_respondents: int = 3
) -> dict[str, Any]:
    n = len(group_resps)
    if n == 0:
        return {"status": "empty", "n": 0}
    if n < min_respondents:
        return {
            "status": "insufficient_respondents",
            "n": n,
            "min_respondents": min_respondents,
            "message": f"insufficient respondents: n={n} < minimum {min_respondents} required",
        }
    vals_with_flags = [_point_value(r) for r in group_resps]
    vals = sorted(v for v, _ in vals_with_flags)
    range_midpoints = sum(1 for _, is_rng in vals_with_flags if is_rng)
    q25 = _quantile(vals, 0.25)
    med = _quantile(vals, 0.50)
    q75 = _quantile(vals, 0.75)
    v_min = vals[0]
    v_max = vals[-1]
    return {
        "status": "ok",
        "n": n,
        "median": round(med, 4),
        "q25": round(q25, 4),
        "q75": round(q75, 4),
        "iqr": round(q75 - q25, 4),
        "min": round(v_min, 4),
        "max": round(v_max, 4),
        "spread": round(v_max - v_min, 4),
        "range_midpoint_count": range_midpoints,
    }


def aggregate_responses(
    responses: Sequence[dict[str, Any]],
    *,
    min_respondents: int = 3,
) -> dict[str, Any]:
    """
    Aggregate elicitation responses using median, IQR, and full spread.
    Separates human and LLM respondents, tracks model_family independence,
    anonymizes rationales, and refuses to report with fewer than min_respondents.
    """
    total_n = len(responses)
    human_resps = [r for r in responses if r.get("member_type") == "human"]
    llm_resps = [r for r in responses if r.get("member_type") == "llm"]

    family_counts: dict[str, int] = {}
    for r in llm_resps:
        fam = str(r.get("model_family") or "unknown").strip()
        family_counts[fam] = family_counts.get(fam, 0) + 1

    independence_warnings: list[str] = []
    if llm_resps:
        independence_warnings.append(
            "LLM panelists are not independent confirmation and are reported separately from human experts."
        )
    for fam, cnt in sorted(family_counts.items()):
        if cnt > 1:
            independence_warnings.append(
                f"Model family '{fam}' has {cnt} LLM respondents; members from the same family are not independent."
            )

    if total_n < min_respondents:
        return {
            "status": "insufficient_respondents",
            "message": f"insufficient respondents: n={total_n} < minimum {min_respondents} required",
            "n": total_n,
            "human_n": len(human_resps),
            "llm_n": len(llm_resps),
            "min_respondents": min_respondents,
            "llm_independent_confirmation": False,
            "llm_family_counts": family_counts,
            "independence_warnings": independence_warnings,
            "human_summary": None,
            "llm_summary": None,
            "combined_summary": None,
            "anonymized_rationales": [],
        }

    anonymized_rationales: list[dict[str, Any]] = []
    for idx, r in enumerate(responses):
        text = str(r.get("rationale") or "").strip()
        if not text:
            continue
        entry: dict[str, Any] = {
            "respondent": f"Respondent #{idx + 1}",
            "member_type": r.get("member_type"),
            "rationale": text,
        }
        if r.get("member_type") == "llm":
            entry["model_family"] = r.get("model_family")
        anonymized_rationales.append(entry)

    return {
        "status": "ok",
        "n": total_n,
        "human_n": len(human_resps),
        "llm_n": len(llm_resps),
        "min_respondents": min_respondents,
        "llm_independent_confirmation": False,
        "llm_family_counts": family_counts,
        "distinct_llm_families": len(family_counts),
        "independence_warnings": independence_warnings,
        "human_summary": _summarize_group(human_resps, min_respondents=min_respondents),
        "llm_summary": _summarize_group(llm_resps, min_respondents=min_respondents),
        "combined_summary": _summarize_group(
            responses, min_respondents=min_respondents
        ),
        "anonymized_rationales": anonymized_rationales,
    }


def aggregate_round_question(
    repo: ElicitationRepository,
    *,
    round_id: str,
    question_id: str,
    min_respondents: int = 3,
) -> dict[str, Any]:
    """Load responses for (round_id, question_id) and compute anonymized aggregation."""
    resps = repo.list_responses(round_id=round_id, question_id=question_id)
    agg = aggregate_responses(resps, min_respondents=min_respondents)
    return {
        "round_id": round_id,
        "question_id": question_id,
        **agg,
    }


def export_round_results(
    repo: ElicitationRepository,
    *,
    panel_id: str,
    round_id: str,
    output_path: Optional[Path | str] = None,
    min_respondents: int = 3,
) -> dict[str, Any]:
    """Export anonymized aggregation for all questions in a round (no network calls)."""
    questions = repo.list_questions(panel_id)
    items = []
    for q in questions:
        agg = aggregate_round_question(
            repo,
            round_id=round_id,
            question_id=str(q["id"]),
            min_respondents=min_respondents,
        )
        items.append(
            {
                "question_id": q["id"],
                "question_text": q["question_text"],
                "claim_id": q.get("claim_id"),
                "archetype_id": q.get("archetype_id"),
                **agg,
            }
        )
    payload = {
        "panel_id": panel_id,
        "round_id": round_id,
        "questions": items,
    }
    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    return payload
