"""Multi-ASI schema validation, stratified quota sampling, dry-run planner, and hypothesis hook."""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any, Optional

NUMBER_OF_ASIS_VALUES = frozenset({"one", "two_to_three", "many", "not_specified"})
CAPABILITY_DISTRIBUTION_VALUES = frozenset(
    {"one_dominant", "roughly_equal", "power_law", "not_applicable"}
)
INTER_ASI_ALIGNMENT_VALUES = frozenset(
    {"aligned", "partial", "misaligned", "not_applicable"}
)
INTER_ASI_INTERACTION_VALUES = frozenset(
    {"cooperative", "competitive", "mixed", "isolated", "not_applicable"}
)
CONTROL_STRUCTURE_VALUES = frozenset({"independent", "nested", "not_applicable"})

COMPANION_FIELDS = (
    "capability_distribution",
    "inter_asi_alignment",
    "inter_asi_interaction",
    "control_structure",
)

MULTI_ASI_PROMPT_VERSION = "multi_asi_v1.0"
DEFAULT_STRATA_PATH = (
    Path(__file__).resolve().parents[1] / "config" / "multi_asi_strata.yaml"
)


class MultiAsiValidationError(ValueError):
    """Raised when a multi_asi parameter block violates schema or conditional rules."""


def legacy_multi_asi_backfill() -> dict[str, str]:
    """Explicit non-guessing backfill block for legacy v1.0 parameter sets."""
    return {
        "number_of_asis": "not_specified",
        "capability_distribution": "not_applicable",
        "inter_asi_alignment": "not_applicable",
        "inter_asi_interaction": "not_applicable",
        "control_structure": "not_applicable",
    }


def validate_multi_asi_block(block: dict[str, Any]) -> list[str]:
    """
    Validate multi_asi enums and conditional rules:
      - number_of_asis == 'one' -> all 4 companions must be 'not_applicable'
      - number_of_asis in ('two_to_three', 'many') -> none of the 4 may be 'not_applicable'
    Returns list of error strings (empty if valid).
    """
    if not isinstance(block, dict):
        return ["multi_asi must be a dict."]

    errors: list[str] = []
    num = block.get("number_of_asis")
    if num not in NUMBER_OF_ASIS_VALUES:
        errors.append(f"Invalid multi_asi.number_of_asis: {num!r}")

    allowed_map = {
        "capability_distribution": CAPABILITY_DISTRIBUTION_VALUES,
        "inter_asi_alignment": INTER_ASI_ALIGNMENT_VALUES,
        "inter_asi_interaction": INTER_ASI_INTERACTION_VALUES,
        "control_structure": CONTROL_STRUCTURE_VALUES,
    }
    for fld, allowed in allowed_map.items():
        val = block.get(fld)
        if val not in allowed:
            errors.append(f"Invalid multi_asi.{fld}: {val!r}")

    if num == "one":
        for fld in COMPANION_FIELDS:
            if block.get(fld) != "not_applicable":
                errors.append(
                    f"When multi_asi.number_of_asis is 'one', {fld} must be 'not_applicable' (got {block.get(fld)!r})."
                )
    elif num in ("two_to_three", "many"):
        for fld in COMPANION_FIELDS:
            if block.get(fld) == "not_applicable":
                errors.append(
                    f"When multi_asi.number_of_asis is {num!r}, {fld} must not be 'not_applicable'."
                )

    return errors


def _parse_strata_yaml_stdlib(text: str) -> list[dict[str, Any]]:
    stripped = text.strip()
    if stripped.startswith("{"):
        return list((json.loads(stripped) or {}).get("strata") or [])

    strata: list[dict[str, Any]] = []
    cur: Optional[dict[str, Any]] = None
    in_values = False

    for raw_line in text.splitlines():
        if not raw_line.strip() or raw_line.strip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        line = raw_line.strip()
        if indent == 0:
            continue
        if indent == 2 and line.startswith("- "):
            if cur is not None:
                strata.append(cur)
            cur = {"values": {}, "min_count": 1, "example": False}
            in_values = False
            rest = line[2:].strip()
            if ":" in rest:
                k, v = rest.split(":", 1)
                cur[k.strip()] = v.strip().strip('"').strip("'")
            continue
        if cur is None:
            continue
        if indent == 4 and line == "values:":
            in_values = True
            continue
        if ":" in line:
            k, v = line.split(":", 1)
            key = k.strip()
            val = v.strip().strip('"').strip("'")
            if in_values and indent >= 6:
                cur["values"][key] = val
            else:
                in_values = False
                if val.lower() in ("true", "false"):
                    cur[key] = val.lower() == "true"
                elif val.isdigit():
                    cur[key] = int(val)
                else:
                    cur[key] = val
    if cur is not None:
        strata.append(cur)
    return strata


def load_multi_asi_strata(
    strata_path: Optional[Path | str] = None,
) -> list[dict[str, Any]]:
    """Load stratified quota definitions from config/multi_asi_strata.yaml."""
    path = Path(strata_path) if strata_path else DEFAULT_STRATA_PATH
    if not path.exists():
        raise FileNotFoundError(f"Strata config not found: {path}")
    text = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        raw = yaml.safe_load(text) or {}
        strata = list(raw.get("strata") or [])
    except ImportError:
        strata = _parse_strata_yaml_stdlib(text)

    for st in strata:
        errs = validate_multi_asi_block(st.get("values") or {})
        if errs:
            raise MultiAsiValidationError(
                f"Invalid stratum {st.get('id')!r}: {'; '.join(errs)}"
            )
    return strata


def sample_multi_asi_strata(
    strata: list[dict[str, Any]],
    *,
    count: int,
    seed: int = 42,
) -> dict[str, Any]:
    """
    Sample multi_asi blocks filling each stratum to its min_count before extra draws.
    Returns sampled blocks and coverage_per_cell (never a fitness reward).
    """
    if count <= 0:
        return {"samples": [], "coverage_per_cell": {}, "min_quotas_satisfied": True}

    rng = random.Random(int(seed))
    samples: list[dict[str, Any]] = []
    coverage: dict[str, int] = {str(st["id"]): 0 for st in strata}

    # Phase 1: fill each stratum to min_count
    for st in strata:
        sid = str(st["id"])
        min_c = int(st.get("min_count") or 0)
        for _ in range(min_c):
            if len(samples) >= count:
                break
            samples.append({"stratum_id": sid, "multi_asi": dict(st["values"])})
            coverage[sid] += 1

    # Phase 2: extra draws uniformly across strata
    while len(samples) < count and strata:
        chosen = strata[rng.randrange(len(strata))]
        sid = str(chosen["id"])
        samples.append({"stratum_id": sid, "multi_asi": dict(chosen["values"])})
        coverage[sid] += 1

    min_ok = all(
        coverage[str(st["id"])] >= int(st.get("min_count") or 0) for st in strata
    )
    return {
        "samples": samples,
        "coverage_per_cell": coverage,
        "min_quotas_satisfied": min_ok,
    }


def plan_multi_asi_run(
    *,
    count: int = 4,
    seed: int = 42,
    strata_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Build a dry-run Multi-ASI generation plan without executing LLM calls."""
    strata = load_multi_asi_strata(strata_path)
    sampled = sample_multi_asi_strata(strata, count=count, seed=seed)
    return {
        "dry_run": True,
        "schema_version": "2.0",
        "prompt_version": MULTI_ASI_PROMPT_VERSION,
        "count": count,
        "seed": seed,
        "coverage_per_cell": sampled["coverage_per_cell"],
        "min_quotas_satisfied": sampled["min_quotas_satisfied"],
        "planned_samples": sampled["samples"],
    }


def resolve_multi_asi_hypothesis_hook(
    hypothesis_repository: Optional[Any] = None,
) -> dict[str, Any]:
    """
    Documented evidence-based hook for multi_asi parameters.
    No hardcoded influence deltas exist; signal influence on multi_asi parameters
    is permitted ONLY through an 'active' causal_hypothesis approved by a human.
    """
    if hypothesis_repository is None:
        return {}
    active = hypothesis_repository.list_hypotheses(status="active")
    approved_deltas: dict[str, Any] = {}
    for hyp in active:
        links = hypothesis_repository.get_links(str(hyp["id"]))
        for lnk in links:
            if lnk.get("linked_type") == "influence_delta" and str(
                lnk.get("linked_ref") or ""
            ).startswith("multi_asi."):
                approved_deltas[str(lnk["linked_ref"])] = {
                    "hypothesis_id": hyp["id"],
                    "direction": hyp["direction"],
                }
    return approved_deltas
