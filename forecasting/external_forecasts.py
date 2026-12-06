"""External forecast assisted claim-matching suggestions and prior comparison."""

from __future__ import annotations

import re
from typing import Any, Sequence

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(str(text or "").lower()))


def suggest_claim_matches(
    external_forecast: dict[str, Any],
    claims: Sequence[dict[str, Any]],
    *,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """
    Propose candidate claim matches by lexical Jaccard similarity for human review.
    Does NOT write any match to the database without explicit human confirmation.
    """
    q_tokens = _tokens(str(external_forecast.get("question_text") or ""))
    if not q_tokens:
        return []

    scored: list[dict[str, Any]] = []
    for claim in claims:
        c_text = f"{claim.get('title') or ''} {claim.get('indicator') or ''}"
        c_tokens = _tokens(c_text)
        if not c_tokens:
            continue
        union = len(q_tokens | c_tokens)
        sim = len(q_tokens & c_tokens) / union if union else 0.0
        if sim > 0.0:
            scored.append(
                {
                    "claim_id": claim.get("id"),
                    "claim_title": claim.get("title"),
                    "indicator": claim.get("indicator"),
                    "similarity": round(sim, 4),
                    "requires_human_review": True,
                }
            )
    scored.sort(key=lambda x: (-x["similarity"], str(x["claim_id"])))
    return scored[: int(top_k)]


def compare_external_priors(
    external_forecasts: Sequence[dict[str, Any]],
    oasios_expectations: dict[str, float],
) -> list[dict[str, Any]]:
    """
    Compare OASIOS's expectation for an archetype or parameter against external priors.
    External priors remain tagged assessed_by='external_forecast' and are never observed_outcome.
    """
    comparisons: list[dict[str, Any]] = []
    for ef in external_forecasts:
        target_key = ef.get("archetype") or ef.get("parameter_name")
        if not target_key or target_key not in oasios_expectations:
            continue
        oasios_val = float(oasios_expectations[str(target_key)])
        ext_val = float(ef["probability"])
        diff = oasios_val - ext_val
        comparisons.append(
            {
                "target": str(target_key),
                "target_kind": "archetype" if ef.get("archetype") else "parameter",
                "external_forecast_id": ef.get("id"),
                "source_id": ef.get("source_id"),
                "assessed_by": "external_forecast",
                "external_prior": round(ext_val, 4),
                "oasios_expectation": round(oasios_val, 4),
                "difference": round(diff, 4),
                "abs_difference": round(abs(diff), 4),
                "as_of": ef.get("as_of"),
                "licence_note": ef.get("licence_note"),
            }
        )
    comparisons.sort(key=lambda x: (-x["abs_difference"], x["target"]))
    return comparisons
