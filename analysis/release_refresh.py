"""Scheduled snapshot-pinned scenario refresh, cost guards, and release comparison."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any, Optional, Sequence

import numpy as np

from analysis.model_filter import is_pinned_model_version
from genetic_algorithm.fitness import FitnessEvaluator
from parameter_engine.evidence_generator import EvidenceParameterGenerator
from parameter_engine.speculative_generator import SpeculativeParameterGenerator

UNCERTAINTY_LABEL = (
    "conditional on the influence model and the consistency matrix version"
)


class RefreshConfigError(ValueError):
    """Raised when refresh configuration, pinned digest, or cost guard validation fails."""


def load_refresh_config(
    config_path: str | Path = Path("config/refresh.yaml"),
) -> dict[str, Any]:
    """Load refresh.yaml (with stdlib YAML fallback)."""
    path = Path(config_path)
    if not path.exists():
        raise RefreshConfigError(f"Refresh config not found: {path}")
    text = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        return dict(yaml.safe_load(text) or {})
    except ImportError:
        pass

    stripped = text.strip()
    if stripped.startswith("{"):
        return dict(json.loads(stripped))

    data: dict[str, Any] = {"methods": {}}
    in_methods = False
    cur_method: Optional[str] = None
    for raw_line in text.splitlines():
        if not raw_line.strip() or raw_line.strip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        line = raw_line.strip()
        if indent == 0 and line == "methods:":
            in_methods = True
            cur_method = None
            continue
        if indent == 0 and ":" in line:
            in_methods = False
            k, v = line.split(":", 1)
            data[k.strip()] = _coerce_val(v.strip())
            continue
        if in_methods:
            if indent <= 2 and line.endswith(":"):
                cur_method = line[:-1].strip()
                data["methods"][cur_method] = {}
            elif cur_method is not None and ":" in line:
                k, v = line.split(":", 1)
                data["methods"][cur_method][k.strip()] = _coerce_val(v.strip())
    return data


def _coerce_val(raw: str) -> Any:
    v = raw.strip()
    if v in ("null", "~", "None"):
        return None
    if (v.startswith('"') and v.endswith('"')) or (
        v.startswith("'") and v.endswith("'")
    ):
        return v[1:-1]
    if v.startswith("[") and v.endswith("]"):
        inner = v[1:-1].strip()
        if not inner:
            return []
        return [_coerce_val(x) for x in inner.split(",")]
    try:
        return int(v)
    except ValueError:
        pass
    try:
        return float(v)
    except ValueError:
        return v


def run_scheduled_refresh(
    ctx: Any,
    *,
    snapshot_id: str,
    config_path: str | Path = Path("config/refresh.yaml"),
    dry_run: bool = True,
    release_id: Optional[str] = None,
) -> dict[str, Any]:
    """Plan or execute a digest-pinned, snapshot-frozen scenario parameter refresh."""
    cfg = load_refresh_config(config_path)
    model_name = str(cfg.get("model_name") or "Gemma3:4b")
    model_digest = cfg.get("model_digest")
    if not is_pinned_model_version(model_digest):
        raise RefreshConfigError(
            f"Pinned model_digest is required for scheduled refresh (got {model_digest!r}; cannot be empty or 'latest')."
        )

    cadence = str(cfg.get("cadence") or "monthly")
    if cadence not in ("monthly", "quarterly"):
        raise RefreshConfigError(
            f"Invalid refresh cadence {cadence!r}; expected 'monthly' or 'quarterly'."
        )

    # Verify snapshot exists and passes SHA-256 verification
    payload = ctx.snapshots.load_snapshot_payload(snapshot_id)
    snap_signals = payload["signals"]

    methods = cfg.get("methods") or {}
    if not methods:
        raise RefreshConfigError(
            "Refresh config must specify at least one method under 'methods'."
        )

    total_planned = sum(
        int((m or {}).get("count") or len((m or {}).get("seeds") or []))
        for m in methods.values()
    )
    max_per_rel = int(cfg.get("max_scenarios_per_release") or 20)
    max_per_month = int(cfg.get("max_scenarios_per_month") or 40)

    if total_planned > max_per_rel:
        raise RefreshConfigError(
            f"Cost guard exceeded: planned {total_planned} scenarios > max_scenarios_per_release={max_per_rel}."
        )
    month_used = ctx.triggers.count_scenarios_in_month()
    if month_used + total_planned > max_per_month:
        raise RefreshConfigError(
            f"Cost guard exceeded: month_used={month_used} + planned={total_planned} > max_scenarios_per_month={max_per_month}."
        )

    rid = release_id or str(uuid.uuid4())
    plan = {
        "dry_run": dry_run,
        "release_id": rid,
        "cadence": cadence,
        "snapshot_id": snapshot_id,
        "model_name": model_name,
        "model_digest": str(model_digest),
        "prompt_version": str(cfg.get("prompt_version") or "v1.0"),
        "influence_model_version": str(
            cfg.get("influence_model_version") or "influence-v1.0"
        ),
        "consistency_matrix_version": cfg.get("consistency_matrix_version"),
        "total_planned_scenarios": total_planned,
        "month_used_before": month_used,
        "max_scenarios_per_release": max_per_rel,
        "max_scenarios_per_month": max_per_month,
        "methods": methods,
    }
    if dry_run:
        return plan

    cm_arg = cfg.get("consistency_matrix_version")
    inf_ver = str(cfg.get("influence_model_version") or "influence-v1.0")
    exp_ids: list[str] = []
    generated_psets: list[dict[str, Any]] = []

    spec_gen = SpeculativeParameterGenerator(
        parameter_repository=ctx.parameters, config=ctx.config
    )
    ev_gen = EvidenceParameterGenerator(
        parameter_repository=ctx.parameters, config=ctx.config
    )

    for method_name, m_cfg in sorted(methods.items()):
        cnt = int(m_cfg.get("count") or 0)
        seeds = list(m_cfg.get("seeds") or [2000 + i for i in range(cnt)])[:cnt]
        exp = ctx.experiment_manager.create_experiment(
            name=f"refresh-{rid[:8]}-{method_name}",
            generation_method=method_name,
            random_seed=seeds[0] if seeds else 2000,
            snapshot_id=snapshot_id,
        )
        eid = str(exp["id"])
        ctx.database.execute(
            "UPDATE experiments SET release_id = ? WHERE id = ?", (rid, eid)
        )
        exp_ids.append(eid)

        for s in seeds:
            if method_name == "speculative":
                params = spec_gen.generate_parameters(
                    random_seed=int(s), consistency_matrix=cm_arg
                )
            elif method_name == "evidence_based":
                params = ev_gen.generate_parameters(
                    random_seed=int(s),
                    signals=snap_signals,
                    influence_model_version=inf_ver,
                )
            else:
                params = spec_gen.generate_parameters(
                    random_seed=int(s), consistency_matrix=cm_arg
                )

            rec = ctx.parameters.create(
                experiment_id=eid,
                generation_method=method_name,
                parameters=params,
                generation_metadata={
                    "release_id": rid,
                    "snapshot_id": snapshot_id,
                    "model_name": model_name,
                    "model_digest": str(model_digest),
                    "influence_model_version": inf_ver,
                    "consistency_matrix_version": cm_arg,
                    "prompt_version": str(cfg.get("prompt_version") or "v1.0"),
                    "random_seed": int(s),
                },
                random_seed=int(s),
            )
            generated_psets.append(
                {
                    "id": str(rec["id"]),
                    "method": method_name,
                    "seed": int(s),
                    "parameters": params,
                }
            )

    rel_row = ctx.triggers.record_release(
        {
            "release_id": rid,
            "cadence": cadence,
            "snapshot_id": snapshot_id,
            "model_name": model_name,
            "model_digest": str(model_digest),
            "influence_model_version": inf_ver,
            "consistency_matrix_version": cm_arg,
            "prompt_version": str(cfg.get("prompt_version") or "v1.0"),
            "config": cfg,
            "experiment_ids": exp_ids,
            "parameter_sets": generated_psets,
            "scenario_count": len(generated_psets),
            "dry_run": False,
        }
    )
    return {**plan, "dry_run": False, "release": rel_row}


def _extract_unit_means(psets: Sequence[dict[str, Any]]) -> dict[str, float]:
    keys = (
        ("ai_capability_progression", "recursive_self_improvement_rate"),
        ("ai_capability_progression", "horizon_years"),
        ("alignment_and_control", "alignment_maturity"),
        ("governance_regime", "enforcement_capacity"),
        ("geopolitical_competition", "race_intensity"),
    )
    out: dict[str, float] = {}
    for sec, fld in keys:
        vals = [
            float((p.get("parameters") or {}).get(sec, {}).get(fld))
            for p in psets
            if isinstance(
                (p.get("parameters") or {}).get(sec, {}).get(fld), (int, float)
            )
        ]
        out[f"{sec}.{fld}"] = round(float(np.mean(vals)) if vals else 0.0, 4)
    return out


def compare_releases(
    ctx: Any,
    prev_release_id: str,
    curr_release_id: str,
    *,
    n_bootstrap: int = 80,
    seed: int = 42,
    include_multi_asi: bool = False,
) -> dict[str, Any]:
    """Compare two scenario releases, separating corpus changes from generator settings changes."""
    prev = ctx.triggers.get_release(prev_release_id)
    curr = ctx.triggers.get_release(curr_release_id)
    if prev is None or curr is None:
        raise RefreshConfigError(
            "Both prev_release_id and curr_release_id must exist in scenario_releases."
        )

    settings_diff: dict[str, Any] = {}
    for fld in (
        "model_name",
        "model_digest",
        "influence_model_version",
        "consistency_matrix_version",
        "prompt_version",
    ):
        if prev.get(fld) != curr.get(fld):
            settings_diff[fld] = {"previous": prev.get(fld), "current": curr.get(fld)}
    if (prev.get("config") or {}).get("methods") != (curr.get("config") or {}).get(
        "methods"
    ):
        settings_diff["methods"] = {
            "previous": (prev.get("config") or {}).get("methods"),
            "current": (curr.get("config") or {}).get("methods"),
        }

    settings_changed = len(settings_diff) > 0
    attribution_warning = (
        "Generator settings changed between releases; observed parameter differences cannot be attributed to the world."
        if settings_changed
        else "Generator settings are identical between releases."
    )

    snap_prev = (
        ctx.snapshots.get_snapshot(str(prev["snapshot_id"]))
        if prev.get("snapshot_id")
        else None
    )
    snap_curr = (
        ctx.snapshots.get_snapshot(str(curr["snapshot_id"]))
        if curr.get("snapshot_id")
        else None
    )
    open_triggers = ctx.triggers.list_triggers(status="open")

    corpus_changes = {
        "previous_snapshot_id": prev["snapshot_id"],
        "current_snapshot_id": curr["snapshot_id"],
        "previous_signal_count": (snap_prev or {}).get("signal_count"),
        "current_signal_count": (snap_curr or {}).get("signal_count"),
        "registry_hash_changed": (snap_prev or {}).get("registry_state_hash")
        != (snap_curr or {}).get("registry_state_hash"),
        "open_triggers_count": len(open_triggers),
    }

    raw_prev_psets = prev.get("parameter_sets") or []
    raw_curr_psets = curr.get("parameter_sets") or []

    def _pset_schema(p: dict[str, Any]) -> str:
        params = p.get("parameters") or {}
        if p.get("schema_version"):
            return str(p["schema_version"])
        if isinstance(params, dict) and params.get("multi_asi") is not None:
            return "2.0"
        return "1.0"

    prev_versions = sorted({_pset_schema(p) for p in raw_prev_psets})
    curr_versions = sorted({_pset_schema(p) for p in raw_curr_psets})
    mixed_schema_versions = (len(prev_versions) > 1) or (len(curr_versions) > 1)
    if include_multi_asi:
        prev_psets = list(raw_prev_psets)
        curr_psets = list(raw_curr_psets)
        excluded_prev = 0
        excluded_curr = 0
    else:
        prev_psets = [p for p in raw_prev_psets if _pset_schema(p) == "1.0"]
        curr_psets = [p for p in raw_curr_psets if _pset_schema(p) == "1.0"]
        excluded_prev = len(raw_prev_psets) - len(prev_psets)
        excluded_curr = len(raw_curr_psets) - len(curr_psets)
    prev_means = _extract_unit_means(prev_psets)
    curr_means = _extract_unit_means(curr_psets)
    mean_deltas = {k: round(curr_means[k] - prev_means[k], 4) for k in prev_means}

    # Three-part uncertainty decomposition
    # (a) Corpus resampling uncertainty on current snapshot signals
    rng = np.random.default_rng(seed)
    ev_gen = EvidenceParameterGenerator(config=ctx.config)
    snap_sigs = []
    try:
        snap_sigs = ctx.snapshots.load_snapshot_payload(str(curr["snapshot_id"]))[
            "signals"
        ]
    except Exception:
        snap_sigs = []

    corpus_boot_align: list[float] = []
    if snap_sigs:
        for b in range(min(n_bootstrap, 40)):
            idx = rng.integers(0, len(snap_sigs), size=len(snap_sigs))
            sub_sigs = [snap_sigs[int(i)] for i in idx]
            gp = ev_gen.generate_parameters(random_seed=3000 + b, signals=sub_sigs)
            corpus_boot_align.append(
                float(gp["alignment_and_control"]["alignment_maturity"])
            )
    corpus_ci = (
        [
            round(float(np.percentile(corpus_boot_align, 2.5)), 4),
            round(float(np.percentile(corpus_boot_align, 97.5)), 4),
        ]
        if corpus_boot_align
        else [
            curr_means["alignment_and_control.alignment_maturity"],
            curr_means["alignment_and_control.alignment_maturity"],
        ]
    )

    # (b) Influence-model strength sweep (0.0, 0.25, 0.5, 1.0)
    sweep_vals: list[float] = []
    for st in (0.0, 0.25, 0.5, 1.0):
        gp = ev_gen.generate_parameters(
            random_seed=3000, signals=snap_sigs, influence_strength=st
        )
        sweep_vals.append(float(gp["alignment_and_control"]["alignment_maturity"]))
    sweep_range = [round(min(sweep_vals), 4), round(max(sweep_vals), 4)]

    # (c) Model sampling across seeds in current release
    seed_vals = [
        float(
            (p.get("parameters") or {})
            .get("alignment_and_control", {})
            .get("alignment_maturity", 0.5)
        )
        for p in curr_psets
    ]
    if len(seed_vals) >= 2:
        seed_boot = [
            float(np.mean(rng.choice(seed_vals, size=len(seed_vals), replace=True)))
            for _ in range(n_bootstrap)
        ]
        seed_ci = [
            round(float(np.percentile(seed_boot, 2.5)), 4),
            round(float(np.percentile(seed_boot, 97.5)), 4),
        ]
    else:
        seed_ci = [
            curr_means["alignment_and_control.alignment_maturity"],
            curr_means["alignment_and_control.alignment_maturity"],
        ]

    evaluator = FitnessEvaluator()
    cross_gower = 0.0
    if prev_psets and curr_psets:
        dists = [
            evaluator.gower_distance(p1["parameters"], p2["parameters"])
            for p1 in prev_psets
            for p2 in curr_psets
        ]
        cross_gower = round(float(np.mean(dists)), 4)

    return {
        "previous_release_id": prev_release_id,
        "current_release_id": curr_release_id,
        "schema_comparability": {
            "include_multi_asi": bool(include_multi_asi),
            "previous_schema_versions": prev_versions,
            "current_schema_versions": curr_versions,
            "excluded_other_schema_count": excluded_prev + excluded_curr,
            "mixed_schema_versions": mixed_schema_versions,
            "mixed_schema_warning": (
                "One or both releases mix schema versions."
                if mixed_schema_versions
                else None
            ),
            "header_note": (
                "Including all schema_versions (--include-multi-asi enabled)."
                if include_multi_asi
                else f"Excluding schema_version != '1.0' by default ({excluded_prev + excluded_curr} excluded; pass --include-multi-asi to include)."
            ),
        },
        "settings_changed": settings_changed,
        "attribution_warning": attribution_warning,
        "generator_settings_changes": settings_diff,
        "corpus_changes": corpus_changes,
        "output_changes": {
            "previous_count": len(prev_psets),
            "current_count": len(curr_psets),
            "cross_release_mean_gower": cross_gower,
            "parameter_mean_deltas": mean_deltas,
        },
        "uncertainty": {
            "label": UNCERTAINTY_LABEL,
            "corpus_resampling_95ci": corpus_ci,
            "influence_strength_sweep_range": sweep_range,
            "model_seed_sampling_95ci": seed_ci,
        },
    }
