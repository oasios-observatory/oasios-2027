"""Config loader, SHA-256 config hashing, and parameter/hypothesis provenance auditing."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Optional, Sequence

DEFAULT_SIMULATION_CONFIG_PATH = (
    Path(__file__).resolve().parents[1] / "config" / "simulation_models.yaml"
)


def _coerce_scalar(raw: str) -> Any:
    stripped = raw.strip()
    if (stripped.startswith('"') and stripped.endswith('"')) or (
        stripped.startswith("'") and stripped.endswith("'")
    ):
        return stripped[1:-1]
    low = stripped.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("null", "~", ""):
        return None
    try:
        if "." in stripped:
            return float(stripped)
        return int(stripped)
    except ValueError:
        return stripped


def _parse_sim_yaml_stdlib(text: str) -> dict[str, Any]:
    """Minimal stdlib YAML parser for config/simulation_models.yaml when PyYAML is absent."""
    stripped = text.strip()
    if stripped.startswith("{"):
        return dict(json.loads(stripped) or {})

    root: dict[str, Any] = {}
    stack: list[tuple[int, dict[str, Any]]] = [(-1, root)]
    for raw_line in text.splitlines():
        if not raw_line.strip() or raw_line.strip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        line = raw_line.strip()
        while len(stack) > 1 and stack[-1][0] >= indent:
            stack.pop()
        parent = stack[-1][1]
        if ":" in line:
            k, v = line.split(":", 1)
            key = k.strip()
            val_raw = v.strip()
            if val_raw == "":
                child: dict[str, Any] = {}
                parent[key] = child
                stack.append((indent, child))
            else:
                parent[key] = _coerce_scalar(val_raw)
    return root


def load_simulation_config(
    config_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Load versioned simulation model definitions from YAML (with stdlib fallback)."""
    path = Path(config_path) if config_path else DEFAULT_SIMULATION_CONFIG_PATH
    if not path.exists():
        raise FileNotFoundError(f"Simulation config not found: {path}")
    text = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        return dict(yaml.safe_load(text) or {})
    except ImportError:
        return _parse_sim_yaml_stdlib(text)


def compute_config_hash(config: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 hash over simulation model configuration."""
    encoded = json.dumps(
        config, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def extract_default_params(param_specs: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Extract {param_name: default_value} from a model's parameter spec dictionary."""
    return {
        k: v["value"]
        for k, v in param_specs.items()
        if isinstance(v, dict) and "value" in v
    }


def audit_parameter_provenance(
    param_specs: dict[str, dict[str, Any]],
) -> list[str]:
    """Return names of any parameters missing a source_note or author."""
    missing: list[str] = []
    for name, spec in sorted(param_specs.items()):
        if not isinstance(spec, dict):
            missing.append(name)
            continue
        note = str(spec.get("source_note") or "").strip()
        author = str(spec.get("author") or "").strip()
        if not note or not author:
            missing.append(name)
    return missing


def audit_hypothesis_links(
    param_specs: dict[str, dict[str, Any]],
    links: Sequence[dict[str, Any]],
) -> tuple[dict[str, list[dict[str, Any]]], list[str]]:
    """Return (linked_by_param, unlinked_parameters) for simulation_parameter links."""
    linked: dict[str, list[dict[str, Any]]] = {}
    for row in links:
        pname = str(row.get("parameter_name") or row.get("linked_ref") or "").strip()
        if pname:
            linked.setdefault(pname, []).append(dict(row))
    unlinked = [name for name in sorted(param_specs.keys()) if name not in linked]
    return linked, unlinked
