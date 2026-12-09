"""Metric registry loader, schema validation, and 'How to read this' formatter."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional, Sequence

DEFAULT_METRICS_PATH = Path(__file__).resolve().parents[1] / "config" / "metrics.yaml"

REQUIRED_METRIC_FIELDS: tuple[str, ...] = (
    "id",
    "name",
    "definition",
    "computation",
    "unit",
    "range",
    "how_to_read",
    "does_not_show",
    "pitfalls",
    "glossary_term",
    "produced_by",
)


def _parse_metrics_yaml_fallback(text: str) -> dict[str, Any]:
    """Minimal stdlib YAML parser for config/metrics.yaml when PyYAML is absent."""
    stripped = text.strip()
    if stripped.startswith("{"):
        return json.loads(stripped)
    metrics: list[dict[str, Any]] = []
    cur: Optional[dict[str, Any]] = None
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line.strip() or line.strip().startswith("#"):
            continue
        if line.startswith("  - "):
            if cur is not None:
                metrics.append(cur)
            cur = {}
            rest = line[4:].strip()
            if ":" in rest:
                k, v = rest.split(":", 1)
                cur[k.strip()] = v.strip().strip('"').strip("'")
        elif line.startswith("    ") and cur is not None and ":" in line:
            k, v = line.strip().split(":", 1)
            cur[k.strip()] = v.strip().strip('"').strip("'")
    if cur is not None:
        metrics.append(cur)
    return {"version": "1.0", "metrics": metrics}


def load_metric_registry(
    path: Optional[Path | str] = None,
) -> dict[str, dict[str, Any]]:
    """Load config/metrics.yaml into a dict keyed by metric id."""
    target = Path(path) if path is not None else DEFAULT_METRICS_PATH
    if not target.exists():
        return {}
    text = target.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        raw = yaml.safe_load(text) or {}
    except ImportError:
        raw = _parse_metrics_yaml_fallback(text)

    out: dict[str, dict[str, Any]] = {}
    for item in raw.get("metrics") or []:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        mid = str(item["id"]).strip()
        entry = {field: item.get(field) for field in REQUIRED_METRIC_FIELDS}
        entry["id"] = mid
        out[mid] = entry
    return out


def get_metric(
    metric_id: str,
    *,
    registry: Optional[dict[str, dict[str, Any]]] = None,
) -> Optional[dict[str, Any]]:
    reg = registry if registry is not None else load_metric_registry()
    return reg.get(str(metric_id))


def is_definition_pending(entry: Optional[dict[str, Any]]) -> bool:
    """Return True if a metric entry is missing or has an empty/TODO definition."""
    if not entry:
        return True
    defn = str(entry.get("definition") or "").strip()
    return not defn or defn.upper() == "TODO"


def find_pending_definitions(
    metric_ids: Sequence[str],
    *,
    registry: Optional[dict[str, dict[str, Any]]] = None,
) -> list[str]:
    """Return sorted unique metric IDs from metric_ids whose definition is missing or TODO."""
    reg = registry if registry is not None else load_metric_registry()
    pending: set[str] = set()
    for mid in metric_ids:
        if is_definition_pending(reg.get(mid)):
            pending.add(str(mid))
    return sorted(pending)


def format_how_to_read_box(
    metric_ids: Sequence[str],
    *,
    registry: Optional[dict[str, dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Build structured 'How to read this' metadata for a figure or table."""
    reg = registry if registry is not None else load_metric_registry()
    lines: list[str] = []
    pending: list[str] = []
    for mid in metric_ids:
        entry = reg.get(mid)
        if is_definition_pending(entry):
            pending.append(mid)
            name = (entry or {}).get("name") or mid
            does_not = (entry or {}).get("does_not_show") or "not yet specified"
            pitfalls = (entry or {}).get("pitfalls") or "not yet specified"
            lines.append(
                f"{name} ({mid}): Definition pending. Does not show: {does_not} Pitfalls: {pitfalls}"
            )
        else:
            assert entry is not None
            htr = str(entry.get("how_to_read") or "").strip()
            if not htr or htr.upper() == "TODO":
                htr = str(entry.get("definition") or "")
            lines.append(
                f"{entry.get('name') or mid} ({mid}): {htr} "
                f"Does not show: {entry.get('does_not_show') or 'n/a'}. "
                f"Pitfalls: {entry.get('pitfalls') or 'n/a'}."
            )
    return {
        "metric_ids": list(metric_ids),
        "pending_definitions": sorted(set(pending)),
        "text": " | ".join(lines) if lines else "Definition pending.",
        "lines": lines,
    }
