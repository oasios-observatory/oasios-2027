"""Canonical repository-backed counts, taxonomy mapping, and replicate deduplication."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any, Optional, Sequence

from analysis.multi_asi_helpers import compute_strata_table, summarize_matrix_v2
from core.config_manager import ConfigManager
from parameter_engine.evidence_generator import (
    _CLASSIFICATION_DELTAS,
    _EXPLICIT_NO_DELTA_CATEGORIES,
)
from signal_intelligence.connectors.credibility import ASI_TAXONOMY_CATEGORIES
from signal_intelligence.connectors.source_registry import SourceRegistry

# Single canonical alias table mapping legacy taxonomy labels to the 15-category ASI taxonomy.
LEGACY_TAXONOMY_ALIASES: dict[str, str] = dict(
    ConfigManager(load_environment=False).load_taxonomy()["legacy_aliases"]
)


def resolve_taxonomy_category(category: Optional[str]) -> str:
    """Map any raw or legacy taxonomy category label to its canonical 15-category label or 'unclassified'."""
    raw = str(category or "").strip().lower()
    if not raw:
        return "unclassified"
    if raw in LEGACY_TAXONOMY_ALIASES:
        return LEGACY_TAXONOMY_ALIASES[raw]
    if raw in ASI_TAXONOMY_CATEGORIES or raw == "unclassified":
        return raw
    return "unclassified"


# Single canonical mapping from every 15-category ASI taxonomy label + 'unclassified'
# to its influence-model entry in _CLASSIFICATION_DELTAS or explicit 'none'.
TAXONOMY_INFLUENCE_MAP: dict[str, dict[str, str]] = {
    cat: {
        "taxonomy_category": cat,
        "influence_entry": cat if cat in _CLASSIFICATION_DELTAS else "none",
        "reason": (
            f"Mapped to {len(_CLASSIFICATION_DELTAS[cat])} parameter delta(s)"
            if cat in _CLASSIFICATION_DELTAS
            else (
                "Explicitly mapped to no-delta in influence model"
                if cat in _EXPLICIT_NO_DELTA_CATEGORIES
                else "Not mapped in influence model"
            )
        ),
    }
    for cat in (*ASI_TAXONOMY_CATEGORIES, "unclassified")
}


def summarize_signals_without_effect(
    signals: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    """Count signals whose taxonomy category has no influence-model delta and explain why."""
    by_reason: Counter[str] = Counter()
    by_category: Counter[str] = Counter()
    no_effect_n = 0
    for s in signals:
        cat = str(s.get("classification") or "unclassified").strip().lower()
        info = TAXONOMY_INFLUENCE_MAP.get(cat)
        if info is None or info["influence_entry"] == "none":
            no_effect_n += 1
            by_category[cat] += 1
            reason = (
                "Unclassified (no taxonomy keywords matched)"
                if cat == "unclassified"
                else (info["reason"] if info else "Unmapped category")
            )
            by_reason[reason] += 1
    return {
        "total_signals": len(signals),
        "no_effect_count": no_effect_n,
        "with_effect_count": len(signals) - no_effect_n,
        "by_category": dict(sorted(by_category.items())),
        "by_reason": dict(sorted(by_reason.items())),
    }


def get_canonical_scenario_counts(ctx: Any) -> dict[str, int]:
    """Single canonical function for scenario status counts across all sections."""
    scenarios = ctx.scenarios.get_all()
    total = len(scenarios)
    well_formed = 0
    rejected = 0
    draft = 0
    other = 0
    non_excluded = [sc for sc in scenarios if not sc.get("excluded")]
    total = len(non_excluded)
    for sc in non_excluded:
        st = (
            str(sc.get("status") or sc.get("validation_status") or "draft")
            .strip()
            .lower()
        )
        if st in ("validated", "well-formed", "well_formed"):
            well_formed += 1
        elif st == "rejected":
            rejected += 1
        elif st in ("draft", "pending"):
            draft += 1
        else:
            other += 1
    return {
        "total": total,
        "well_formed": well_formed,
        "rejected": rejected,
        "draft": draft,
        "other": other,
    }


def get_canonical_registry_counts(
    ctx: Any,
    *,
    json_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Single canonical function for deduplicated source registry counts (never exceeds registry size)."""
    reg = SourceRegistry(registry_path=json_path)
    entries = reg.all_entries()
    by_id: dict[str, dict[str, Any]] = {
        sid: {
            "source_id": sid,
            "access_class": e.access_class,
            "reviewed": bool(e.reviewed),
            "terms_url": str(e.terms_url or "").strip(),
            "notes": str(e.notes or "").strip(),
        }
        for sid, e in entries.items()
    }
    if json_path is None and hasattr(ctx, "collection") and ctx.collection is not None:
        for row in ctx.collection.list_source_registry():
            sid = str(row.get("source_id") or "").strip()
            if sid in by_id:
                by_id[sid] = {
                    "source_id": sid,
                    "access_class": str(
                        row.get("access_class") or by_id[sid]["access_class"]
                    ),
                    "reviewed": bool(row.get("reviewed")),
                    "terms_url": str(row.get("terms_url") or "").strip(),
                    "notes": str(row.get("notes") or "").strip(),
                }

    rows = list(by_id.values())
    missing_terms = sum(
        1
        for r in rows
        if r["reviewed"]
        and not (
            r["terms_url"].lower().startswith("http://")
            or r["terms_url"].lower().startswith("https://")
        )
    )
    return {
        "total": len(rows),
        "reviewed": sum(1 for r in rows if r["reviewed"]),
        "unreviewed": sum(1 for r in rows if not r["reviewed"]),
        "open": sum(1 for r in rows if r["access_class"] == "OPEN"),
        "conditional": sum(1 for r in rows if r["access_class"] == "CONDITIONAL"),
        "excluded": sum(1 for r in rows if r["access_class"] == "EXCLUDED"),
        "missing_terms_url": missing_terms,
    }


def get_canonical_matrix_summary(
    *,
    matrix_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Canonical Consistency Matrix v2 summary deduplicating pairs to count unique pairs only."""
    raw = summarize_matrix_v2(matrix_path=matrix_path)
    # Also compute unique pair count directly from YAML/JSON if available
    from parameter_engine.consistency_matrix import _parse_yaml_or_json

    mpath = (
        Path(matrix_path)
        if matrix_path is not None
        else Path("config/consistency_matrix_v2.yaml")
    )
    if not mpath.exists():
        return raw
    parsed = _parse_yaml_or_json(mpath.read_text(encoding="utf-8"))
    unique_pairs: dict[tuple[str, str, str, str], str] = {}
    for p in parsed.get("pairs") or []:
        if not isinstance(p, dict):
            continue
        a = (str(p.get("param_a") or ""), str(p.get("value_a") or ""))
        b = (str(p.get("param_b") or ""), str(p.get("value_b") or ""))
        key = (a[0], a[1], b[0], b[1]) if a <= b else (b[0], b[1], a[0], a[1])
        rating = str(p.get("rating") or "unrated").strip().lower()
        if rating not in ("consistent", "conditional", "inconsistent", "unrated"):
            rating = "unrated"
        unique_pairs[key] = rating

    counts = {
        "consistent": sum(1 for r in unique_pairs.values() if r == "consistent"),
        "conditional": sum(1 for r in unique_pairs.values() if r == "conditional"),
        "inconsistent": sum(1 for r in unique_pairs.values() if r == "inconsistent"),
        "unrated": sum(1 for r in unique_pairs.values() if r == "unrated"),
    }
    total = sum(counts.values())
    raw["counts"] = counts
    raw["unique_total"] = total
    raw["unrated_share"] = (counts["unrated"] / total) if total else 0.0
    return raw


def get_canonical_strata_counts(ctx: Any) -> dict[str, Any]:
    """Single canonical function for Multi-ASI strata observed counts."""
    scenarios = ctx.scenarios.get_all()
    psets = ctx.parameters.get_all()
    pset_by_id = {str(p["id"]): p for p in psets if isinstance(p, dict) and p.get("id")}
    return compute_strata_table(scenarios, pset_by_id)


def deduplicate_replicate_scenarios(
    scenarios: Sequence[dict[str, Any]],
    parameter_sets: Sequence[dict[str, Any]],
    *,
    include_replicates: bool = False,
) -> dict[str, Any]:
    """Flag scenarios with identical parameter sets across repeated seeds and compute effective n."""
    pset_by_id = {
        str(p["id"]): p for p in parameter_sets if isinstance(p, dict) and p.get("id")
    }
    seen_hashes: dict[str, str] = {}
    unique_scenarios: list[dict[str, Any]] = []
    replicate_scenarios: list[dict[str, Any]] = []

    for sc in scenarios:
        pid = str(sc.get("parameter_set_id") or "")
        params = (
            (pset_by_id.get(pid) or {}).get("parameters")
            or sc.get("structured_data")
            or {}
        )
        if isinstance(params, dict) and params:
            blob = json.dumps(params, sort_keys=True, default=str)
            phash = hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]
        else:
            phash = f"id:{sc.get('id') or ''}"

        if phash not in seen_hashes:
            seen_hashes[phash] = str(sc.get("id") or "")
            unique_scenarios.append(sc)
        else:
            replicate_scenarios.append(sc)

    return {
        "raw_n": len(scenarios),
        "effective_n": len(unique_scenarios),
        "replicate_count": len(replicate_scenarios),
        "selected_scenarios": (
            list(scenarios) if include_replicates else unique_scenarios
        ),
        "replicate_ids": [str(s.get("id") or "") for s in replicate_scenarios],
    }


def get_canonical_signal_counts(
    ctx: Any,
    *,
    reviewed_only: bool = True,
) -> dict[str, Any]:
    """Single canonical function for signal and corroboration counts across UI and reports."""
    from signal_intelligence.connectors.credibility import count_corroboration_by_group

    scoped = ctx.signals.get_all(reviewed_only=reviewed_only)
    all_sigs = ctx.signals.get_all(reviewed_only=False)
    reviewed_n = sum(
        1
        for s in all_sigs
        if str(s.get("review_status_at_collection") or "reviewed").strip().lower()
        != "unreviewed"
    )
    unreviewed_n = max(0, len(all_sigs) - reviewed_n)
    corrob_groups = count_corroboration_by_group(scoped)
    corroborated_n = sum(1 for v in corrob_groups.values() if v.get("corroborated"))
    by_cat: Counter[str] = Counter(
        resolve_taxonomy_category(s.get("classification")) for s in scoped
    )
    return {
        "total": len(scoped),
        "all_corpus_total": len(all_sigs),
        "reviewed": reviewed_n,
        "unreviewed": unreviewed_n,
        "corroborated_groups": corroborated_n,
        "corroboration_groups_total": len(corrob_groups),
        "unclassified": int(by_cat.get("unclassified", 0)),
        "by_category": {
            cat: int(by_cat.get(cat, 0))
            for cat in (*ASI_TAXONOMY_CATEGORIES, "unclassified")
        },
    }


def get_canonical_archetype_summary(ctx: Any) -> dict[str, Any]:
    """Single canonical function for archetype clustering summary across UI and reports."""
    from analysis.archetype_analysis import analyze_archetypes

    scenarios = [s for s in ctx.scenarios.get_all() if not s.get("excluded")]
    psets = ctx.parameters.get_all()
    return analyze_archetypes(scenarios, psets)


def get_analysis_population(ctx: Any) -> dict[str, Any]:
    """Return canonical scenario analysis_population stages: total, well_formed, complete_parameters, unique_parameters."""
    scenarios = [s for s in ctx.scenarios.get_all() if not s.get("excluded")]
    psets = ctx.parameters.get_all()
    pset_by_id = {str(p["id"]): p for p in psets if isinstance(p, dict) and p.get("id")}

    well_formed = [
        sc
        for sc in scenarios
        if str(sc.get("status") or sc.get("validation_status") or "draft")
        .strip()
        .lower()
        in ("validated", "well-formed", "well_formed")
    ]

    complete_params: list[dict[str, Any]] = []
    for sc in well_formed:
        pid = str(sc.get("parameter_set_id") or "")
        params = (
            (pset_by_id.get(pid) or {}).get("parameters")
            or sc.get("structured_data")
            or {}
        )
        if isinstance(params, dict) and len(params) >= 4:
            complete_params.append(sc)

    dedup = deduplicate_replicate_scenarios(
        complete_params, psets, include_replicates=False
    )
    unique_params = list(dedup.get("selected_scenarios") or [])

    return {
        "total": len(scenarios),
        "well_formed": len(well_formed),
        "complete_parameters": len(complete_params),
        "unique_parameters": len(unique_params),
        "replicate_count": int(dedup.get("replicate_count") or 0),
        "stage_ids": {
            "total": [str(s.get("id") or "") for s in scenarios],
            "well_formed": [str(s.get("id") or "") for s in well_formed],
            "complete_parameters": [str(s.get("id") or "") for s in complete_params],
            "unique_parameters": [str(s.get("id") or "") for s in unique_params],
        },
    }
