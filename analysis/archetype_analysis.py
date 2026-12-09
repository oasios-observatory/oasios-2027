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


_MULTI_ASI_CATS: dict[str, tuple[str, ...]] = {
    "number_of_asis": ("one", "two_to_three", "many"),
    "capability_distribution": (
        "one_dominant",
        "roughly_equal",
        "power_law",
        "not_applicable",
    ),
    "inter_asi_alignment": ("aligned", "partial", "misaligned", "not_applicable"),
    "inter_asi_interaction": (
        "cooperative",
        "competitive",
        "mixed",
        "isolated",
        "not_applicable",
    ),
    "control_structure": ("independent", "nested", "not_applicable"),
}


def has_specified_multi_asi(params: dict[str, Any]) -> bool:
    """Return True iff params includes a multi_asi block with number_of_asis != 'not_specified'."""
    m = params.get("multi_asi")
    if not isinstance(m, dict):
        return False
    num = m.get("number_of_asis")
    return isinstance(num, str) and num in ("one", "two_to_three", "many")


def embed_multi_asi_features(params: dict[str, Any]) -> dict[str, float]:
    """One-hot encode specified multi_asi fields for archetype clustering."""
    m = params.get("multi_asi")
    if not isinstance(m, dict) or not has_specified_multi_asi(params):
        return {}
    vec: dict[str, float] = {}
    for fld, opts in _MULTI_ASI_CATS.items():
        val = str(m.get(fld) or "")
        for opt in opts:
            vec[f"multi_asi.{fld}={opt}"] = 1.0 if val == opt else 0.0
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
    base = (
        f"{speed_tag} | {takeoffs.most_common(1)[0][0]} | "
        f"{markets.most_common(1)[0][0]} | {govs.most_common(1)[0][0]}"
    )
    multi_vals = [
        str(r.get("multi_asi.number_of_asis"))
        for r in flat_records
        if r.get("multi_asi.number_of_asis") in ("one", "two_to_three", "many")
    ]
    if multi_vals:
        top_multi = Counter(multi_vals).most_common(1)[0][0]
        asi_tag = "unified" if top_multi == "one" else "multiple independent systems"
        return f"{base} | {asi_tag}"
    return base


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


def _select_k_with_min_size(
    cohort_items: Sequence[dict[str, Any]],
    k_range: Sequence[int],
    seed: int,
    *,
    min_cluster_size: int = 3,
) -> tuple[int, list[int], float, dict[int, float], bool]:
    """Select k maximizing silhouette while preferring all clusters >= min_cluster_size."""
    sil_by_k: dict[int, float] = {}
    valid: list[tuple[float, int, list[int]]] = []
    fallback: list[tuple[float, int, list[int]]] = []
    for cand_k in k_range:
        ca, cs = _run_kmeans(cohort_items, int(cand_k), seed)
        sil_by_k[int(cand_k)] = cs
        counts = Counter(ca)
        if counts and min(counts.values()) >= min_cluster_size:
            valid.append((cs, int(cand_k), ca))
        else:
            fallback.append((cs, int(cand_k), ca))
    if valid:
        best_sil, best_k, best_assign = max(valid, key=lambda t: (t[0], -t[1]))
        return best_k, best_assign, best_sil, sil_by_k, True
    if fallback:
        best_sil, best_k, best_assign = max(fallback, key=lambda t: (t[0], -t[1]))
        return best_k, best_assign, best_sil, sil_by_k, False
    ca, cs = _run_kmeans(cohort_items, 1, seed)
    sil_by_k[1] = cs
    return 1, ca, cs, sil_by_k, len(cohort_items) >= min_cluster_size


def _compute_stability_across_seeds(
    cohort_items: Sequence[dict[str, Any]],
    k_eff: int,
    assignments: Sequence[int],
    seed: int,
) -> float:
    n = len(cohort_items)
    if n < 2 or k_eff < 1:
        return 1.0
    ref_pairs = {
        (i, j): (assignments[i] == assignments[j])
        for i in range(n)
        for j in range(i + 1, n)
    }
    scores: list[float] = []
    for alt_seed in (seed + 1, seed + 2):
        alt_a, _ = _run_kmeans(cohort_items, k_eff, alt_seed)
        agree = sum(
            1 for (i, j), same in ref_pairs.items() if (alt_a[i] == alt_a[j]) == same
        )
        scores.append(agree / max(1, len(ref_pairs)))
    return round(sum(scores) / len(scores), 4) if scores else 1.0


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

    multi_asi_items: list[dict[str, Any]] = []
    excluded_from_multi_asi: list[str] = []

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
            sid = str(sc.get("id") or "")
            if has_specified_multi_asi(params):
                vec = {**embed_parameters(params), **embed_multi_asi_features(params)}
                multi_asi_items.append(
                    {
                        "scenario_id": sid,
                        "title": sc.get("title") or "Untitled",
                        "generation_method": sc.get("generation_method") or "unknown",
                        "parameters": params,
                        "vec": vec,
                        "flat": _flatten_params(params),
                    }
                )
            else:
                excluded_from_multi_asi.append(sid)
                items.append(
                    {
                        "scenario_id": sid,
                        "title": sc.get("title") or "Untitled",
                        "generation_method": sc.get("generation_method") or "unknown",
                        "parameters": params,
                        "vec": embed_parameters(params),
                        "flat": _flatten_params(params),
                    }
                )

    def _cluster_cohort(
        cohort_items: list[dict[str, Any]], *, is_multi: bool
    ) -> dict[str, Any]:
        if not cohort_items:
            return {
                "method": (
                    "k-means (normalized [0,1] + multi_asi features)"
                    if is_multi
                    else "k-means (normalized [0,1] parameter space)"
                ),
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
        cn = len(cohort_items)
        csil_by_k: dict[int, float] = {}
        if k is not None:
            ck_eff = max(1, min(int(k), cn))
            cassign, cbest_sil = _run_kmeans(cohort_items, ck_eff, seed)
            csil_by_k[ck_eff] = cbest_sil
            ck_sel = f"fixed k={ck_eff}"
        elif cn < 3:
            ck_eff = 1
            cassign, cbest_sil = _run_kmeans(cohort_items, ck_eff, seed)
            csil_by_k[ck_eff] = cbest_sil
            ck_sel = "single cluster (n < 3)"
        else:
            cmax_k = min(6, cn - 1)
            ck_eff, cassign, cbest_sil, csil_by_k, met_min = _select_k_with_min_size(
                cohort_items, range(2, cmax_k + 1), seed, min_cluster_size=3
            )
            ck_sel = (
                f"silhouette maximization (min_cluster_size>=3) over k=2..{cmax_k}"
                if met_min
                else f"silhouette maximization over k=2..{cmax_k} (tiny clusters <3 present)"
            )

        cclusters: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for cidx, cit in enumerate(cohort_items):
            cclusters[cassign[cidx]].append(cit)
        carchetypes: list[dict[str, Any]] = []
        cpoints: list[dict[str, Any]] = []
        for ccid, cmembers in sorted(cclusters.items()):
            clabel = _label_archetype([cm["flat"] for cm in cmembers])
            carchetypes.append(
                {
                    "cluster_id": ccid,
                    "label": clabel,
                    "count": len(cmembers),
                    "methods": dict(
                        Counter(cm["generation_method"] for cm in cmembers)
                    ),
                }
            )
            for cm in cmembers:
                cflat = cm["flat"]
                cpoints.append(
                    {
                        "scenario_id": cm["scenario_id"],
                        "title": cm["title"],
                        "generation_method": cm["generation_method"],
                        "archetype": clabel,
                        "horizon_years": cflat.get(
                            "ai_capability_progression.horizon_years", 15
                        ),
                        "productivity_multiplier": cflat.get(
                            "economic_transformation.productivity_multiplier", 3.5
                        ),
                        "alignment_maturity": cflat.get(
                            "alignment_and_control.alignment_maturity", 0.5
                        ),
                    }
                )
        c_stab = _compute_stability_across_seeds(cohort_items, ck_eff, cassign, seed)
        c_tiny = [a["cluster_id"] for a in carchetypes if int(a.get("count", 0)) < 3]
        return {
            "stability_across_seeds": c_stab,
            "tiny_clusters": c_tiny,
            "method": (
                "k-means (normalized [0,1] + multi_asi features)"
                if is_multi
                else "k-means (normalized [0,1] parameter space)"
            ),
            "k": ck_eff,
            "k_selection": ck_sel,
            "silhouette_score": cbest_sil,
            "silhouette_by_k": csil_by_k,
            "archetype_note": None,
            "cluster_count": len(carchetypes),
            "archetypes": carchetypes,
            "points": cpoints,
            "coverage": compute_space_coverage(
                [it["parameters"] for it in cohort_items]
            ),
        }

    multi_asi_res = _cluster_cohort(multi_asi_items, is_multi=True)
    multi_asi_res["excluded_legacy_count"] = len(excluded_from_multi_asi)
    multi_asi_res["excluded_legacy_ids"] = excluded_from_multi_asi

    if not items:
        return {
            "method": "k-means (normalized [0,1] parameter space)",
            "k": 0,
            "k_selection": "n=0 (no legacy scenarios)",
            "silhouette_score": 0.0,
            "silhouette_by_k": {},
            "archetype_note": "No legacy scenarios available for clustering.",
            "cluster_count": 0,
            "archetypes": [],
            "points": [],
            "coverage": compute_space_coverage([]),
            "multi_asi_clustering": multi_asi_res,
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
        ext_cap = min(max(8, n // 3), n - 1)
        upper_k = ext_cap if ext_cap > max_k else max_k
        k_eff, assignments, best_sil, silhouette_by_k, met_min = (
            _select_k_with_min_size(
                items, range(2, upper_k + 1), seed, min_cluster_size=3
            )
        )
        k_selection = (
            f"silhouette maximization (min_cluster_size>=3) over k=2..{upper_k}"
            if met_min
            else f"silhouette maximization over k=2..{upper_k} (tiny clusters <3 present)"
        )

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
    stab_legacy = _compute_stability_across_seeds(items, k_eff, assignments, seed)
    tiny_legacy = [a["cluster_id"] for a in archetypes if int(a.get("count", 0)) < 3]
    return {
        "stability_across_seeds": stab_legacy,
        "tiny_clusters": tiny_legacy,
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
        "multi_asi_clustering": multi_asi_res,
    }
