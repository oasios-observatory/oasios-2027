"""Multi-ASI scenario composition engine, compatibility checker, and dry-run planner."""

from __future__ import annotations

import hashlib
import json
import random
import re
import statistics
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence

from analysis.model_filter import is_pinned_model_version
from composition.config_guard import (
    compute_composition_config_hash,
    load_composition_config,
    require_composition_approval,
)
from composition.parent_selection import (
    _extract_params,
    _linked_signal_ids,
    extract_emergence_timing,
    select_parent_sets,
)
from composition.profile import build_system_profiles
from database.database import Database
from database.repositories.parameter_repository import ParameterRepository
from database.repositories.scenario_repository import ScenarioRepository
from parameter_engine.consistency_matrix import (
    ConsistencyMatrix,
    load_consistency_matrix,
)
from parameter_engine.parameter_validator import ParameterValidator
from validation.consistency_validator import ConsistencyValidator

DEFAULT_EXCLUSIONS_PATH = (
    Path(__file__).resolve().parents[1] / "config" / "composition_exclusions.yaml"
)

_COORD_ORDER = {
    "fragmented": 0,
    "bilateral": 1,
    "multilateral_partial": 2,
    "global_consensus": 3,
}
_LEAKAGE_ORDER = {
    "contained": 0,
    "moderate_leakage": 1,
    "open_weights_diffusion": 2,
    "uncontrolled": 3,
}
_REG_ORDER = {
    "laissez_faire": 0,
    "industry_self_regulation": 1,
    "national_licensing": 2,
    "compute_cap_regime": 3,
    "international_treaty": 4,
}


def load_exclusions(
    exclusions_path: Optional[Path | str] = None,
) -> list[dict[str, Any]]:
    """Load config/composition_exclusions.yaml."""
    path = Path(exclusions_path) if exclusions_path else DEFAULT_EXCLUSIONS_PATH
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        raw = yaml.safe_load(text) or {}
        return list(raw.get("exclusions") or [])
    except ImportError:
        stripped = text.strip()
        if stripped.startswith("{"):
            return list((json.loads(stripped) or {}).get("exclusions") or [])
        exclusions: list[dict[str, Any]] = []
        cur: Optional[dict[str, Any]] = None
        in_ex = False
        for raw_line in text.splitlines():
            if not raw_line.strip() or raw_line.strip().startswith("#"):
                continue
            indent = len(raw_line) - len(raw_line.lstrip(" "))
            line = raw_line.strip()
            if indent == 0:
                in_ex = line == "exclusions:"
                continue
            if not in_ex:
                continue
            if line.startswith("- "):
                if cur is not None:
                    exclusions.append(cur)
                cur = {}
                line = line[2:].strip()
            if cur is not None and ":" in line:
                k, v = line.split(":", 1)
                cur[k.strip()] = v.strip().strip('"').strip("'")
        if cur is not None:
            exclusions.append(cur)
        return exclusions


def _get_path_value(params: dict[str, Any], path: str) -> Any:
    if "." not in path:
        return params.get(path)
    sec, fld = path.split(".", 1)
    sec_obj = params.get(sec)
    if isinstance(sec_obj, dict):
        return sec_obj.get(fld)
    return None


def _set_path_value(params: dict[str, Any], path: str, value: Any) -> None:
    if "." not in path:
        params[path] = value
        return
    sec, fld = path.split(".", 1)
    if sec not in params or not isinstance(params[sec], dict):
        params[sec] = {}
    params[sec][fld] = value


def check_compatibility(
    composed_params: dict[str, Any],
    parents: Sequence[dict[str, Any]],
    *,
    pset_by_id: Optional[dict[str, dict[str, Any]]] = None,
    exclusions_path: Optional[Path | str] = None,
    matrix: Optional[ConsistencyMatrix] = None,
    validator: Optional[ParameterValidator] = None,
) -> dict[str, Any]:
    """Run exclusions, ConsistencyMatrix, and ParameterValidator on a composed configuration."""
    pmap = pset_by_id or {}
    reasons: list[str] = []

    exclusions = load_exclusions(exclusions_path)
    for idx, sc in enumerate(parents):
        p = _extract_params(sc, pmap)
        for ex in exclusions:
            path = str(ex.get("path") or "").strip()
            val = ex.get("value")
            if path and _get_path_value(p, path) == val:
                reasons.append(
                    f"Parent {sc.get('id')!r} (#{idx}) matched exclusion {ex.get('id')!r}: "
                    f"{path}={val!r} ({ex.get('reason') or 'excluded'})."
                )

    pv = validator or ParameterValidator()
    vres = pv.validate(composed_params)
    if not vres.valid:
        for err in vres.errors:
            reasons.append(f"ParameterValidator error: {err}")

    if matrix is not None:
        m_ev = matrix.evaluate_parameters(composed_params)
        if not m_ev["is_consistent"]:
            for inc in m_ev["inconsistent_pairs"]:
                reasons.append(
                    f"ConsistencyMatrix conflict ({inc['pair']}): {inc['reason']}"
                )

    return {
        "compatible": len(reasons) == 0,
        "rejection_reasons": reasons,
    }


def _derive_capability_distribution(profiles: Sequence[dict[str, Any]]) -> str:
    rates: list[float] = []
    for prof in profiles:
        ps = prof.get("per_system_parameters") or {}
        val = ps.get("ai_capability_progression.recursive_self_improvement_rate")
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            rates.append(float(val))
    if len(rates) < 2:
        return "roughly_equal"
    hi = max(rates)
    lo = min(rates)
    if hi - lo >= 0.35:
        return "one_dominant" if len(rates) <= 3 else "power_law"
    return "roughly_equal"


def build_interaction_layer(
    profiles: Sequence[dict[str, Any]],
    interaction_choice: dict[str, str],
) -> dict[str, Any]:
    """
    Set Session 20 multi_asi fields explicitly from the configured interaction grid
    and derive capability_distribution and pairwise relationships deterministically.
    """
    n = len(profiles)
    num_asis = "two_to_three" if n <= 3 else "many"
    cap_dist = _derive_capability_distribution(profiles)
    align = str(interaction_choice["inter_asi_alignment"])
    inter = str(interaction_choice["inter_asi_interaction"])
    ctrl = str(interaction_choice["control_structure"])

    relationships: list[dict[str, str]] = []
    for i in range(n):
        for j in range(i + 1, n):
            relationships.append(
                {
                    "source": str(profiles[i]["system_name"]),
                    "target": str(profiles[j]["system_name"]),
                    "alignment": align,
                    "interaction": inter,
                }
            )

    return {
        "multi_asi": {
            "number_of_asis": num_asis,
            "capability_distribution": cap_dist,
            "inter_asi_alignment": align,
            "inter_asi_interaction": inter,
            "control_structure": ctrl,
        },
        "relationships": relationships,
    }


def _resolve_world_level_value(
    path: str,
    parent_params: Sequence[dict[str, Any]],
    *,
    method: str,
    designated_idx: int,
    rng: random.Random,
    matrix: Optional[ConsistencyMatrix],
) -> Any:
    vals = [_get_path_value(p, path) for p in parent_params]
    non_null = [v for v in vals if v is not None]
    if not non_null:
        return None

    if method == "copy_designated_parent":
        idx = max(0, min(len(parent_params) - 1, designated_idx))
        return _get_path_value(parent_params[idx], path)

    if method == "matrix_constrained_selection":
        if matrix is not None and path in matrix.dimensions:
            candidates = list(matrix.dimensions[path])
            return candidates[rng.randrange(len(candidates))]
        return non_null[rng.randrange(len(non_null))]

    # conservative_combination
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in non_null):
        nums = [float(v) for v in non_null]
        if path in (
            "geopolitical_competition.race_intensity",
            "economic_transformation.automation_displacement",
        ):
            return round(max(nums), 4)
        if path in (
            "governance_regime.enforcement_capacity",
            "human_ai_relationship.societal_trust",
            "technological_concentration.open_source_viability",
        ):
            return round(min(nums), 4)
        return round(float(statistics.median(nums)), 4)

    if path == "governance_regime.international_coordination":
        return min(non_null, key=lambda x: _COORD_ORDER.get(str(x), 99))
    if path == "geopolitical_competition.espionage_and_proliferation":
        return max(non_null, key=lambda x: _LEAKAGE_ORDER.get(str(x), -1))
    if path == "governance_regime.regulatory_model":
        return min(non_null, key=lambda x: _REG_ORDER.get(str(x), 99))
    return non_null[0]


def compose_scenario_parameters(
    parents: Sequence[dict[str, Any]],
    *,
    config: dict[str, Any],
    interaction_choice: dict[str, str],
    seed: int = 42,
    pset_by_id: Optional[dict[str, dict[str, Any]]] = None,
    matrix: Optional[ConsistencyMatrix] = None,
    validator: Optional[ParameterValidator] = None,
    exclusions_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """
    Compose a Multi-ASI scenario parameter set and provenance record from parent scenarios.
    Raises CompositionApprovalError if config is unapproved.
    """
    approved_cfg = require_composition_approval(config)
    pmap = pset_by_id or {}
    parent_params = [_extract_params(sc, pmap) for sc in parents]
    if not parent_params:
        raise ValueError("At least 2 parents are required for composition.")

    pclass: dict[str, str] = dict(approved_cfg["parameter_classification"])
    w_rule = approved_cfg["world_level_rule"]
    method = str(w_rule["method"]) if isinstance(w_rule, dict) else str(w_rule)
    desig_idx = (
        int(w_rule.get("designated_parent_index", 0)) if isinstance(w_rule, dict) else 0
    )

    rng = random.Random(int(seed))
    composed = deepcopy(parent_params[0])

    for path, cls in sorted(pclass.items()):
        if path.startswith("multi_asi."):
            continue
        if cls == "world_level":
            val = _resolve_world_level_value(
                path,
                parent_params,
                method=method,
                designated_idx=desig_idx,
                rng=rng,
                matrix=matrix,
            )
            if val is not None:
                _set_path_value(composed, path, val)

    # Derived frontier_actor_count
    if pclass.get("technological_concentration.frontier_actor_count") == "derived":
        _set_path_value(
            composed, "technological_concentration.frontier_actor_count", len(parents)
        )

    # Build per-system profiles & interaction layer
    prof_res = build_system_profiles(
        parents, pclass, approved_cfg.get("system_names") or [], pmap
    )
    inter_res = build_interaction_layer(prof_res["profiles"], interaction_choice)
    composed["multi_asi"] = inter_res["multi_asi"]

    # Emergence timing
    timing_cfg = approved_cfg.get("emergence_timing") or {}
    timing = extract_emergence_timing(
        parents,
        pmap,
        peers_offset_years=int(timing_cfg.get("peers_offset_years", 2)),
        narrative_extraction_enabled=bool(
            timing_cfg.get("narrative_extraction_enabled", False)
        ),
    )

    # Union of linked signals (weights NOT summed)
    union_signals = sorted(
        {sig for sc in parents for sig in _linked_signal_ids(sc, pmap)}
    )

    # Compatibility check
    compat = check_compatibility(
        composed,
        parents,
        pset_by_id=pmap,
        exclusions_path=exclusions_path,
        matrix=matrix,
        validator=validator,
    )

    cfg_hash = hashlib.sha256(
        json.dumps(
            {
                "config_hash": compute_composition_config_hash(approved_cfg),
                "parent_ids": [str(sc.get("id") or "") for sc in parents],
                "interaction_choice": interaction_choice,
                "seed": int(seed),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()

    comp_record = {
        "composition_id": str(uuid.uuid5(uuid.NAMESPACE_DNS, cfg_hash)),
        "parent_ids": [str(sc.get("id") or "") for sc in parents],
        "parent_digests": [sc.get("model_digest") for sc in parents],
        "per_system_profiles": prof_res["profiles"],
        "assigned_names": prof_res["assigned_names"],
        "name_collisions": prof_res["name_collisions"],
        "relationships": inter_res["relationships"],
        "world_level_rule": method,
        "world_level_inherited_from_parent": (
            desig_idx if method == "copy_designated_parent" else None
        ),
        "rule_version": str(approved_cfg.get("rule_version") or "comp_v2.0"),
        "classification_version": str(
            approved_cfg.get("classification_version") or "class_v2.0"
        ),
        "interaction_choice": dict(interaction_choice),
        "emergence_offset": timing["offset_years"],
        "emergence_timing_label": timing["timing_label"],
        "matrix_version": matrix.version if matrix else None,
        "seed": int(seed),
        "config_hash": cfg_hash,
        "epistemic_label": "composed from parents",
        "linked_signal_ids": union_signals,
        "compatibility": compat,
        "uncertainty": {
            "propagation_method": (
                (approved_cfg.get("uncertainty_propagation") or {}).get("method")
                or "preserve_parent_bounds"
            ),
            "parent_uncertainty": [
                sc.get("uncertainty_note") or "unspecified" for sc in parents
            ],
            "unresolved_parameters": [],
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    return {
        "schema_version": "2.0",
        "epistemic_label": "composed from parents",
        "parameters": composed,
        "composition": comp_record,
        "linked_signal_ids": union_signals,
    }


def validate_composed_narrative(
    narrative: str,
    composed_params: dict[str, Any],
    assigned_names: Sequence[str],
    parent_narratives: Sequence[str],
    *,
    validator: Optional[ConsistencyValidator] = None,
) -> dict[str, Any]:
    """
    Validate composed narrative with Session 20 ConsistencyValidator,
    verify all assigned system names appear, and check for cross-parent name leakage.
    """
    cv = validator or ConsistencyValidator()
    vres = cv.validate({"narrative": narrative}, parameters=composed_params)
    issues = [
        {"code": iss.code, "message": iss.message, "severity": iss.severity}
        for iss in vres.issues
    ]

    for sname in assigned_names:
        if not re.search(rf"\b{re.escape(sname)}\b", narrative or "", re.IGNORECASE):
            issues.append(
                {
                    "code": "MISSING_SYSTEM_NAME",
                    "message": f"Assigned system name {sname!r} missing from composed narrative.",
                    "severity": "error",
                }
            )

    # Detect distinctive capitalized parent-specific proper nouns (>4 chars) not in assigned_names
    assigned_low = {s.lower() for s in assigned_names}
    for idx, p_narr in enumerate(parent_narratives):
        tokens = set(re.findall(r"\b([A-Z][a-zA-Z0-9-]{4,})\b", p_narr or ""))
        for tok in sorted(tokens):
            if tok.lower() in assigned_low:
                continue
            if tok.lower() in {"system", "systems", "superintelligence", "governance"}:
                continue
            if re.search(rf"\b{re.escape(tok)}\b", narrative or ""):
                issues.append(
                    {
                        "code": "PARENT_NAME_LEAK",
                        "message": f"Parent {idx} proper noun {tok!r} leaked into composed narrative.",
                        "severity": "warning",
                    }
                )

    errors = [i for i in issues if i["severity"] != "warning"]
    return {
        "valid": len(errors) == 0,
        "issues": issues,
    }


def plan_composition_dry_run(
    db_path: str | Path,
    *,
    model_digest: Optional[str],
    config_path: Optional[Path | str] = None,
    exclusions_path: Optional[Path | str] = None,
    arity: int = 2,
    limit: int = 10,
    seed: int = 42,
) -> dict[str, Any]:
    """
    Plan Multi-ASI parent composition on a database without mutating or calling an LLM.
    Requires an approved config/composition.yaml and a pinned model_digest.
    """
    if not is_pinned_model_version(model_digest):
        raise ValueError(
            f"Pinned model_digest is required for compose (got {model_digest!r}; cannot be empty or 'latest')."
        )
    cfg = require_composition_approval(load_composition_config(config_path))

    db = Database(str(db_path))
    try:
        sc_repo = ScenarioRepository(db)
        p_repo = ParameterRepository(db)
        scenarios = sc_repo.get_all(include_excluded=False)
        psets = p_repo.get_all()
        sel = select_parent_sets(scenarios, psets, config=cfg, arity=arity, limit=limit)
        grid = cfg.get("interaction_grid") or {}
        default_inter = {
            "inter_asi_alignment": (grid.get("inter_asi_alignment") or ["partial"])[0],
            "inter_asi_interaction": (
                grid.get("inter_asi_interaction") or ["competitive"]
            )[0],
            "control_structure": (grid.get("control_structure") or ["independent"])[0],
        }
        try:
            mat = load_consistency_matrix("config/consistency_matrix_v2.yaml")
        except Exception:
            mat = None

        planned: list[dict[str, Any]] = []
        rejected: list[dict[str, Any]] = list(sel["rejected"])
        pset_by_id = {
            str(p["id"]): p for p in psets if isinstance(p, dict) and p.get("id")
        }

        for item in sel["accepted"]:
            comp = compose_scenario_parameters(
                item["parents"],
                config=cfg,
                interaction_choice=default_inter,
                seed=seed,
                pset_by_id=pset_by_id,
                matrix=mat,
                exclusions_path=exclusions_path,
            )
            compat = comp["composition"]["compatibility"]
            if compat["compatible"]:
                planned.append(
                    {
                        "parent_ids": item["parent_ids"],
                        "assigned_names": comp["composition"]["assigned_names"],
                        "config_hash": comp["composition"]["config_hash"],
                        "emergence_offset": comp["composition"]["emergence_offset"],
                    }
                )
            else:
                rejected.append(
                    {
                        "parent_ids": item["parent_ids"],
                        "reasons": compat["rejection_reasons"],
                        "meta": item["meta"],
                    }
                )

        return {
            "dry_run": True,
            "model_digest": str(model_digest),
            "rule_version": cfg.get("rule_version"),
            "planned_count": len(planned),
            "rejected_count": len(rejected),
            "planned_parent_sets": planned,
            "rejections": rejected,
        }
    finally:
        db.close()
