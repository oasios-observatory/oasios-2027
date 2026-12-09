"""Read-only Multi-ASI strata, matrix audit/CSV export, distribution, and quota-editor helpers."""

from __future__ import annotations

import csv
import io
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence

from parameter_engine.consistency_matrix import (
    ConsistencyMatrixError,
    load_consistency_matrix,
)
from parameter_engine.multi_asi import DEFAULT_STRATA_PATH

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MATRIX_V2_PATH = PROJECT_ROOT / "config" / "consistency_matrix_v2.yaml"

MULTI_ASI_FIELDS: tuple[str, ...] = (
    "number_of_asis",
    "capability_distribution",
    "inter_asi_alignment",
    "inter_asi_interaction",
    "control_structure",
)


def _extract_params_for_scenario(
    sc: dict[str, Any], pset_by_id: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    pid = str(sc.get("parameter_set_id") or "")
    if pid and pid in pset_by_id:
        p = pset_by_id[pid].get("parameters")
        if isinstance(p, dict):
            return p
    for key in ("parameters", "structured_data"):
        val = sc.get(key)
        if isinstance(val, str):
            try:
                val = json.loads(val)
            except Exception:
                val = None
        if isinstance(val, dict) and val:
            return val
    return {}


def extract_multi_asi_block(
    sc: dict[str, Any], pset_by_id: dict[str, dict[str, Any]]
) -> Optional[dict[str, Any]]:
    """Return the multi_asi parameter block if present, else None (never defaults to 'one')."""
    params = _extract_params_for_scenario(sc, pset_by_id)
    m = params.get("multi_asi")
    if isinstance(m, dict) and m:
        return m
    pid = str(sc.get("parameter_set_id") or "")
    if pid and pid in pset_by_id:
        pm = pset_by_id[pid].get("multi_asi")
        if isinstance(pm, dict) and pm:
            return pm
    return None


def _load_raw_strata_yaml(
    strata_path: Optional[Path | str] = None,
) -> list[dict[str, Any]]:
    path = Path(strata_path or DEFAULT_STRATA_PATH)
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        loaded = yaml.safe_load(text) or {}
        strata = loaded.get("strata") or []
        return [dict(s) for s in strata if isinstance(s, dict)]
    except ImportError:
        strata: list[dict[str, Any]] = []
        cur: Optional[dict[str, Any]] = None
        in_values = False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].rstrip()
            if not line.strip():
                continue
            stripped = line.lstrip()
            if stripped == "strata:":
                continue
            if stripped.startswith("- id:"):
                if cur is not None:
                    strata.append(cur)
                cur = {
                    "id": stripped.split(":", 1)[1].strip().strip("'\""),
                    "example": False,
                    "min_count": 0,
                    "values": {},
                }
                in_values = False
                continue
            if cur is None:
                continue
            if stripped == "values:":
                in_values = True
                continue
            if ":" in stripped:
                k, v = stripped.split(":", 1)
                key = k.strip()
                val = v.strip().strip("'\"")
                if in_values:
                    cur["values"][key] = val
                elif key == "example":
                    cur["example"] = val.lower() in {"true", "yes", "1"}
                elif key == "min_count":
                    cur["min_count"] = int(val)
                else:
                    cur[key] = val
        if cur is not None:
            strata.append(cur)
        return strata


def _dump_strata_yaml(strata: list[dict[str, Any]], *, editor_name: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    header = (
        "# OASIOS Multi-ASI Stratified Sampling Quota Template\n"
        f"# last_edited_by: {editor_name} on {stamp}\n\n"
    )
    try:
        import yaml  # type: ignore

        body = yaml.safe_dump({"strata": strata}, sort_keys=False, allow_unicode=True)
        return header + body
    except ImportError:
        lines = [header.rstrip(), "strata:"]
        for st in strata:
            lines.append(f"  - id: {st['id']}")
            lines.append(f"    example: {'true' if st.get('example') else 'false'}")
            lines.append(f"    min_count: {int(st.get('min_count', 0))}")
            lines.append("    values:")
            for k, v in (st.get("values") or {}).items():
                lines.append(f"      {k}: {v}")
        return "\n".join(lines) + "\n"


def compute_strata_table(
    scenarios: Sequence[dict[str, Any]],
    pset_by_id: dict[str, dict[str, Any]],
    *,
    strata_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Compute strata coverage table from non-excluded scenarios with a multi_asi block."""
    strata = _load_raw_strata_yaml(strata_path)
    multi_blocks: list[dict[str, Any]] = []
    for sc in scenarios:
        if not isinstance(sc, dict) or sc.get("excluded"):
            continue
        sv = str(sc.get("schema_version") or "").strip()
        if not sv.startswith("2."):
            continue
        m = extract_multi_asi_block(sc, pset_by_id)
        if m is not None:
            multi_blocks.append(m)

    rows: list[dict[str, Any]] = []
    defined_count = 0
    example_count = 0
    for st in strata:
        sid = str(st.get("id") or "")
        is_ex = bool(st.get("example", False))
        if is_ex:
            example_count += 1
        else:
            defined_count += 1
        min_cnt = int(st.get("min_count") or 0)
        vals = st.get("values") or {}
        obs = sum(
            1
            for m in multi_blocks
            if all(str(m.get(k) or "") == str(v) for k, v in vals.items())
        )
        rows.append(
            {
                "stratum_id": sid,
                "example": "yes" if is_ex else "no",
                "min_count": min_cnt,
                "observed_count": obs,
                "deficit": max(0, min_cnt - obs),
            }
        )

    return {
        "defined_count": defined_count,
        "example_count": example_count,
        "total_multi_asi_scenarios": len(multi_blocks),
        "rows": rows,
    }


def summarize_matrix_v2(
    matrix_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Return readable matrix v2 rating counts and unrated multi_asi pairs."""
    path = Path(matrix_path or DEFAULT_MATRIX_V2_PATH)
    if not path.exists():
        return {
            "exists": False,
            "version": "unknown",
            "status_label": "Missing consistency_matrix_v2.yaml",
            "counts": {
                "consistent": 0,
                "conditional": 0,
                "inconsistent": 0,
                "unrated": 0,
                "total": 0,
            },
            "unrated_multi_asi_pairs": [],
        }

    try:
        matrix = load_consistency_matrix(path, allow_unrated=True)
    except ConsistencyMatrixError as exc:
        return {
            "exists": True,
            "version": "unknown",
            "status_label": f"Matrix load error: {exc}",
            "counts": {
                "consistent": 0,
                "conditional": 0,
                "inconsistent": 0,
                "unrated": 0,
                "total": 0,
            },
            "unrated_multi_asi_pairs": [],
        }

    counts = {"consistent": 0, "conditional": 0, "inconsistent": 0, "unrated": 0}
    unrated_multi: list[dict[str, str]] = []
    seen_keys: dict[tuple[str, str, str, str], Any] = {}
    for pair in matrix.pairs:
        a = (str(pair.param_a or ""), str(pair.value_a or ""))
        b = (str(pair.param_b or ""), str(pair.value_b or ""))
        key = (a[0], a[1], b[0], b[1]) if a <= b else (b[0], b[1], a[0], a[1])
        seen_keys[key] = pair
    for pair in seen_keys.values():
        r = str(pair.rating or "unrated").strip().lower()
        if r in counts:
            counts[r] += 1
        else:
            counts["unrated"] += 1
        if r == "unrated" and (
            pair.param_a.startswith("multi_asi.")
            or pair.param_b.startswith("multi_asi.")
        ):
            unrated_multi.append(
                {
                    "param_a": pair.param_a,
                    "value_a": pair.value_a,
                    "param_b": pair.param_b,
                    "value_b": pair.value_b,
                    "rating": "",
                    "reason": "",
                    "rated_by": "",
                }
            )
    counts["total"] = len(seen_keys)

    if counts["unrated"] == 0:
        status_label = f"Ready (v{matrix.version})"
    else:
        status_label = f"Needs human rating ({counts['unrated']} unrated pairs)"

    return {
        "exists": True,
        "version": matrix.version,
        "rated_by": matrix.rated_by,
        "rated_at": matrix.rated_at,
        "status_label": status_label,
        "counts": counts,
        "unrated_multi_asi_pairs": unrated_multi,
    }


def export_unrated_multi_asi_pairs_csv(
    matrix_path: Optional[Path | str] = None,
) -> str:
    """Export unrated pairs involving multi_asi fields as CSV with empty rating/reason/rated_by."""
    summary = summarize_matrix_v2(matrix_path=matrix_path)
    buf = io.StringIO()
    fieldnames = [
        "param_a",
        "value_a",
        "param_b",
        "value_b",
        "rating",
        "reason",
        "rated_by",
    ]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for row in summary["unrated_multi_asi_pairs"]:
        writer.writerow(row)
    return buf.getvalue()


def compute_multi_asi_field_distributions(
    scenarios: Sequence[dict[str, Any]],
    pset_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Count value distributions per multi_asi field for scenarios that have a multi_asi block."""
    blocks: list[dict[str, Any]] = []
    for sc in scenarios:
        if not isinstance(sc, dict) or sc.get("excluded"):
            continue
        m = extract_multi_asi_block(sc, pset_by_id)
        if m is not None:
            blocks.append(m)

    by_field: dict[str, list[dict[str, Any]]] = {}
    for field in MULTI_ASI_FIELDS:
        c = Counter(str(m.get(field) or "not_specified") for m in blocks)
        by_field[field] = [
            {"value": val, "count": cnt} for val, cnt in sorted(c.items())
        ]
    return {"n": len(blocks), "fields": by_field}


def update_strata_min_counts(
    updates: dict[str, int],
    *,
    editor_name: str,
    confirmed: bool,
    strata_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Update min_count per stratum in multi_asi_strata.yaml after name & confirmation checks."""
    clean_editor = str(editor_name or "").strip()
    if not clean_editor:
        raise ValueError("Editor's name is required to update strata quotas.")
    if not confirmed:
        raise ValueError("Confirmation is required before saving strata quotas.")

    path = Path(strata_path or DEFAULT_STRATA_PATH)
    strata = _load_raw_strata_yaml(path)
    if not strata:
        raise ValueError(f"No strata found in {path}.")

    warnings: list[str] = []
    updated_rows: list[dict[str, Any]] = []
    for st in strata:
        sid = str(st.get("id") or "")
        if sid in updates:
            val = int(updates[sid])
            if val < 0:
                raise ValueError(f"min_count for {sid!r} must be >= 0.")
            st["min_count"] = val
        eff_min = int(st.get("min_count") or 0)
        if not bool(st.get("example", False)) and eff_min < 30:
            warnings.append(
                f"Stratum '{sid}' has min_count={eff_min} (< 30): not enough for a comparison."
            )
        updated_rows.append(
            {
                "stratum_id": sid,
                "example": bool(st.get("example", False)),
                "min_count": eff_min,
            }
        )

    path.write_text(
        _dump_strata_yaml(strata, editor_name=clean_editor), encoding="utf-8"
    )
    return {
        "editor": clean_editor,
        "path": str(path),
        "strata": updated_rows,
        "warnings": warnings,
    }
