"""OASIOS — Scenario Clustering, Archetype Labeling & Empty-Region Discovery."""

from __future__ import annotations

import math
import random
from collections import Counter, defaultdict
from typing import Any, Sequence

from genetic_algorithm.fitness import _DEFAULT_NUMERIC_BOUNDS


def _flatten_params(params: dict[str, Any]) -> dict[str, Any]:
    flat: dict[str, Any] = {}
    for sec, sec_val in params.items():
        if isinstance(sec_val, dict):
            for k, v in sec_val.items():
                flat[f"{sec}.{k}"] = v
        else:
            flat[sec] = sec_val
    return flat


def embed_parameters(params: dict[str, Any]) -> dict[str, float]:
    """Build a normalized [0, 1] numeric feature vector from nested scenario parameters."""
    vec: dict[str, float] = {}
    for (sec, field_name), (low, high) in sorted(_DEFAULT_NUMERIC_BOUNDS.items()):
        raw = (
            (params.get(sec) or {}).get(field_name)
            if isinstance(params.get(sec), dict)
            else None
        )
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            span = high - low
            norm = (float(raw) - low) / span if span > 0 else 0.0
            vec[f"{sec}.{field_name}"] = round(min(1.0, max(0.0, norm)), 6)
    return vec


def _euclidean(a: dict[str, float], b: dict[str, float]) -> float:
    keys = sorted(set(a.keys()) & set(b.keys()))
    if not keys:
        return 0.0
    return math.sqrt(sum((a[k] - b[k]) ** 2 for k in keys) / len(keys))


def _label_archetype(flat_records: Sequence[dict[str, Any]]) -> str:
    if not flat_records:
        return "Unlabeled Archetype"
    horizons = [
        float(r["ai_capability_progression.horizon_years"])
        for r in flat_records
        if isinstance(r.get("ai_capability_progression.horizon_years"), (int, float))
    ]
    mean_h = sum(horizons) / len(horizons) if horizons else 15.0
    takeoffs = Counter(
        str(r.get("asi_emergence.takeoff_speed") or "moderate_years")
        for r in flat_records
    )
    markets = Counter(
        str(r.get("technological_concentration.market_structure") or "oligopoly")
        for r in flat_records
    )
    govs = Counter(
        str(r.get("governance_regime.regulatory_model") or "national_licensing")
        for r in flat_records
    )
    speed_tag = (
        "Fast" if mean_h <= 10 else ("Gradual" if mean_h >= 22 else "Medium-Horizon")
    )
    return (
        f"{speed_tag} | {takeoffs.most_common(1)[0][0]} | "
        f"{markets.most_common(1)[0][0]} | {govs.most_common(1)[0][0]}"
    )


def compute_space_coverage(
    parameter_records: Sequence[dict[str, Any]],
    *,
    bins: int = 4,
) -> dict[str, Any]:
    """Measure coverage of the parameter possibility space and highlight empty regions."""
    flat_list = [_flatten_params(p) for p in parameter_records]
    horizon_bins = ["1-12y", "13-25y", "26-38y", "39-50y"][:bins]
    takeoff_cats = [
        "acute_days",
        "rapid_months",
        "moderate_years",
        "gradual_decades",
        "soft_multi_decade",
    ]

    occupied: Counter[tuple[str, str]] = Counter()
    for flat in flat_list:
        h = flat.get("ai_capability_progression.horizon_years")
        if isinstance(h, (int, float)):
            if h <= 12:
                hb = "1-12y"
            elif h <= 25:
                hb = "13-25y"
            elif h <= 38:
                hb = "26-38y"
            else:
                hb = "39-50y"
        else:
            hb = "13-25y"
        tk = str(flat.get("asi_emergence.takeoff_speed") or "moderate_years")
        occupied[(hb, tk)] += 1

    all_cells = [(hb, tk) for hb in horizon_bins for tk in takeoff_cats]
    empty_regions = [
        {"horizon_band": hb, "takeoff_speed": tk}
        for (hb, tk) in all_cells
        if occupied[(hb, tk)] == 0
    ]
    covered_count = len(all_cells) - len(empty_regions)
    coverage_ratio = round(covered_count / max(1, len(all_cells)), 4)

    return {
        "total_cells": len(all_cells),
        "covered_cells": covered_count,
        "coverage_ratio": coverage_ratio,
        "empty_regions": empty_regions,
    }


def underexplored_region_bonus(
    individual: dict[str, Any],
    empty_regions: Sequence[dict[str, str]],
) -> float:
    """Return 1.0 if individual falls inside an underexplored/empty region, else 0.0."""
    if not empty_regions:
        return 0.0
    flat = _flatten_params(individual)
    h = flat.get("ai_capability_progression.horizon_years")
    tk = str(flat.get("asi_emergence.takeoff_speed") or "")
    if isinstance(h, (int, float)):
        hb = (
            "1-12y"
            if h <= 12
            else ("13-25y" if h <= 25 else ("26-38y" if h <= 38 else "39-50y"))
        )
    else:
        return 0.0
    for reg in empty_regions:
        if reg.get("horizon_band") == hb and reg.get("takeoff_speed") == tk:
            return 1.0
    return 0.0


def _run_kmeans(
    items: Sequence[dict[str, Any]], k_val: int, seed: int
) -> tuple[list[int], float]:
    n = len(items)
    k_eff = max(1, min(k_val, n))
    rng = random.Random(seed)
    centroids = [dict(items[i]["vec"]) for i in rng.sample(range(n), k=k_eff)]
    assignments = [0] * n
    for _ in range(15):
        changed = False
        for idx, it in enumerate(items):
            best_c = min(
                range(k_eff), key=lambda c: _euclidean(it["vec"], centroids[c])
            )
            if assignments[idx] != best_c:
                assignments[idx] = best_c
                changed = True
        for c in range(k_eff):
            members = [items[i]["vec"] for i, a in enumerate(assignments) if a == c]
            if members:
                all_keys = sorted({key for m in members for key in m.keys()})
                centroids[c] = {
                    key: sum(m.get(key, 0.0) for m in members) / len(members)
                    for key in all_keys
                }
        if not changed:
            break

    # Compute mean silhouette score when k_eff >= 2 and n > k_eff
    unique_clusters = {a for a in assignments}
    if len(unique_clusters) < 2 or n <= len(unique_clusters):
        return assignments, 0.0

    sil_vals: list[float] = []
    for i in range(n):
        c_i = assignments[i]
        same = [j for j in range(n) if j != i and assignments[j] == c_i]
        a_i = (
            sum(_euclidean(items[i]["vec"], items[j]["vec"]) for j in same) / len(same)
            if same
            else 0.0
        )
        b_i = float("inf")
        for c_other in unique_clusters:
            if c_other == c_i:
                continue
            others = [j for j in range(n) if assignments[j] == c_other]
            if others:
                dist = sum(
                    _euclidean(items[i]["vec"], items[j]["vec"]) for j in others
                ) / len(others)
                if dist < b_i:
                    b_i = dist
        if not math.isfinite(b_i) or max(a_i, b_i) <= 1e-12:
            sil_vals.append(0.0)
        else:
            sil_vals.append((b_i - a_i) / max(a_i, b_i))
    mean_sil = sum(sil_vals) / len(sil_vals) if sil_vals else 0.0
    return assignments, round(mean_sil, 4)


def analyze_archetypes(
    scenarios: Sequence[dict[str, Any]],
    parameter_sets: Sequence[dict[str, Any]],
    *,
    k: int | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Cluster parameter/scenario records into archetypes and compute space coverage."""
    pset_by_id = {
        str(p["id"]): p for p in parameter_sets if isinstance(p, dict) and p.get("id")
    }
    items: list[dict[str, Any]] = []

    for sc in scenarios:
        if not isinstance(sc, dict):
            continue
        p_id = str(sc.get("parameter_set_id") or "")
        params = (
            (pset_by_id.get(p_id) or {}).get("parameters")
            or sc.get("structured_data")
            or {}
        )
        if isinstance(params, dict) and params:
            items.append(
                {
                    "scenario_id": str(sc.get("id") or ""),
                    "title": sc.get("title") or "Untitled",
                    "generation_method": sc.get("generation_method") or "unknown",
                    "parameters": params,
                    "vec": embed_parameters(params),
                    "flat": _flatten_params(params),
                }
            )

    if not items:
        return {
            "method": "k-means (normalized [0,1] parameter space)",
            "k": 0,
            "k_selection": "n=0 (no scenarios)",
            "silhouette_score": 0.0,
            "silhouette_by_k": {},
            "archetype_note": "No scenarios available for clustering.",
            "cluster_count": 0,
            "archetypes": [],
            "points": [],
            "coverage": compute_space_coverage([]),
        }

    n = len(items)
    silhouette_by_k: dict[int, float] = {}
    if k is not None:
        k_eff = max(1, min(int(k), n))
        assignments, best_sil = _run_kmeans(items, k_eff, seed)
        silhouette_by_k[k_eff] = best_sil
        k_selection = f"fixed k={k_eff}"
    elif n < 3:
        k_eff = 1
        assignments, best_sil = _run_kmeans(items, k_eff, seed)
        silhouette_by_k[k_eff] = best_sil
        k_selection = "single cluster (n < 3)"
    else:
        max_k = min(6, n - 1)
        best_k = 2
        best_sil = -2.0
        best_assign = [0] * n
        for cand_k in range(2, max_k + 1):
            cand_assign, cand_sil = _run_kmeans(items, cand_k, seed)
            silhouette_by_k[cand_k] = cand_sil
            if cand_sil > best_sil:
                best_sil = cand_sil
                best_k = cand_k
                best_assign = cand_assign
        ext_cap = min(max(8, n // 3), n - 1)
        final_max_k = max_k
        if best_k == max_k and ext_cap > max_k:
            for cand_k in range(max_k + 1, ext_cap + 1):
                cand_assign, cand_sil = _run_kmeans(items, cand_k, seed)
                silhouette_by_k[cand_k] = cand_sil
                if cand_sil > best_sil:
                    best_sil = cand_sil
                    best_k = cand_k
                    best_assign = cand_assign
            final_max_k = ext_cap
            k_selection = f"silhouette maximization over k=2..{final_max_k} (extended)"
        else:
            k_selection = f"silhouette maximization over k=2..{final_max_k}"
        k_eff = best_k
        assignments = best_assign

    clusters: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for idx, it in enumerate(items):
        clusters[assignments[idx]].append(it)

    archetypes: list[dict[str, Any]] = []
    points: list[dict[str, Any]] = []
    for cid, members in sorted(clusters.items()):
        label = _label_archetype([m["flat"] for m in members])
        archetypes.append(
            {
                "cluster_id": cid,
                "label": label,
                "count": len(members),
                "methods": dict(Counter(m["generation_method"] for m in members)),
            }
        )
        for m in members:
            flat = m["flat"]
            points.append(
                {
                    "scenario_id": m["scenario_id"],
                    "title": m["title"],
                    "generation_method": m["generation_method"],
                    "archetype": label,
                    "horizon_years": flat.get(
                        "ai_capability_progression.horizon_years", 15
                    ),
                    "productivity_multiplier": flat.get(
                        "economic_transformation.productivity_multiplier", 3.5
                    ),
                    "alignment_maturity": flat.get(
                        "alignment_and_control.alignment_maturity", 0.5
                    ),
                }
            )

    notes: list[str] = []
    if best_sil < 0.5:
        notes.append(f"low silhouette ({best_sil} < 0.5)")
    small_clusters = [a for a in archetypes if int(a.get("count", 0)) < 3]
    if small_clusters:
        notes.append(f"{len(small_clusters)} cluster(s) have < 3 scenarios")
    archetype_note = "; ".join(notes) if notes else None

    coverage = compute_space_coverage([it["parameters"] for it in items])
    return {
        "method": "k-means (normalized [0,1] parameter space)",
        "k": k_eff,
        "k_selection": k_selection,
        "silhouette_score": best_sil,
        "silhouette_by_k": silhouette_by_k,
        "archetype_note": archetype_note,
        "cluster_count": len(archetypes),
        "archetypes": archetypes,
        "points": points,
        "coverage": coverage,
    }
