"""Parameter-space and narrative diversity metrics with bootstrap confidence intervals."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from itertools import combinations
from pathlib import Path
from typing import Any, Optional, Sequence

import numpy as np

from genetic_algorithm.fitness import FitnessEvaluator
from parameter_engine.consistency_matrix import load_consistency_matrix
from parameter_engine.speculative_generator import SpeculativeParameterGenerator


def filter_scenarios_by_schema(
    scenarios: Sequence[dict[str, Any]],
    *,
    schema_version: str = "1.0",
    include_multi_asi: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Filter scenarios to a single schema_version unless include_multi_asi=True."""
    if include_multi_asi:
        versions = sorted({str(s.get("schema_version") or "1.0") for s in scenarios})
        return list(scenarios), {
            "include_multi_asi": True,
            "excluded_other_schema_count": 0,
            "schema_versions_present": versions,
            "mixed_schema_warning": len(versions) > 1,
            "header_note": "Including all schema_versions (--include-multi-asi enabled).",
        }
    kept = [
        s for s in scenarios if str(s.get("schema_version") or "1.0") == schema_version
    ]
    excluded_cnt = len(scenarios) - len(kept)
    return kept, {
        "include_multi_asi": False,
        "target_schema_version": schema_version,
        "excluded_other_schema_count": excluded_cnt,
        "schema_versions_present": [schema_version] if kept else [],
        "mixed_schema_warning": False,
        "header_note": (
            f"Excluding schema_version != {schema_version!r} by default "
            f"({excluded_cnt} excluded; pass --include-multi-asi to include)."
        ),
    }


def _extract_params(sc: dict[str, Any]) -> dict[str, Any]:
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


def _vectorize_params(param_dicts: Sequence[dict[str, Any]]) -> np.ndarray:
    """Convert parameter dicts to a deterministic numeric + one-hot matrix."""
    if not param_dicts:
        return np.zeros((0, 0), dtype=float)
    num_paths: set[tuple[str, str]] = set()
    cat_vals: dict[tuple[str, str], set[str]] = {}
    for p in param_dicts:
        for sec, sec_obj in p.items():
            if not isinstance(sec_obj, dict):
                continue
            for fld, val in sec_obj.items():
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    num_paths.add((sec, fld))
                elif isinstance(val, str) and val != "not_specified":
                    cat_vals.setdefault((sec, fld), set()).add(val)

    sorted_nums = sorted(num_paths)
    sorted_cats = [(k, sorted(v)) for k, v in sorted(cat_vals.items())]
    cols = len(sorted_nums) + sum(len(vs) for _, vs in sorted_cats)
    if cols == 0:
        return np.zeros((len(param_dicts), 1), dtype=float)

    mat = np.zeros((len(param_dicts), cols), dtype=float)
    for row_idx, p in enumerate(param_dicts):
        c = 0
        for sec, fld in sorted_nums:
            v = (p.get(sec) or {}).get(fld, 0.0)
            mat[row_idx, c] = (
                float(v)
                if isinstance(v, (int, float)) and not isinstance(v, bool)
                else 0.0
            )
            c += 1
        for (sec, fld), vals in sorted_cats:
            v = str((p.get(sec) or {}).get(fld, ""))
            for opt in vals:
                mat[row_idx, c] = 1.0 if v == opt else 0.0
                c += 1
    return mat


def _effective_archetypes(mat: np.ndarray, *, max_k: int = 5, seed: int = 42) -> float:
    n = mat.shape[0]
    if n == 0:
        return 0.0
    unique_rows = np.unique(np.round(mat, 8), axis=0)
    if len(unique_rows) <= 1:
        return 1.0
    k = min(max_k, len(unique_rows))
    rng = np.random.default_rng(seed)
    centroids = unique_rows[rng.choice(len(unique_rows), size=k, replace=False)].copy()
    labels = np.zeros(n, dtype=int)
    for _ in range(15):
        dists = np.linalg.norm(mat[:, None, :] - centroids[None, :, :], axis=2)
        new_labels = np.argmin(dists, axis=1)
        if np.array_equal(new_labels, labels):
            break
        labels = new_labels
        for j in range(k):
            mask = labels == j
            if np.any(mask):
                centroids[j] = np.mean(mat[mask], axis=0)
    counts = np.bincount(labels, minlength=k)
    probs = counts[counts > 0] / float(n)
    entropy = -float(np.sum(probs * np.log(probs)))
    return round(float(math.exp(entropy)), 4)


def _pc_grid_occupancy(mat: np.ndarray, *, bins: int = 5) -> dict[str, Any]:
    n = mat.shape[0]
    if n <= 1 or mat.shape[1] == 0:
        return {
            "occupied": 1 if n >= 1 else 0,
            "total": bins * bins,
            "pc_bounds": [[0.0, 0.0], [0.0, 0.0]],
        }
    std = np.std(mat, axis=0)
    keep = std > 1e-12
    if not np.any(keep):
        return {
            "occupied": 1,
            "total": bins * bins,
            "pc_bounds": [[0.0, 0.0], [0.0, 0.0]],
        }
    z = (mat[:, keep] - np.mean(mat[:, keep], axis=0)) / std[keep]
    u, s, _ = np.linalg.svd(z, full_matrices=False)
    pc1 = u[:, 0] * s[0]
    pc2 = u[:, 1] * s[1] if u.shape[1] > 1 else np.zeros(n, dtype=float)

    def _bin_vec(v: np.ndarray) -> tuple[np.ndarray, list[float]]:
        lo, hi = float(np.min(v)), float(np.max(v))
        if hi - lo <= 1e-12:
            return np.zeros(len(v), dtype=int), [lo, hi]
        scaled = np.clip(((v - lo) / (hi - lo)) * bins, 0, bins - 1e-9).astype(int)
        return scaled, [round(lo, 4), round(hi, 4)]

    b1, bnd1 = _bin_vec(pc1)
    b2, bnd2 = _bin_vec(pc2)
    cells = {(int(b1[i]), int(b2[i])) for i in range(n)}
    return {"occupied": len(cells), "total": bins * bins, "pc_bounds": [bnd1, bnd2]}


def _pair_grid_occupied_mean(
    mat: np.ndarray, *, bins: int = 5, max_cols: int = 8
) -> float:
    n, d = mat.shape
    if n <= 1 or d < 2:
        return 1.0 if n >= 1 else 0.0
    cols = min(d, max_cols)
    sub = mat[:, :cols]
    occ_counts: list[int] = []
    for c1, c2 in combinations(range(cols), 2):

        def _b(v: np.ndarray) -> np.ndarray:
            lo, hi = float(np.min(v)), float(np.max(v))
            if hi - lo <= 1e-12:
                return np.zeros(len(v), dtype=int)
            return np.clip(((v - lo) / (hi - lo)) * bins, 0, bins - 1e-9).astype(int)

        b1, b2 = _b(sub[:, c1]), _b(sub[:, c2])
        occ_counts.append(len({(int(b1[i]), int(b2[i])) for i in range(n)}))
    return round(float(np.mean(occ_counts)) if occ_counts else 1.0, 4)


def _jaccard(a: set[Any], b: set[Any]) -> float:
    if not a and not b:
        return 0.0
    return float(len(a & b) / len(a | b))


def _narrative_diversity(scenarios: Sequence[dict[str, Any]]) -> dict[str, Any]:
    n = len(scenarios)
    if n == 0:
        return {
            "distinct_title_count": 0,
            "distinct_title_ratio": 0.0,
            "title_pattern_repetition": 0.0,
            "wild_card_overlap": 0.0,
            "repeated_invented_names": 0,
            "mean_pairwise_summary_ngram_overlap": 0.0,
        }

    titles = [str(s.get("title") or "").strip() for s in scenarios]
    non_empty_titles = [t for t in titles if t]
    distinct_titles = len(set(non_empty_titles))
    title_ratio = (
        round(distinct_titles / len(non_empty_titles), 4) if non_empty_titles else 0.0
    )

    prefixes = [
        " ".join(re.findall(r"[a-z0-9]+", t.lower())[:3]) for t in non_empty_titles
    ]
    pref_counts = Counter(p for p in prefixes if p)
    repeated_prefixes = sum(c for c in pref_counts.values() if c > 1)
    title_pattern_rep = (
        round(repeated_prefixes / len(non_empty_titles), 4) if non_empty_titles else 0.0
    )

    # Wild-card overlap
    wc_sets: list[set[str]] = []
    for s in scenarios:
        sd = s.get("structured_data")
        if isinstance(sd, str):
            try:
                sd = json.loads(sd)
            except Exception:
                sd = {}
        wcs = sd.get("wild_cards") if isinstance(sd, dict) else None
        if isinstance(wcs, list):
            wc_sets.append({str(x).strip().lower() for x in wcs if str(x).strip()})
        else:
            wc_sets.append(set())
    wc_overlaps = [
        _jaccard(wc_sets[i], wc_sets[j])
        for i, j in combinations(range(n), 2)
        if (wc_sets[i] or wc_sets[j])
    ]
    wc_overlap_mean = round(float(np.mean(wc_overlaps)) if wc_overlaps else 0.0, 4)

    # Repeated invented/proper-noun names across scenarios
    _STOP = {
        "The",
        "This",
        "That",
        "With",
        "From",
        "Into",
        "Over",
        "Under",
        "Scenario",
        "System",
        "Global",
    }
    name_doc_counts: Counter[str] = Counter()
    for s in scenarios:
        blob = f"{s.get('title') or ''} {s.get('summary') or ''}"
        tokens = set(re.findall(r"\b[A-Z][a-zA-Z]{3,}\b", blob)) - _STOP
        for tok in tokens:
            name_doc_counts[tok] += 1
    repeated_names = sum(1 for c in name_doc_counts.values() if c >= 2)

    # Mean pairwise 3-gram overlap of summaries
    ngram_sets: list[set[tuple[str, ...]]] = []
    for s in scenarios:
        words = re.findall(r"[a-z0-9]+", str(s.get("summary") or "").lower())
        if len(words) >= 3:
            ngram_sets.append({tuple(words[k : k + 3]) for k in range(len(words) - 2)})
        else:
            ngram_sets.append(set(tuple(words[k : k + 1]) for k in range(len(words))))
    ng_overlaps = [
        _jaccard(ngram_sets[i], ngram_sets[j])
        for i, j in combinations(range(n), 2)
        if (ngram_sets[i] or ngram_sets[j])
    ]
    ng_mean = round(float(np.mean(ng_overlaps)) if ng_overlaps else 0.0, 4)

    return {
        "distinct_title_count": distinct_titles,
        "distinct_title_ratio": title_ratio,
        "title_pattern_repetition": title_pattern_rep,
        "wild_card_overlap": wc_overlap_mean,
        "repeated_invented_names": repeated_names,
        "mean_pairwise_summary_ngram_overlap": ng_mean,
    }


def _point_metrics(
    scenarios: Sequence[dict[str, Any]],
    *,
    grid_bins: int = 5,
    seed: int = 42,
) -> dict[str, Any]:
    params = [_extract_params(s) for s in scenarios]
    evaluator = FitnessEvaluator()
    n = len(params)
    if n >= 2:
        dists = [
            evaluator.gower_distance(params[i], params[j])
            for i, j in combinations(range(n), 2)
        ]
        mean_gower = round(float(np.mean(dists)), 6)
    else:
        mean_gower = 0.0

    mat = _vectorize_params(params)
    pc_grid = _pc_grid_occupancy(mat, bins=grid_bins)
    pair_occ = _pair_grid_occupied_mean(mat, bins=grid_bins)
    eff_arch = _effective_archetypes(mat, seed=seed)
    narr = _narrative_diversity(scenarios)

    return {
        "mean_pairwise_gower": mean_gower,
        "pc_grid_occupied": pc_grid["occupied"],
        "pc_grid_total": pc_grid["total"],
        "pair_grid_occupied_mean": pair_occ,
        "effective_archetypes": eff_arch,
        "grid_definition": {
            "pc_bins": grid_bins,
            "pair_bins": grid_bins,
            "pc_bounds": pc_grid["pc_bounds"],
        },
        **narr,
    }


DEFAULT_MIN_CI_N = 20


def compute_diversity_metrics(
    scenarios: Sequence[dict[str, Any]],
    *,
    n_bootstrap: int = 200,
    seed: int = 42,
    grid_bins: int = 5,
    min_ci_n: int = DEFAULT_MIN_CI_N,
) -> dict[str, Any]:
    """Compute parameter and narrative diversity metrics with deterministic bootstrap 95% CIs."""
    n = len(scenarios)
    point = _point_metrics(scenarios, grid_bins=grid_bins, seed=seed)
    numeric_keys = [
        "mean_pairwise_gower",
        "pc_grid_occupied",
        "pair_grid_occupied_mean",
        "effective_archetypes",
        "distinct_title_ratio",
        "title_pattern_repetition",
        "wild_card_overlap",
        "mean_pairwise_summary_ngram_overlap",
    ]

    ci: dict[str, dict[str, Any]] = {}
    ci_suppressed = n < max(1, int(min_ci_n)) or n <= 1 or n_bootstrap <= 0
    if ci_suppressed:
        reason = "n too small for an interval"
        for k in numeric_keys:
            val = round(float(point[k]), 6)
            ci[k] = {
                "mean": val,
                "ci_low": None,
                "ci_high": None,
                "suppressed": True,
                "suppression_reason": reason,
            }
    else:
        rng = np.random.default_rng(seed)
        samples: dict[str, list[float]] = {k: [] for k in numeric_keys}
        for b in range(n_bootstrap):
            idx = rng.integers(0, n, size=n)
            boot_sc = [scenarios[int(i)] for i in idx]
            bm = _point_metrics(boot_sc, grid_bins=grid_bins, seed=seed + b + 1)
            for k in numeric_keys:
                samples[k].append(float(bm[k]))
        for k in numeric_keys:
            arr = np.array(samples[k], dtype=float)
            ci[k] = {
                "mean": round(float(np.mean(arr)), 6),
                "ci_low": round(float(np.percentile(arr, 2.5)), 6),
                "ci_high": round(float(np.percentile(arr, 97.5)), 6),
                "suppressed": False,
            }

    return {
        "n": n,
        "seed": seed,
        "n_bootstrap": n_bootstrap,
        "min_ci_n": int(min_ci_n),
        "ci_suppressed": ci_suppressed,
        "metrics": point,
        "confidence_intervals": ci,
    }


def compare_matrix_before_and_after(
    seeds: Sequence[int],
    *,
    matrix_path: str | Path = Path("config/consistency_matrix.yaml"),
    conditional_probability: Optional[float] = None,
    n_bootstrap: int = 100,
    seed: int = 42,
    min_ci_n: int = DEFAULT_MIN_CI_N,
) -> dict[str, Any]:
    """Compare diversity of parameter sets sampled without vs with the consistency matrix on matched seeds."""
    matrix = load_consistency_matrix(matrix_path)
    gen = SpeculativeParameterGenerator()

    without_items = [
        {
            "title": f"Unconstrained #{i}",
            "summary": "",
            "parameters": gen.generate_parameters(random_seed=int(s)),
        }
        for i, s in enumerate(seeds)
    ]
    with_items = [
        {
            "title": f"Matrix #{i}",
            "summary": "",
            "parameters": gen.generate_parameters(
                random_seed=int(s),
                consistency_matrix=str(matrix_path),
                conditional_probability=conditional_probability,
            ),
        }
        for i, s in enumerate(seeds)
    ]

    before = compute_diversity_metrics(
        without_items, n_bootstrap=n_bootstrap, seed=seed, min_ci_n=min_ci_n
    )
    after = compute_diversity_metrics(
        with_items, n_bootstrap=n_bootstrap, seed=seed, min_ci_n=min_ci_n
    )

    deltas: dict[str, float] = {}
    for k in before["confidence_intervals"]:
        deltas[k] = round(
            float(after["metrics"][k]) - float(before["metrics"][k]),
            6,
        )

    return {
        "n_seeds": len(seeds),
        "matrix_version": matrix.version,
        "without_matrix": before,
        "with_matrix": after,
        "deltas": deltas,
        "tradeoff_note": (
            "Enforcing the morphological consistency matrix excludes parameter combinations and reduces "
            "parameter-space diversity; this report states the observed change without judging a drop good or bad."
        ),
    }
