"""Deterministic wild-card perturbation applier, coherence checker, and archetype robustness profiler."""

from __future__ import annotations

import json
import uuid
from copy import deepcopy
from pathlib import Path
from typing import Any, Optional, Sequence

from analysis.archetype_analysis import (
    _flatten_params,
    _run_kmeans,
    _select_k_with_min_size,
    embed_parameters,
)
from parameter_engine.consistency_matrix import (
    ConsistencyMatrix,
    load_consistency_matrix,
    load_schema_dimensions,
)
from parameter_engine.parameter_validator import ParameterValidator


def load_wildcards(
    config_path: str | Path = Path("config/wildcards.yaml"),
    *,
    section: str = "wildcards",
) -> list[dict[str, Any]]:
    """Load wild-card perturbation definitions from YAML (with stdlib fallback)."""
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Wildcards file not found: {path}")
    text = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        raw = yaml.safe_load(text) or {}
        return list(raw.get(section) or [])
    except ImportError:
        pass

    stripped = text.strip()
    if stripped.startswith("{"):
        return list(json.loads(stripped).get(section) or [])

    wildcards: list[dict[str, Any]] = []
    cur_wc: Optional[dict[str, Any]] = None
    cur_change: Optional[dict[str, Any]] = None
    in_changes = False
    in_target_section = False
    for raw_line in text.splitlines():
        if not raw_line.strip() or raw_line.strip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        line = raw_line.strip()
        if indent == 0:
            if line.endswith(":"):
                in_target_section = line[:-1].strip() == section
            else:
                in_target_section = False
            continue
        if not in_target_section:
            continue
        if indent == 2 and line.startswith("- "):
            if cur_change is not None and cur_wc is not None:
                cur_wc["changes"].append(cur_change)
                cur_change = None
            if cur_wc is not None:
                wildcards.append(cur_wc)
            cur_wc = {"changes": []}
            in_changes = False
            line = line[2:].strip()
            if ":" in line:
                k, v = line.split(":", 1)
                cur_wc[k.strip()] = v.strip().strip('"').strip("'")
            continue
        if cur_wc is None:
            continue
        if indent <= 4 and line == "changes:":
            in_changes = True
            continue
        if not in_changes and ":" in line:
            k, v = line.split(":", 1)
            cur_wc[k.strip()] = v.strip().strip('"').strip("'")
        elif in_changes:
            if line.startswith("- "):
                if cur_change is not None:
                    cur_wc["changes"].append(cur_change)
                cur_change = {}
                line = line[2:].strip()
            if cur_change is not None and ":" in line:
                k, v = line.split(":", 1)
                val_s = v.strip().strip('"').strip("'")
                if k.strip() == "delta":
                    cur_change[k.strip()] = float(val_s)
                else:
                    cur_change[k.strip()] = val_s
    if cur_change is not None and cur_wc is not None:
        cur_wc["changes"].append(cur_change)
    if cur_wc is not None:
        wildcards.append(cur_wc)
    return wildcards


def apply_perturbation(
    parameters: dict[str, Any],
    wildcard: dict[str, Any],
    *,
    schema_dims: Optional[dict[str, dict[str, Any]]] = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Apply a documented perturbation to a deep copy of parameters without modifying the original."""
    original_copy = deepcopy(parameters)
    perturbed = deepcopy(parameters)
    dims = schema_dims or load_schema_dimensions()

    for ch in wildcard.get("changes") or []:
        op = str(ch.get("op") or "set").strip().lower()
        path = str(ch.get("path") or "").strip()
        if "." not in path:
            continue
        sec, fld = path.split(".", 1)
        if sec not in perturbed or not isinstance(perturbed[sec], dict):
            continue

        if op in ("set", "replace"):
            perturbed[sec][fld] = ch.get("value")
        elif op == "shift":
            cur = perturbed[sec].get(fld)
            if isinstance(cur, (int, float)) and not isinstance(cur, bool):
                new_val = float(cur) + float(ch.get("delta") or 0.0)
                meta = dims.get(path)
                if meta and meta.get("kind") == "numeric_binned":
                    new_val = max(float(meta["min"]), min(float(meta["max"]), new_val))
                if isinstance(cur, int) and path in (
                    "ai_capability_progression.horizon_years",
                    "technological_concentration.frontier_actor_count",
                ):
                    perturbed[sec][fld] = int(round(new_val))
                else:
                    perturbed[sec][fld] = round(new_val, 4)
        else:
            raise ValueError(
                f"Unsupported perturbation op {op!r} in wildcard {wildcard.get('id')!r}."
            )

    return original_copy, perturbed


def evaluate_perturbed_coherence(
    perturbed: dict[str, Any],
    *,
    matrix: ConsistencyMatrix,
    validator: ParameterValidator,
) -> dict[str, Any]:
    """Evaluate perturbed parameters against the consistency matrix and ParameterValidator."""
    m_ev = matrix.evaluate_parameters(perturbed)
    v_res = validator.validate(perturbed)
    v_errors = list(getattr(v_res, "errors", []) or [])
    v_valid = bool(getattr(v_res, "valid", True))

    broken = list(m_ev["inconsistent_pairs"])
    for err in v_errors:
        broken.append({"pair": "parameter_validator", "reason": str(err)})

    if not m_ev["is_consistent"] or not v_valid:
        status = "incoherent"
    elif m_ev["conditional_pairs"]:
        status = "conditional"
    else:
        status = "coherent"

    return {
        "coherence_status": status,
        "broken_pairs": broken,
        "conditional_pairs": list(m_ev["conditional_pairs"]),
        "validator_valid": v_valid,
        "validator_errors": v_errors,
    }


def _assign_scenario_archetypes(
    scenarios: Sequence[dict[str, Any]],
    parameter_sets: Sequence[dict[str, Any]],
    *,
    k: Optional[int] = None,
    seed: int = 42,
) -> list[dict[str, Any]]:
    pset_by_id = {str(p["id"]): p for p in parameter_sets if "id" in p}
    items: list[dict[str, Any]] = []
    for sc in scenarios:
        ps = pset_by_id.get(str(sc.get("parameter_set_id") or ""))
        params = (
            (ps or {}).get("parameters")
            or sc.get("structured_data")
            or sc.get("assembled_data")
            or {}
        )
        if isinstance(params, str):
            try:
                params = json.loads(params)
            except Exception:
                params = {}
        if isinstance(params, dict) and params:
            items.append(
                {
                    "scenario_id": str(sc["id"]),
                    "parameter_set_id": str(sc.get("parameter_set_id") or ""),
                    "parameters": params,
                    "flat": _flatten_params(params),
                    "vec": embed_parameters(params),
                }
            )
    if not items:
        return []
    n = len(items)
    if k is not None:
        k_val = min(max(1, int(k)), n)
        labels, _ = _run_kmeans(items, k_val, seed)
    elif n < 3:
        k_val = 1
        labels, _ = _run_kmeans(items, k_val, seed)
    else:
        max_k = min(6, n - 1)
        ext_cap = min(max(8, n // 3), n - 1)
        upper_k = ext_cap if ext_cap > max_k else max_k
        k_val, labels, _, _, _ = _select_k_with_min_size(
            items, range(2, upper_k + 1), seed, min_cluster_size=3
        )
    for item, cid in zip(items, labels):
        item["archetype_id"] = f"archetype_{cid}"
    return items


def compute_robustness_profile(runs: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate per-archetype robustness shares across wild-card perturbation runs."""
    by_arch: dict[str, dict[str, Any]] = {}
    for r in runs:
        arch = str(r["archetype_id"])
        entry = by_arch.setdefault(
            arch,
            {
                "archetype_id": arch,
                "n_runs": 0,
                "coherent_count": 0,
                "conditional_count": 0,
                "incoherent_count": 0,
                "coherent_share": 0.0,
                "coherent_or_conditional_share": 0.0,
            },
        )
        entry["n_runs"] += 1
        st = str(r["coherence_status"])
        if st == "coherent":
            entry["coherent_count"] += 1
        elif st == "conditional":
            entry["conditional_count"] += 1
        else:
            entry["incoherent_count"] += 1

    for entry in by_arch.values():
        n = max(1, int(entry["n_runs"]))
        entry["coherent_share"] = round(entry["coherent_count"] / float(n), 4)
        entry["coherent_or_conditional_share"] = round(
            (entry["coherent_count"] + entry["conditional_count"]) / float(n),
            4,
        )
    return [by_arch[k] for k in sorted(by_arch.keys())]


def run_wildcard_stress_test(
    ctx: Any,
    *,
    wildcards_path: str | Path = Path("config/wildcards.yaml"),
    matrix_path: str | Path = Path("config/consistency_matrix.yaml"),
    persist: bool = True,
) -> dict[str, Any]:
    """Apply documented wild-cards to existing scenarios and compute archetype robustness profiles."""
    wildcards = load_wildcards(wildcards_path)
    matrix = load_consistency_matrix(matrix_path)
    validator = ParameterValidator(config=ctx.config)
    schema_dims = load_schema_dimensions()

    scenarios = sorted(ctx.scenarios.get_all(), key=lambda s: str(s["id"]))
    psets = ctx.parameters.get_all()
    assigned = _assign_scenario_archetypes(scenarios, psets)

    run_id = str(uuid.uuid4())
    results: list[dict[str, Any]] = []
    for item in assigned:
        for wc in wildcards:
            orig_copy, perturbed = apply_perturbation(
                item["parameters"],
                wc,
                schema_dims=schema_dims,
            )
            ev = evaluate_perturbed_coherence(
                perturbed, matrix=matrix, validator=validator
            )
            rec_payload = {
                "run_id": run_id,
                "wildcard_id": str(wc["id"]),
                "scenario_id": item["scenario_id"],
                "parameter_set_id": item["parameter_set_id"],
                "archetype_id": item["archetype_id"],
                "original_parameters": orig_copy,
                "perturbed_parameters": perturbed,
                "matrix_version": matrix.version,
                **ev,
            }
            if persist and hasattr(ctx, "wildcards") and ctx.wildcards is not None:
                results.append(ctx.wildcards.record_wildcard_run(rec_payload))
            else:
                results.append(rec_payload)

    profile = compute_robustness_profile(results)
    return {
        "run_id": run_id,
        "matrix_version": matrix.version,
        "n_scenarios": len(assigned),
        "n_wildcards": len(wildcards),
        "n_runs": len(results),
        "robustness_profile": profile,
        "runs": results,
    }
