"""Evolutionary fitness curves, lineage tracking, and candidate score analysis."""

from __future__ import annotations

import math
import statistics
from typing import Any

from analysis.parameter_analysis import (
    _get_field,
    _is_population_pool_row,
    _parse_json_dict,
    flatten_parameters,
)


def _to_float(val: Any) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)):
        fval = float(val)
        return fval if math.isfinite(fval) else None
    return None


def _to_int(val: Any) -> int | None:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, int):
        return val
    if isinstance(val, float) and math.isfinite(val):
        return int(val)
    return None


def _load_optional_repo_list(
    repo: Any, method_names: tuple[str, ...], exp_id: Any
) -> list[Any]:
    if repo is None or not exp_id:
        return []
    for name in method_names:
        if hasattr(repo, name):
            res = getattr(repo, name)(exp_id)
            if isinstance(res, list):
                return res
    return []


def extract_fitness_curve(
    metadata: dict[str, Any],
    generation_rows: list[Any] | None = None,
) -> list[dict[str, Any]]:
    """Extract per-generation fitness trajectory from metadata or repository rows."""
    curve: list[dict[str, Any]] = []
    default_pop = _to_int(metadata.get("population_size"))

    if generation_rows:
        for idx, row in enumerate(generation_rows):
            gen_num = _to_int(
                _get_field(
                    row,
                    "generation_number",
                    "generation",
                    "generation_index",
                    "step",
                    "index",
                )
            )
            if gen_num is None:
                gen_num = idx
            stats = _parse_json_dict(_get_field(row, "statistics", "statistics_json"))
            best_f = _to_float(
                _get_field(row, "best_fitness", "max_fitness", "fitness")
                or stats.get("best_fitness")
                or stats.get("max_fitness")
            )
            mean_f = _to_float(
                _get_field(row, "mean_fitness", "avg_fitness")
                or stats.get("mean_fitness")
                or stats.get("avg_fitness")
            )
            min_f = _to_float(
                _get_field(row, "min_fitness") or stats.get("min_fitness")
            )
            pop_sz = (
                _to_int(_get_field(row, "population_size", "pop_size")) or default_pop
            )
            curve.append(
                {
                    "generation": gen_num,
                    "best_fitness": round(best_f, 6) if best_f is not None else None,
                    "mean_fitness": round(mean_f, 6) if mean_f is not None else None,
                    "min_fitness": round(min_f, 6) if min_f is not None else None,
                    "population_size": pop_sz,
                }
            )
    else:
        raw_curve = None
        for key in (
            "fitness_curve",
            "fitness_history",
            "generations",
            "generation_stats",
        ):
            candidate = metadata.get(key)
            if isinstance(candidate, list) and candidate:
                raw_curve = candidate
                break

        if raw_curve is not None:
            for idx, entry in enumerate(raw_curve):
                if isinstance(entry, dict):
                    gen_num = _to_int(
                        _get_field(
                            entry, "generation", "generation_index", "step", "index"
                        )
                    )
                    if gen_num is None:
                        gen_num = idx
                    best_f = _to_float(
                        _get_field(
                            entry, "best_fitness", "max_fitness", "fitness", "score"
                        )
                    )
                    mean_f = _to_float(_get_field(entry, "mean_fitness", "avg_fitness"))
                    min_f = _to_float(_get_field(entry, "min_fitness"))
                    pop_sz = (
                        _to_int(_get_field(entry, "population_size", "pop_size"))
                        or default_pop
                    )
                    curve.append(
                        {
                            "generation": gen_num,
                            "best_fitness": (
                                round(best_f, 6) if best_f is not None else None
                            ),
                            "mean_fitness": (
                                round(mean_f, 6) if mean_f is not None else None
                            ),
                            "min_fitness": (
                                round(min_f, 6) if min_f is not None else None
                            ),
                            "population_size": pop_sz,
                        }
                    )
                else:
                    val_f = _to_float(entry)
                    if val_f is not None:
                        curve.append(
                            {
                                "generation": idx,
                                "best_fitness": round(val_f, 6),
                                "mean_fitness": None,
                                "min_fitness": None,
                                "population_size": default_pop,
                            }
                        )
        else:
            top_scores = metadata.get("top_fitness_scores")
            best_overall = _to_float(metadata.get("best_fitness"))
            n_gens = _to_int(metadata.get("evolution_generations")) or 0
            if isinstance(top_scores, list) and top_scores:
                for idx, item in enumerate(top_scores):
                    score_f = _to_float(item)
                    if score_f is not None:
                        curve.append(
                            {
                                "generation": idx,
                                "best_fitness": round(score_f, 6),
                                "mean_fitness": None,
                                "min_fitness": None,
                                "population_size": default_pop,
                            }
                        )
            elif best_overall is not None:
                gen_idx = max(n_gens - 1, 0)
                curve.append(
                    {
                        "generation": gen_idx,
                        "best_fitness": round(best_overall, 6),
                        "mean_fitness": None,
                        "min_fitness": None,
                        "population_size": default_pop,
                    }
                )

    prev_best: float | None = None
    for point in curve:
        curr = point["best_fitness"]
        if curr is not None and prev_best is not None:
            point["delta_best"] = round(curr - prev_best, 6)
        else:
            point["delta_best"] = None
        if curr is not None:
            prev_best = curr

    return curve


def extract_lineage_records(
    metadata: dict[str, Any],
    individual_rows: list[Any] | None = None,
) -> list[dict[str, Any]]:
    """Extract individual lineage entries and compute parent/ancestor depth."""
    raw_items: list[Any] = []
    if individual_rows:
        raw_items = individual_rows
    else:
        for key in ("lineage", "individuals", "population_lineage", "history"):
            val = metadata.get(key)
            if isinstance(val, list) and val:
                raw_items = val
                break

    nodes: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}

    for idx, item in enumerate(raw_items):
        ind_id = str(
            _get_field(item, "individual_id", "id", "genome_id", default=f"ind_{idx}")
        )
        gen_num = _to_int(_get_field(item, "generation", "gen", "step"))
        fitness_val = _to_float(_get_field(item, "fitness", "fitness_score", "score"))

        raw_parents = _get_field(item, "parent_ids", "parents", default=[])
        if isinstance(raw_parents, (list, tuple, set)):
            parent_ids = [str(p) for p in raw_parents if p is not None]
        elif raw_parents is not None and str(raw_parents) != "":
            parent_ids = [str(raw_parents)]
        else:
            parent_ids = []

        operator = _get_field(item, "operator", "mutation", "crossover", "origin")
        is_selected = bool(
            _get_field(item, "is_candidate", "selected", "elite", default=False)
        )

        node = {
            "individual_id": ind_id,
            "generation": gen_num,
            "parent_ids": parent_ids,
            "fitness": round(fitness_val, 6) if fitness_val is not None else None,
            "operator": str(operator) if operator is not None else None,
            "selected": is_selected,
            "lineage_depth": 0,
            "ancestors": [],
        }
        nodes.append(node)
        by_id[ind_id] = node

    def _resolve_depth_and_ancestors(
        ind_id: str, visited: set[str]
    ) -> tuple[int, list[str]]:
        if ind_id in visited or ind_id not in by_id:
            return 0, []
        visited_next = visited | {ind_id}
        node = by_id[ind_id]
        if not node["parent_ids"]:
            return 0, []

        max_parent_depth = -1
        ordered_ancestors: list[str] = []
        seen_anc: set[str] = set()
        for pid in node["parent_ids"]:
            if pid in by_id:
                p_depth, p_anc = _resolve_depth_and_ancestors(pid, visited_next)
                if p_depth > max_parent_depth:
                    max_parent_depth = p_depth
                for anc in p_anc + [pid]:
                    if anc not in seen_anc:
                        seen_anc.add(anc)
                        ordered_ancestors.append(anc)
            else:
                if pid not in seen_anc:
                    seen_anc.add(pid)
                    ordered_ancestors.append(pid)

        depth = (max_parent_depth + 1) if max_parent_depth >= 0 else 1
        return depth, ordered_ancestors

    for node in nodes:
        depth, ancestors = _resolve_depth_and_ancestors(node["individual_id"], set())
        node["lineage_depth"] = depth
        node["ancestors"] = ancestors

    return nodes


def summarize_candidate_scores(
    param_set: Any,
    metadata: dict[str, Any],
    fitness_curve: list[dict[str, Any]],
    lineage: list[dict[str, Any]],
) -> dict[str, Any]:
    """Summarize candidate fitness score, run best fitness, and selection gap."""
    cand_score = _to_float(
        _get_field(param_set, "fitness_score", "candidate_fitness_score", "score")
    )
    if cand_score is None:
        cand_score = _to_float(metadata.get("candidate_fitness_score"))

    best_fitness = _to_float(metadata.get("best_fitness"))
    curve_scores = [
        pt["best_fitness"] for pt in fitness_curve if pt.get("best_fitness") is not None
    ]
    peak_fitness = max(curve_scores) if curve_scores else best_fitness

    if best_fitness is None and peak_fitness is not None:
        best_fitness = peak_fitness

    gap_to_best = (
        round(best_fitness - cand_score, 6)
        if (cand_score is not None and best_fitness is not None)
        else None
    )

    selected_lineage = [n for n in lineage if n.get("selected")]
    return {
        "candidate_fitness_score": (
            round(cand_score, 6) if cand_score is not None else None
        ),
        "best_fitness": round(best_fitness, 6) if best_fitness is not None else None,
        "curve_peak_fitness": (
            round(peak_fitness, 6) if peak_fitness is not None else None
        ),
        "fitness_gap_to_best": gap_to_best,
        "candidate_index": _to_int(metadata.get("index")),
        "evolution_generations": _to_int(metadata.get("evolution_generations")),
        "population_size": _to_int(metadata.get("population_size")),
        "selected_lineage_count": len(selected_lineage),
    }


def analyze_evolutionary_runs(
    experiment_repo: Any,
    parameter_repo: Any,
    evolution_repo: Any = None,
    *,
    seeds: set[int] | list[int] | None = None,
    experiment_ids: set[str] | list[str] | None = None,
) -> dict[str, Any]:
    """Analyze generation fitness curves, individual lineage, and candidate scores."""
    seed_filter = set(seeds) if seeds is not None else None
    exp_filter = set(experiment_ids) if experiment_ids is not None else None

    experiments = (
        experiment_repo.get_all() if hasattr(experiment_repo, "get_all") else []
    )
    runs: list[dict[str, Any]] = []
    candidate_scores: list[float] = []
    best_fitness_scores: list[float] = []

    for exp in experiments:
        exp_id = _get_field(exp, "id", "experiment_id")
        if not exp_id:
            continue
        if exp_filter is not None and exp_id not in exp_filter:
            continue
        exp_seed = _get_field(exp, "random_seed", "seed")
        if seed_filter is not None and exp_seed not in seed_filter:
            continue

        method = _get_field(exp, "generation_method", default="unknown")
        if method != "genetic":
            continue

        gen_rows = _load_optional_repo_list(
            evolution_repo,
            ("get_generations", "get_generation_history", "get_by_experiment"),
            exp_id,
        )
        ind_rows = _load_optional_repo_list(
            evolution_repo,
            ("get_individuals", "get_lineage", "get_population"),
            exp_id,
        )

        p_sets = (
            parameter_repo.get_by_experiment(exp_id)
            if hasattr(parameter_repo, "get_by_experiment")
            else []
        )
        for ps in p_sets:
            meta = _parse_json_dict(_get_field(ps, "generation_metadata"))
            is_pool = _is_population_pool_row(ps)
            flat_params = flatten_parameters(
                _get_field(ps, "parameters", "parameters_json")
            )

            curve = extract_fitness_curve(meta, gen_rows if gen_rows else None)
            lineage = extract_lineage_records(meta, ind_rows if ind_rows else None)
            cand_summary = summarize_candidate_scores(ps, meta, curve, lineage)

            if not is_pool and cand_summary["candidate_fitness_score"] is not None:
                candidate_scores.append(cand_summary["candidate_fitness_score"])
            if not is_pool and cand_summary["best_fitness"] is not None:
                best_fitness_scores.append(cand_summary["best_fitness"])

            runs.append(
                {
                    "experiment_id": exp_id,
                    "experiment_name": _get_field(exp, "name"),
                    "parameter_set_id": _get_field(ps, "id"),
                    "seed": _get_field(ps, "random_seed", "seed", default=exp_seed),
                    "is_population_pool": is_pool,
                    "parameter_count": len(flat_params),
                    "candidate_summary": cand_summary,
                    "fitness_curve": curve,
                    "lineage": lineage,
                }
            )

    aggregate = {
        "run_count": len(runs),
        "candidate_count": len(candidate_scores),
        "candidate_fitness_mean": (
            round(statistics.mean(candidate_scores), 6) if candidate_scores else None
        ),
        "candidate_fitness_max": max(candidate_scores) if candidate_scores else None,
        "best_fitness_mean": (
            round(statistics.mean(best_fitness_scores), 6)
            if best_fitness_scores
            else None
        ),
        "best_fitness_max": max(best_fitness_scores) if best_fitness_scores else None,
    }

    return {
        "aggregate": aggregate,
        "runs": runs,
    }


__all__ = [
    "analyze_evolutionary_runs",
    "extract_fitness_curve",
    "extract_lineage_records",
    "summarize_candidate_scores",
]
