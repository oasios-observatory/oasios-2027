"""Step 1 builder: ReportMeta and provenance extraction."""

from __future__ import annotations

import hashlib
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence

from analysis.model_filter import summarize_model_cohorts
from analysis.report_model.models import ReportMeta
from tools.integrity_report import collect_integrity_summary


def get_git_provenance(repo_root: Optional[Path] = None) -> dict[str, Any]:
    root = repo_root or Path(__file__).resolve().parents[3]
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(root),
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        dirty_out = subprocess.check_output(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=str(root),
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        dirty = bool(dirty_out)
        return {
            "commit": (
                f"{commit}{'-dirty' if dirty else ''}" if commit else "unavailable"
            ),
            "dirty": dirty,
        }
    except Exception:
        return {"commit": "unavailable", "dirty": False}


def file_sha256_short(path: Path) -> str:
    try:
        if path.exists() and path.is_file():
            h = hashlib.sha256(path.read_bytes()).hexdigest()
            return h[:8]
    except Exception:
        pass
    return "unavailable"


def _read_yaml_version(path: Path, label: str) -> str:
    """Read a non-empty 'version' key from a YAML mapping file, or return 'unavailable'."""
    try:
        import yaml  # type: ignore[import-untyped]
    except ImportError:
        return "unavailable"

    if not path.is_file():
        return "unavailable"

    try:
        raw = path.read_text(encoding="utf-8")
        data = yaml.safe_load(raw)
    except (OSError, yaml.YAMLError):
        return "unavailable"

    if not isinstance(data, dict):
        return "unavailable"

    raw_ver = data.get("version")
    if raw_ver is None or isinstance(raw_ver, bool):
        return "unavailable"
    version = str(raw_ver).strip()
    if not version:
        return "unavailable"
    return f"{label} v{version}"


def collect_report_versions(
    ctx: Any, all_scenarios: Optional[Sequence[dict[str, Any]]] = None
) -> dict[str, str]:
    """Collect application, schema, influence-model, matrix, and prompt versions."""
    from analysis.canonical_counts import get_canonical_matrix_summary
    from core.version import APP_VERSION
    from parameter_engine.consistency_matrix import load_consistency_matrix

    scenarios = (
        list(all_scenarios) if all_scenarios is not None else ctx.scenarios.get_all()
    )
    inf_ver = str(ctx.config.get("evidence_influence.version", "1.0.0"))
    try:
        v1_mat = str(load_consistency_matrix().version)
    except Exception:
        v1_mat = "unavailable"
    try:
        v2_mat = str(get_canonical_matrix_summary().get("version") or "unavailable")
    except Exception:
        v2_mat = "unavailable"
    prompt_vers = sorted(
        {
            str(sc.get("prompt_version") or "").strip()
            for sc in scenarios
            if str(sc.get("prompt_version") or "").strip()
        }
    )
    try:
        schema_num = int(ctx.database.get_schema_version())
        schema_lbl = f"migration {schema_num:03d}"
    except Exception:
        schema_lbl = "unavailable"
    repo_root = Path(__file__).resolve().parents[3]
    mr_ver = _read_yaml_version(repo_root / "config" / "metrics.yaml", "config/metrics.yaml")
    th_ver = _read_yaml_version(
        repo_root / "config" / "report_thresholds.yaml",
        "config/report_thresholds.yaml",
    )
    return {
        "app_version": APP_VERSION,
        "influence_model_version": f"v{inf_ver}",
        "consistency_matrix_version": f"v1={v1_mat}, v2={v2_mat}",
        "prompt_versions": ", ".join(prompt_vers) if prompt_vers else "none recorded",
        "schema_level": schema_lbl,
        "metric_registry_version": mr_ver,
        "thresholds_version": th_ver,
    }


def build_provenance_bundle(
    ctx: Any,
    *,
    title: str = "OASIOS Observatory Research Report",
    report_type: str = "full",
    sections: Sequence[str],
    reviewed_only: bool,
    allow_unreviewed: bool = False,
    allow_dirty: bool = False,
    git_info: Optional[dict[str, Any]] = None,
    page_size: str = "letter",
) -> tuple[ReportMeta, dict[str, Any]]:
    """Build ReportMeta and auxiliary provenance details without touching ReportLab."""
    resolved_git = git_info or get_git_provenance()
    db_sha = file_sha256_short(ctx.db_path)
    all_scenarios = ctx.scenarios.get_all()
    cohorts = summarize_model_cohorts(all_scenarios)
    integrity = collect_integrity_summary(ctx.database)
    vinfo = collect_report_versions(ctx, all_scenarios)
    snap = getattr(ctx, "active_snapshot", None)
    pinned = bool(snap and getattr(ctx, "_pinned_to_snapshot", False))

    snap_id_str = str(snap["id"]) if snap else "live_db (no snapshot)"
    snap_hash_str = str(snap["content_hash"])[:8] if snap else "n/a"
    snap_created_str = str(snap["created_at"])[:19] if snap else "n/a"
    snap_count_str = (
        str(snap["signal_count"])
        if snap
        else str(ctx.signals.count(reviewed_only=reviewed_only))
    )
    gen_dt = (
        datetime.fromisoformat(str(snap["created_at"]).replace("Z", "+00:00"))
        if pinned and snap.get("created_at")
        else datetime.now(timezone.utc)
    )
    gen_ts = (
        str(snap["created_at"])[:16].replace("T", " ") + " UTC"
        if pinned
        else gen_dt.strftime("%Y-%m-%d %H:%M UTC")
    )
    db_sha_display = (
        f"snapshot:{str(snap['id'])[:8]} ({str(snap['content_hash'])[:8]})"
        if pinned
        else f"{ctx.db_path.name} ({db_sha})"
    )

    reg_warning_sids: list[str] = []
    try:
        from signal_intelligence.connectors.source_registry import (
            audit_source_registry_warnings,
        )

        reg_warns = audit_source_registry_warnings()
        if reg_warns:
            reg_warning_sids = list(
                dict.fromkeys(
                    str(w["source_id"]) for w in reg_warns if w.get("source_id")
                )
            )
    except Exception:
        pass

    meta = ReportMeta(
        title=title,
        report_type=report_type,  # type: ignore[arg-type]
        version=vinfo["app_version"],
        git_commit=str(resolved_git.get("commit") or "unavailable"),
        dirty=bool(resolved_git.get("dirty", False)),
        snapshot_hash=snap_hash_str,
        scope="reviewed_only (default)"
        if reviewed_only
        else "full_corpus (--allow-unreviewed)",
        reviewed_only=reviewed_only,
        allow_unreviewed=allow_unreviewed,
        allow_dirty=allow_dirty,
        influence_model_version=vinfo["influence_model_version"],
        consistency_matrix_version=vinfo["consistency_matrix_version"],
        prompt_versions=vinfo["prompt_versions"],
        schema_level=vinfo["schema_level"],
        metric_registry_version=vinfo["metric_registry_version"],
        thresholds_version=vinfo["thresholds_version"],
        status="preliminary",
        page_size=page_size,  # type: ignore[arg-type]
        generated_at=gen_dt,
    )
    extras = {
        "db_sha_display": db_sha_display,
        "cohorts": cohorts,
        "integrity": integrity,
        "sections": list(sections),
        "gen_ts": gen_ts,
        "snap_id_str": snap_id_str,
        "snap_hash_str": snap_hash_str,
        "snap_created_str": snap_created_str,
        "snap_count_str": snap_count_str,
        "reg_warning_sids": reg_warning_sids,
    }
    return meta, extras
