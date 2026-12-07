"""Session 21: Multi-ASI controlled cell comparison and exploration summary."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from typing import Any, Optional, Sequence

import numpy as np

from analysis.archetype_analysis import embed_parameters
from analysis.diversity import _effective_archetypes, _vectorize_params
from genetic_algorithm.fitness import FitnessEvaluator
from parameter_engine.consistency_matrix import ConsistencyMatrix
from validation.consistency_validator import ConsistencyValidator

EXPLORATION_LABEL = (
    "exploratory, conditional on the matrix, prompt and model, which are assumptions"
)
SAMPLING_QUOTA_LINE = "The share of scenarios in each configuration reflects sampling quotas, not likelihood."


class MultiAsiComparisonError(ValueError):
    """Raised when configuration cells fail matched-condition or minimum-n checks."""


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


def _cell_key(sc: dict[str, Any], params: dict[str, Any]) -> str:
    if sc.get("stratum_id"):
        return str(sc["stratum_id"])
    m = params.get("multi_asi") if isinstance(params.get("multi_asi"), dict) else {}
    num = str(m.get("number_of_asis") or "not_specified")
    inter = str(m.get("inter_asi_interaction") or "not_applicable")
    return f"{num}:{inter}"


def _bootstrap_diff_ci(
    a: Sequence[float],
    b: Sequence[float],
    *,
    n_boot: int = 200,
    seed: int = 42,
) -> tuple[float, list[float]]:
    if not a or not b:
        return 0.0, [0.0, 0.0]
    arr_a = np.asarray(a, dtype=float)
    arr_b = np.asarray(b, dtype=float)
    diff = float(np.mean(arr_a) - np.mean(arr_b))
    rng = np.random.default_rng(seed)
    boots = np.empty(n_boot, dtype=float)
    for i in range(n_boot):
        sa = rng.choice(arr_a, size=len(arr_a), replace=True)
        sb = rng.choice(arr_b, size=len(arr_b), replace=True)
        boots[i] = float(np.mean(sa) - np.mean(sb))
    return round(diff, 6), [
        round(float(np.percentile(boots, 2.5)), 6),
        round(float(np.percentile(boots, 97.5)), 6),
    ]


def _cohens_d(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) < 2 or len(b) < 2:
        return 0.0
    arr_a = np.asarray(a, dtype=float)
    arr_b = np.asarray(b, dtype=float)
    var_a = float(np.var(arr_a, ddof=1))
    var_b = float(np.var(arr_b, ddof=1))
    pooled = math.sqrt(
        ((len(a) - 1) * var_a + (len(b) - 1) * var_b) / (len(a) + len(b) - 2)
    )
    if pooled <= 1e-12:
        return 0.0
    return round(float((np.mean(arr_a) - np.mean(arr_b)) / pooled), 6)


def compare_multi_asi_cells(
    scenarios: Sequence[dict[str, Any]],
    parameter_sets: Sequence[dict[str, Any]] = (),
    *,
    min_per_cell: int = 30,
    matrix: Optional[ConsistencyMatrix] = None,
    validator: Optional[ConsistencyValidator] = None,
    n_bootstrap: int = 200,
    seed: int = 42,
) -> dict[str, Any]:
    """
    Compare Multi-ASI configuration cells under matched snapshot, seeds, and model digest.
    Raises MultiAsiComparisonError if cells differ on controls or have fewer than min_per_cell.
    """
    pset_by_id = {
        str(p["id"]): p for p in parameter_sets if isinstance(p, dict) and p.get("id")
    }
    cells: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = defaultdict(list)

    for sc in scenarios:
        if not isinstance(sc, dict):
            continue
        params = _extract_params(sc, pset_by_id)
        m = (
            params.get("multi_asi")
            if isinstance(params.get("multi_asi"), dict)
            else None
        )
        if not m or m.get("number_of_asis") == "not_specified":
            continue
        cells[_cell_key(sc, params)].append((sc, params))

    if len(cells) < 2:
        raise MultiAsiComparisonError(
            f"At least 2 non-empty multi_asi cells are required for comparison (found {len(cells)})."
        )

    # Check minimum n and matched snapshot_id, model_digest, and seeds across cells
    cell_snapshots: dict[str, set[str]] = {}
    cell_digests: dict[str, set[str]] = {}
    cell_seeds: dict[str, list[int]] = {}

    for cname, pairs in sorted(cells.items()):
        if len(pairs) < min_per_cell:
            raise MultiAsiComparisonError(
                f"Cell {cname!r} has {len(pairs)} scenarios, below minimum {min_per_cell}."
            )
        snaps = {str(sc.get("snapshot_id") or "") for sc, _ in pairs}
        digests = {str(sc.get("model_digest") or "") for sc, _ in pairs}
        seeds_list = sorted(
            int(sc["random_seed"])
            for sc, _ in pairs
            if sc.get("random_seed") is not None
        )
        if len(snaps) != 1 or "" in snaps:
            raise MultiAsiComparisonError(
                f"Cell {cname!r} does not have a single non-empty snapshot_id: {sorted(snaps)}."
            )
        if len(digests) != 1 or "" in digests:
            raise MultiAsiComparisonError(
                f"Cell {cname!r} does not have a single pinned model_digest: {sorted(digests)}."
            )
        cell_snapshots[cname] = snaps
        cell_digests[cname] = digests
        cell_seeds[cname] = seeds_list

    ref_name = sorted(cells.keys())[0]
    for cname in sorted(cells.keys())[1:]:
        if cell_snapshots[cname] != cell_snapshots[ref_name]:
            raise MultiAsiComparisonError(
                f"Snapshot mismatch between {ref_name!r} ({cell_snapshots[ref_name]}) and {cname!r} ({cell_snapshots[cname]})."
            )
        if cell_digests[cname] != cell_digests[ref_name]:
            raise MultiAsiComparisonError(
                f"Model digest mismatch between {ref_name!r} ({cell_digests[ref_name]}) and {cname!r} ({cell_digests[cname]})."
            )
        if cell_seeds[cname] != cell_seeds[ref_name]:
            raise MultiAsiComparisonError(
                f"Seed mismatch between {ref_name!r} and {cname!r}; cells must use identical seeds."
            )

    ev = FitnessEvaluator()
    cv = validator or ConsistencyValidator()

    cell_metrics: dict[str, dict[str, Any]] = {}
    cell_param_vectors: dict[str, dict[str, list[float]]] = {}
    cell_contradictions: dict[str, list[float]] = {}
    cell_coherence: dict[str, list[float]] = {}

    for cname, pairs in sorted(cells.items()):
        p_list = [p for _, p in pairs]
        # Pairwise Gower diversity
        g_dists: list[float] = []
        for i in range(len(p_list)):
            for j in range(i + 1, len(p_list)):
                g_dists.append(ev.gower_distance(p_list[i], p_list[j]))
        mat = _vectorize_params(p_list)
        eff_arch = _effective_archetypes(mat, seed=seed)

        # Coherence under matrix (if provided) and narrative contradiction rate
        coh_flags: list[float] = []
        contra_flags: list[float] = []
        norm_by_key: dict[str, list[float]] = defaultdict(list)

        for sc, p in pairs:
            if matrix is not None:
                coh_flags.append(
                    1.0 if matrix.evaluate_parameters(p)["is_consistent"] else 0.0
                )
            vres = cv.validate(sc, parameters=p)
            has_contra = any(
                iss.code
                in ("MULTI_ASI_CONTRADICTION", "MULTI_ASI_CARDINALITY_MISMATCH")
                for iss in vres.issues
            )
            contra_flags.append(1.0 if has_contra else 0.0)
            for k, v in embed_parameters(p).items():
                norm_by_key[k].append(float(v))

        norm_summary = {
            k: {
                "mean": round(float(np.mean(vs)), 4),
                "std": round(float(np.std(vs)), 4),
                "n": len(vs),
            }
            for k, vs in sorted(norm_by_key.items())
        }

        cell_metrics[cname] = {
            "n": len(pairs),
            "mean_pairwise_gower": round(
                float(np.mean(g_dists)) if g_dists else 0.0, 6
            ),
            "effective_archetypes": eff_arch,
            "matrix_coherence_rate": (
                round(float(np.mean(coh_flags)), 6) if coh_flags else None
            ),
            "narrative_contradiction_rate": round(float(np.mean(contra_flags)), 6),
            "normalized_parameters": norm_summary,
        }
        cell_param_vectors[cname] = dict(norm_by_key)
        cell_contradictions[cname] = contra_flags
        cell_coherence[cname] = coh_flags

    # Pairwise comparisons with bootstrap CIs and Cohen's d
    pairwise: list[dict[str, Any]] = []
    sorted_names = sorted(cells.keys())
    for i in range(len(sorted_names)):
        for j in range(i + 1, len(sorted_names)):
            ca, cb = sorted_names[i], sorted_names[j]
            c_diff, c_ci = _bootstrap_diff_ci(
                cell_contradictions[ca],
                cell_contradictions[cb],
                n_boot=n_bootstrap,
                seed=seed,
            )
            entry: dict[str, Any] = {
                "cell_a": ca,
                "cell_b": cb,
                "n_a": len(cells[ca]),
                "n_b": len(cells[cb]),
                "contradiction_rate_diff": c_diff,
                "contradiction_rate_diff_95ci": c_ci,
                "contradiction_cohens_d": _cohens_d(
                    cell_contradictions[ca], cell_contradictions[cb]
                ),
            }
            if cell_coherence[ca] and cell_coherence[cb]:
                m_diff, m_ci = _bootstrap_diff_ci(
                    cell_coherence[ca],
                    cell_coherence[cb],
                    n_boot=n_bootstrap,
                    seed=seed,
                )
                entry["coherence_rate_diff"] = m_diff
                entry["coherence_rate_diff_95ci"] = m_ci
                entry["coherence_cohens_d"] = _cohens_d(
                    cell_coherence[ca], cell_coherence[cb]
                )
            # Normalized parameter differences
            param_effects: dict[str, Any] = {}
            common_keys = sorted(
                set(cell_param_vectors[ca].keys()) & set(cell_param_vectors[cb].keys())
            )
            for k in common_keys:
                p_diff, p_ci = _bootstrap_diff_ci(
                    cell_param_vectors[ca][k],
                    cell_param_vectors[cb][k],
                    n_boot=n_bootstrap,
                    seed=seed,
                )
                param_effects[k] = {
                    "mean_diff": p_diff,
                    "ci_95": p_ci,
                    "cohens_d": _cohens_d(
                        cell_param_vectors[ca][k], cell_param_vectors[cb][k]
                    ),
                }
            entry["parameter_effects"] = param_effects
            pairwise.append(entry)

    return {
        "epistemic_label": EXPLORATION_LABEL,
        "sampling_note": SAMPLING_QUOTA_LINE,
        "matched_controls": {
            "snapshot_id": next(iter(cell_snapshots[ref_name])),
            "model_digest": next(iter(cell_digests[ref_name])),
            "seed_count": len(cell_seeds[ref_name]),
            "min_per_cell": min_per_cell,
        },
        "cells": cell_metrics,
        "pairwise_comparisons": pairwise,
    }


def build_multi_asi_exploration_data(
    ctx: Any,
    *,
    min_per_cell: int = 30,
    seed: int = 42,
) -> dict[str, Any]:
    """Assemble structured data for the 'multi_asi_exploration' report section."""
    from analysis.archetype_analysis import analyze_archetypes
    from analysis.signpost_evaluator import (
        ALIGNMENT_DISCLAIMER,
        compute_alignment_summary,
    )
    from parameter_engine.consistency_matrix import (
        ConsistencyMatrixError,
        load_consistency_matrix,
    )
    from parameter_engine.multi_asi import load_multi_asi_strata
    from simulation.agent_race import (
        actor_count_sensitivity,
        run_multi_asi_simulation_batch,
    )

    scenarios = ctx.scenarios.get_all()
    psets = ctx.parameters.get_all()
    pset_by_id = {str(p["id"]): p for p in psets if isinstance(p, dict) and p.get("id")}

    strata = load_multi_asi_strata("config/multi_asi_strata.yaml")
    quota_coverage = {
        str(st["id"]): {"min_count": int(st.get("min_count") or 0), "observed_count": 0}
        for st in strata
    }
    multi_scenarios: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for sc in scenarios:
        p = _extract_params(sc, pset_by_id)
        m = p.get("multi_asi") if isinstance(p.get("multi_asi"), dict) else None
        if m and m.get("number_of_asis") in ("one", "two_to_three", "many"):
            multi_scenarios.append((sc, p))
            sid = str(sc.get("stratum_id") or "")
            if sid in quota_coverage:
                quota_coverage[sid]["observed_count"] += 1

    # Comparison report (refuses if controls mismatch or < min_per_cell)
    try:
        v2_matrix = load_consistency_matrix("config/consistency_matrix_v2.yaml")
        matrix_status = f"ready (v{v2_matrix.version})"
    except ConsistencyMatrixError as exc:
        v2_matrix = None
        matrix_status = f"blocked ({exc})"

    try:
        comparison: dict[str, Any] = compare_multi_asi_cells(
            scenarios,
            psets,
            min_per_cell=min_per_cell,
            matrix=v2_matrix,
            seed=seed,
        )
    except MultiAsiComparisonError as exc:
        comparison = {
            "status": "not_run",
            "reason": str(exc),
            "epistemic_label": EXPLORATION_LABEL,
            "sampling_note": SAMPLING_QUOTA_LINE,
        }

    # Archetype split
    archetype_res = analyze_archetypes(scenarios, psets, seed=seed)

    # Contradiction rate across specified multi-ASI scenarios
    cv = ConsistencyValidator()
    contra_hits = 0
    for sc, p in multi_scenarios:
        vres = cv.validate(sc, parameters=p)
        if any(
            iss.code in ("MULTI_ASI_CONTRADICTION", "MULTI_ASI_CARDINALITY_MISMATCH")
            for iss in vres.issues
        ):
            contra_hits += 1
    contra_rate = (
        round(contra_hits / len(multi_scenarios), 4) if multi_scenarios else None
    )

    # Signpost alignment (where defined and adequate)
    try:
        signpost_alignment = compute_alignment_summary(
            signpost_repository=ctx.signposts,
            indicator_repository=ctx.indicators,
            trend_repository=ctx.trends,
            signal_repository=ctx.signals,
        )
    except Exception:
        signpost_alignment = {
            "disclaimer": ALIGNMENT_DISCLAIMER,
            "archetypes": {},
        }

    # Simulation outputs (N-actor race under assumptions)
    sim_configs = [
        {
            "id": "unified_1_actor",
            "label": "Unified (1 actor)",
            "params": {
                "n_actors": 1,
                "capability_distribution": "one_dominant",
                "inter_actor_alignment": "aligned",
                "interaction_regime": "isolated",
            },
        },
        {
            "id": "multipolar_competitive_3",
            "label": "Multipolar competitive (3 actors)",
            "params": {
                "n_actors": 3,
                "capability_distribution": "roughly_equal",
                "inter_actor_alignment": "partial",
                "interaction_regime": "competitive",
            },
        },
        {
            "id": "many_mixed_6",
            "label": "Many mixed ecosystem (6 actors)",
            "params": {
                "n_actors": 6,
                "capability_distribution": "power_law",
                "inter_actor_alignment": "misaligned",
                "interaction_regime": "mixed",
            },
        },
    ]
    sim_batch = run_multi_asi_simulation_batch(sim_configs, seeds=(42, 43, 44))
    sim_sensitivity = actor_count_sensitivity(
        {
            "capability_distribution": "roughly_equal",
            "inter_actor_alignment": "partial",
            "interaction_regime": "competitive",
        },
        actor_counts=(1, 2, 3, 5, 8),
        seeds=(42, 43),
    )

    # Separate subsection: World indicators (candidate status)
    candidate_ids = {
        "frontier_lab_capability_gap",
        "organizations_near_frontier_count",
        "largest_cluster_compute_concentration",
        "open_weights_frontier_lag",
    }
    world_indicators: list[dict[str, Any]] = []
    for ind in (
        ctx.indicators.list_indicators()
        if hasattr(ctx, "indicators") and ctx.indicators
        else []
    ):
        if str(ind.get("id") or "") in candidate_ids:
            world_indicators.append(
                {
                    "id": ind.get("id"),
                    "status": ind.get("status"),
                    "defined_by": ind.get("defined_by") or "pending",
                }
            )

    # Separate subsection: Tool diagnostics
    tool_diagnostics = {
        "consistency_matrix_v2": matrix_status,
        "validator_multi_asi_rules": "active (ConsistencyValidator)",
        "simulation_config_hashes": [
            c.get("config_hash") for c in sim_batch.get("configurations") or []
        ],
    }

    return {
        "section": "multi_asi_exploration",
        "epistemic_label": EXPLORATION_LABEL,
        "sampling_note": SAMPLING_QUOTA_LINE,
        "quota_coverage": quota_coverage,
        "comparison": comparison,
        "multi_asi_scenario_count": len(multi_scenarios),
        "contradiction_rate": contra_rate,
        "matrix_coherence": matrix_status,
        "archetype_split": {
            "legacy_cluster_count": archetype_res.get("cluster_count", 0),
            "multi_asi_cluster_count": (
                archetype_res.get("multi_asi_clustering") or {}
            ).get("cluster_count", 0),
            "excluded_legacy_count": (
                archetype_res.get("multi_asi_clustering") or {}
            ).get("excluded_legacy_count", 0),
        },
        "signpost_alignment": signpost_alignment,
        "simulation_outputs": sim_batch,
        "simulation_actor_sensitivity": sim_sensitivity,
        "world_indicators": world_indicators,
        "composition": {
            "independence_note": COMPOSED_INDEPENDENCE_LINE,
            "composed_scenario_count": sum(
                1
                for sc in scenarios
                if str(sc.get("generation_method") or "") == "composed"
            ),
        },
        "tool_diagnostics": tool_diagnostics,
    }


THREE_WAY_LABEL = "exploratory, conditional on the composition rule, matrix and prompt, which are assumptions"
COMPOSED_INDEPENDENCE_LINE = (
    "Composed scenarios share parents and are not independent samples."
)


def compare_three_way_methods(
    scenarios: Sequence[dict[str, Any]],
    parameter_sets: Sequence[dict[str, Any]] = (),
    *,
    attempts: Sequence[dict[str, Any]] = (),
    min_per_cell: int = 30,
    matrix: Optional[ConsistencyMatrix] = None,
    validator: Optional[ConsistencyValidator] = None,
    n_bootstrap: int = 200,
    seed: int = 42,
) -> dict[str, Any]:
    """
    Compare 'direct', 'perturbed', and 'composed' Multi-ASI generation methods
    under identical seeds, snapshot_id, model_digest, matrix_version, and prompt_version.
    """
    pset_by_id = {
        str(p["id"]): p for p in parameter_sets if isinstance(p, dict) and p.get("id")
    }
    by_method: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {
        "direct": [],
        "perturbed": [],
        "composed": [],
    }
    for sc in scenarios:
        if not isinstance(sc, dict):
            continue
        m_name = str(sc.get("generation_method") or "").strip().lower()
        if m_name in by_method:
            by_method[m_name].append((sc, _extract_params(sc, pset_by_id)))

    for m_name, pairs in by_method.items():
        if len(pairs) < min_per_cell:
            raise MultiAsiComparisonError(
                f"Method {m_name!r} has {len(pairs)} scenarios, below minimum {min_per_cell}."
            )

    # Check matched snapshot_id, model_digest, matrix_version, prompt_version, seeds
    controls: dict[str, dict[str, Any]] = {}
    for m_name, pairs in by_method.items():
        snaps = {str(sc.get("snapshot_id") or "") for sc, _ in pairs}
        digests = {str(sc.get("model_digest") or "") for sc, _ in pairs}
        mats = {str(sc.get("matrix_version") or "v2") for sc, _ in pairs}
        prompts = {str(sc.get("prompt_version") or "multi_asi_v1.0") for sc, _ in pairs}
        seeds_list = sorted(
            int(sc["random_seed"])
            for sc, _ in pairs
            if sc.get("random_seed") is not None
        )
        if len(snaps) != 1 or "" in snaps:
            raise MultiAsiComparisonError(
                f"Method {m_name!r} lacks a single non-empty snapshot_id: {sorted(snaps)}."
            )
        if len(digests) != 1 or "" in digests:
            raise MultiAsiComparisonError(
                f"Method {m_name!r} lacks a single pinned model_digest: {sorted(digests)}."
            )
        controls[m_name] = {
            "snapshot_id": snaps,
            "model_digest": digests,
            "matrix_version": mats,
            "prompt_version": prompts,
            "seeds": seeds_list,
        }

    ref = controls["direct"]
    for m_name in ("perturbed", "composed"):
        cur = controls[m_name]
        for fld in ("snapshot_id", "model_digest", "matrix_version", "prompt_version"):
            if cur[fld] != ref[fld]:
                raise MultiAsiComparisonError(
                    f"{fld} mismatch between 'direct' ({ref[fld]}) and {m_name!r} ({cur[fld]})."
                )
        if cur["seeds"] != ref["seeds"]:
            raise MultiAsiComparisonError(
                f"Seed mismatch between 'direct' and {m_name!r}; methods must use identical seeds."
            )

    ev = FitnessEvaluator()
    cv = validator or ConsistencyValidator()
    method_metrics: dict[str, dict[str, Any]] = {}
    param_vecs: dict[str, dict[str, list[float]]] = {}

    for m_name, pairs in by_method.items():
        p_list = [p for _, p in pairs]
        g_dists = [
            ev.gower_distance(p_list[i], p_list[j])
            for i in range(len(p_list))
            for j in range(i + 1, len(p_list))
        ]
        eff_arch = _effective_archetypes(_vectorize_params(p_list), seed=seed)
        contra_flags: list[float] = []
        coh_flags: list[float] = []
        collision_flags: list[float] = []
        norm_by_key: dict[str, list[float]] = defaultdict(list)

        for sc, p in pairs:
            vres = cv.validate(sc, parameters=p)
            contra_flags.append(
                1.0
                if any(
                    iss.code
                    in ("MULTI_ASI_CONTRADICTION", "MULTI_ASI_CARDINALITY_MISMATCH")
                    for iss in vres.issues
                )
                else 0.0
            )
            if matrix is not None:
                coh_flags.append(
                    1.0 if matrix.evaluate_parameters(p)["is_consistent"] else 0.0
                )
            comp_meta = sc.get("composition") or {}
            collision_flags.append(1.0 if comp_meta.get("name_collisions") else 0.0)
            for k, v in embed_parameters(p).items():
                norm_by_key[k].append(float(v))

        # Parent overlap & reuse for composed
        parent_counts: dict[str, int] = defaultdict(int)
        overlaps: list[float] = []
        for sc, _ in pairs:
            cmeta = sc.get("composition") or {}
            for pid in cmeta.get("parent_ids") or []:
                parent_counts[str(pid)] += 1
            if cmeta.get("overlap") is not None:
                overlaps.append(float(cmeta["overlap"]))

        rng = np.random.default_rng(seed)

        def _ci(vals: Sequence[float]) -> list[float]:
            if not vals:
                return [0.0, 0.0]
            arr = np.asarray(vals, dtype=float)
            boots = [
                float(np.mean(rng.choice(arr, size=len(arr), replace=True)))
                for _ in range(n_bootstrap)
            ]
            return [
                round(float(np.percentile(boots, 2.5)), 6),
                round(float(np.percentile(boots, 97.5)), 6),
            ]

        method_metrics[m_name] = {
            "n": len(pairs),
            "mean_pairwise_gower": round(
                float(np.mean(g_dists)) if g_dists else 0.0, 6
            ),
            "effective_archetypes": eff_arch,
            "contradiction_rate": round(float(np.mean(contra_flags)), 6),
            "contradiction_rate_95ci": _ci(contra_flags),
            "matrix_coherence_rate": (
                round(float(np.mean(coh_flags)), 6) if coh_flags else None
            ),
            "matrix_coherence_95ci": _ci(coh_flags) if coh_flags else None,
            "name_collision_rate": round(float(np.mean(collision_flags)), 6),
            "mean_parent_overlap": (
                round(float(np.mean(overlaps)), 6) if overlaps else None
            ),
            "max_parent_reuse": max(parent_counts.values()) if parent_counts else 0,
            "normalized_parameters": {
                k: {
                    "mean": round(float(np.mean(vs)), 4),
                    "ci_95": _ci(vs),
                    "n": len(vs),
                }
                for k, vs in sorted(norm_by_key.items())
            },
        }
        param_vecs[m_name] = dict(norm_by_key)

    rej_cnt = sum(
        1 for a in attempts if str(a.get("compat_result") or "") != "accepted"
    )
    rej_rate = round(rej_cnt / len(attempts), 6) if attempts else None

    pairwise: list[dict[str, Any]] = []
    for ma, mb in (
        ("direct", "perturbed"),
        ("direct", "composed"),
        ("perturbed", "composed"),
    ):
        diffs: dict[str, Any] = {}
        for k in sorted(set(param_vecs[ma].keys()) & set(param_vecs[mb].keys())):
            d, ci = _bootstrap_diff_ci(
                param_vecs[ma][k], param_vecs[mb][k], n_boot=n_bootstrap, seed=seed
            )
            diffs[k] = {
                "mean_diff": d,
                "ci_95": ci,
                "cohens_d": _cohens_d(param_vecs[ma][k], param_vecs[mb][k]),
                "n_a": len(param_vecs[ma][k]),
                "n_b": len(param_vecs[mb][k]),
            }
        pairwise.append({"method_a": ma, "method_b": mb, "parameter_diffs": diffs})

    return {
        "epistemic_label": THREE_WAY_LABEL,
        "independence_note": COMPOSED_INDEPENDENCE_LINE,
        "matched_controls": {
            "snapshot_id": next(iter(ref["snapshot_id"])),
            "model_digest": next(iter(ref["model_digest"])),
            "matrix_version": next(iter(ref["matrix_version"])),
            "prompt_version": next(iter(ref["prompt_version"])),
            "seed_count": len(ref["seeds"]),
            "min_per_cell": min_per_cell,
        },
        "parent_pair_rejection_rate": rej_rate,
        "methods": method_metrics,
        "pairwise_comparisons": pairwise,
    }
