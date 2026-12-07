"""Parent selection, independence overlap checks, and emergence timing extraction."""

from __future__ import annotations

import json
import re
from itertools import combinations
from typing import Any, Optional, Sequence

from analysis.model_filter import is_pinned_model_version

_NARRATIVE_YEAR_RE = re.compile(r"\b(20[2-9]\d|2100)\b")


def _extract_params(
    sc: dict[str, Any], pset_by_id: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    pid = str(sc.get("parameter_set_id") or "")
    if pid and pid in pset_by_id:
        p = pset_by_id[pid].get("parameters")
        if isinstance(p, dict):
            return p
    for key in ("parameters", "structured_data", "assembled_data"):
        val = sc.get(key)
        if isinstance(val, str):
            try:
                val = json.loads(val)
            except Exception:
                val = None
        if isinstance(val, dict) and val:
            return val
    return {}


def _linked_signal_ids(
    sc: dict[str, Any], pset_by_id: dict[str, dict[str, Any]]
) -> set[str]:
    out: set[str] = set()
    for src in (sc, pset_by_id.get(str(sc.get("parameter_set_id") or "")) or {}):
        raw = src.get("linked_signal_ids") or src.get("signal_ids") or []
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except Exception:
                raw = []
        if isinstance(raw, list):
            for x in raw:
                if x is not None:
                    out.add(str(x))
    return out


def compute_signal_overlap(signal_sets: Sequence[set[str]]) -> float:
    """Compute maximum pairwise Jaccard overlap across parent signal sets."""
    if len(signal_sets) < 2:
        return 0.0
    max_j = 0.0
    for a, b in combinations(signal_sets, 2):
        union = a | b
        if not union:
            continue
        j = len(a & b) / len(union)
        if j > max_j:
            max_j = j
    return round(max_j, 6)


def compute_source_overlap(source_sets: Sequence[set[str]]) -> float:
    """Compute maximum pairwise Jaccard overlap across parent source IDs."""
    return compute_signal_overlap(source_sets)


def extract_emergence_timing(
    parents: Sequence[dict[str, Any]],
    pset_by_id: Optional[dict[str, dict[str, Any]]] = None,
    *,
    peers_offset_years: int = 2,
    narrative_extraction_enabled: bool = False,
    model_digest: Optional[str] = None,
    prompt_hash: Optional[str] = None,
) -> dict[str, Any]:
    """
    Read each parent's emergence horizon_years from structured parameters only.
    Marks 'unknown' if unavailable. Narrative-based extraction is off by default;
    if enabled, tags output assessed_by='llm' with model_digest and prompt_hash.
    """
    pmap = pset_by_id or {}
    years: list[Optional[float]] = []
    per_parent: list[dict[str, Any]] = []

    for sc in parents:
        params = _extract_params(sc, pmap)
        hy = (params.get("ai_capability_progression") or {}).get("horizon_years")
        if isinstance(hy, (int, float)) and not isinstance(hy, bool):
            val: Optional[float] = float(hy)
            years.append(val)
            per_parent.append(
                {
                    "parent_id": str(sc.get("id") or ""),
                    "horizon_years": val,
                    "timing_source": "structured_parameters",
                    "assessed_by": "deterministic",
                }
            )
        elif narrative_extraction_enabled:
            narr = str(sc.get("narrative") or "")
            m = _NARRATIVE_YEAR_RE.search(narr)
            extracted = float(int(m.group(1)) - 2026) if m else None
            years.append(extracted)
            per_parent.append(
                {
                    "parent_id": str(sc.get("id") or ""),
                    "horizon_years": extracted if extracted is not None else "unknown",
                    "timing_source": "narrative_extraction",
                    "assessed_by": "llm",
                    "model_digest": model_digest,
                    "prompt_hash": prompt_hash,
                }
            )
        else:
            years.append(None)
            per_parent.append(
                {
                    "parent_id": str(sc.get("id") or ""),
                    "horizon_years": "unknown",
                    "timing_source": "structured_parameters",
                    "assessed_by": "deterministic",
                }
            )

    known = [y for y in years if isinstance(y, (int, float))]
    if len(known) < 2:
        return {
            "offset_years": None,
            "timing_label": "unknown",
            "per_parent": per_parent,
            "assessed_by": "llm" if narrative_extraction_enabled else "deterministic",
            "model_digest": model_digest if narrative_extraction_enabled else None,
            "prompt_hash": prompt_hash if narrative_extraction_enabled else None,
        }

    offset = round(max(known) - min(known), 4)
    label = "peers" if offset <= float(peers_offset_years) else "leader_follower"
    return {
        "offset_years": offset,
        "timing_label": label,
        "per_parent": per_parent,
        "assessed_by": "llm" if narrative_extraction_enabled else "deterministic",
        "model_digest": model_digest if narrative_extraction_enabled else None,
        "prompt_hash": prompt_hash if narrative_extraction_enabled else None,
    }


def validate_parent_group(
    parents: Sequence[dict[str, Any]],
    pset_by_id: dict[str, dict[str, Any]],
    *,
    config: dict[str, Any],
    reuse_counts: Optional[dict[str, int]] = None,
) -> tuple[bool, list[str], dict[str, Any]]:
    """Validate a candidate group of 2 or 3 parents against all configured thresholds."""
    ps_cfg = config.get("parent_selection") or {}
    horizon_window = float(ps_cfg.get("horizon_window_years", 3))
    req_same_schema = bool(ps_cfg.get("require_same_schema_version", True))
    req_pinned = bool(ps_cfg.get("require_pinned_model_digest", True))
    req_status = str(ps_cfg.get("require_status", "well-formed"))
    excl_unreviewed = bool(ps_cfg.get("exclude_unreviewed_import", True))
    max_overlap = float(ps_cfg.get("max_signal_overlap", 0.50))
    max_reuse = int(ps_cfg.get("max_parent_reuse", 3))
    allowed_arities = [
        int(x) for x in (ps_cfg.get("parents_per_composition") or [2, 3])
    ]

    reasons: list[str] = []
    if len(parents) not in allowed_arities:
        reasons.append(f"Parent count {len(parents)} not in allowed {allowed_arities}.")

    reuse_map = reuse_counts or {}
    schemas: set[str] = set()
    digests: set[str] = set()
    horizons: list[float] = []
    sig_sets: list[set[str]] = []

    for sc in parents:
        sid = str(sc.get("id") or "")
        if sc.get("excluded") or sc.get("status") == "excluded":
            reasons.append(f"Parent {sid!r} is excluded.")
        if req_status and str(sc.get("status") or "") != req_status:
            reasons.append(
                f"Parent {sid!r} status {sc.get('status')!r} != required {req_status!r}."
            )
        if excl_unreviewed and (
            sc.get("unreviewed_import")
            or sc.get("generation_method") == "unreviewed_import"
            or sc.get("import_status") == "unreviewed_import"
        ):
            reasons.append(f"Parent {sid!r} has unreviewed_import dependence.")

        if int(reuse_map.get(sid, 0)) >= max_reuse:
            reasons.append(
                f"Parent {sid!r} reached reuse cap ({reuse_map.get(sid, 0)} >= {max_reuse})."
            )

        sv = str(sc.get("schema_version") or "1.0")
        schemas.add(sv)
        dig = sc.get("model_digest")
        if req_pinned and not is_pinned_model_version(dig):
            reasons.append(f"Parent {sid!r} lacks a pinned model_digest ({dig!r}).")
        digests.add(str(dig or ""))

        params = _extract_params(sc, pset_by_id)
        hy = (params.get("ai_capability_progression") or {}).get("horizon_years")
        if isinstance(hy, (int, float)) and not isinstance(hy, bool):
            horizons.append(float(hy))
        sig_sets.append(_linked_signal_ids(sc, pset_by_id))

    if req_same_schema and len(schemas) > 1:
        reasons.append(f"Parents have mismatched schema_versions: {sorted(schemas)}.")
    if req_pinned and len(digests) > 1:
        reasons.append(f"Parents have mismatched model_digests: {sorted(digests)}.")

    horizon_gap = (
        round(max(horizons) - min(horizons), 4) if len(horizons) >= 2 else None
    )
    if horizon_gap is not None and horizon_gap > horizon_window:
        reasons.append(
            f"Horizon gap {horizon_gap} exceeds horizon_window_years={horizon_window}."
        )

    overlap = compute_signal_overlap(sig_sets)
    if overlap > max_overlap:
        reasons.append(
            f"Signal overlap {overlap} exceeds max_signal_overlap={max_overlap}."
        )

    timing_cfg = config.get("emergence_timing") or {}
    timing = extract_emergence_timing(
        parents,
        pset_by_id,
        peers_offset_years=int(timing_cfg.get("peers_offset_years", 2)),
        narrative_extraction_enabled=bool(
            timing_cfg.get("narrative_extraction_enabled", False)
        ),
    )

    meta = {
        "horizon_gap": horizon_gap,
        "overlap": overlap,
        "emergence_offset": timing["offset_years"],
        "timing_label": timing["timing_label"],
        "schemas": sorted(schemas),
        "digests": sorted(digests),
    }
    return len(reasons) == 0, reasons, meta


def select_parent_sets(
    scenarios: Sequence[dict[str, Any]],
    parameter_sets: Sequence[dict[str, Any]],
    *,
    config: dict[str, Any],
    existing_reuse_counts: Optional[dict[str, int]] = None,
    arity: int = 2,
    limit: Optional[int] = None,
) -> dict[str, Any]:
    """Enumerate candidate parent groups, enforcing reuse caps and recording all rejections."""
    pset_by_id = {
        str(p["id"]): p for p in parameter_sets if isinstance(p, dict) and p.get("id")
    }
    reuse = dict(existing_reuse_counts or {})
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    for group in combinations(scenarios, arity):
        if limit is not None and len(accepted) >= limit:
            break
        ok, reasons, meta = validate_parent_group(
            group, pset_by_id, config=config, reuse_counts=reuse
        )
        pids = [str(sc.get("id") or "") for sc in group]
        if ok:
            for pid in pids:
                reuse[pid] = reuse.get(pid, 0) + 1
            accepted.append({"parent_ids": pids, "parents": list(group), "meta": meta})
        else:
            rejected.append({"parent_ids": pids, "reasons": reasons, "meta": meta})

    return {
        "accepted": accepted,
        "rejected": rejected,
        "reuse_counts": reuse,
    }
