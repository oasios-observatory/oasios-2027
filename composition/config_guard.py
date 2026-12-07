"""Approval gate and configuration loader for Multi-ASI composition."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Optional

DEFAULT_COMPOSITION_CONFIG_PATH = (
    Path(__file__).resolve().parents[1] / "config" / "composition.yaml"
)

VALID_WORLD_LEVEL_RULES = frozenset(
    {
        "copy_designated_parent",
        "matrix_constrained_selection",
        "conservative_combination",
    }
)
VALID_PARAM_CLASSES = frozenset(
    {"per_system", "world_level", "relational", "derived", "unclear"}
)


class CompositionApprovalError(ValueError):
    """Raised when config/composition.yaml is unapproved, revoked, or incomplete."""


def _coerce_yaml_scalar(raw: str) -> Any:
    s = raw.strip()
    if (s.startswith('"') and s.endswith('"')) or (
        s.startswith("'") and s.endswith("'")
    ):
        return s[1:-1]
    low = s.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("null", "~", ""):
        return None
    if s == "{}":
        return {}
    if s == "[]":
        return []
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        return [_coerce_yaml_scalar(x) for x in inner.split(",")] if inner else []
    try:
        return float(s) if "." in s else int(s)
    except ValueError:
        return s


def _parse_composition_yaml_stdlib_v2(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("{"):
        return dict(json.loads(stripped) or {})
    lines = [
        (len(r) - len(r.lstrip(" ")), r.strip())
        for r in text.splitlines()
        if r.strip() and not r.strip().startswith("#")
    ]
    root: dict[str, Any] = {}
    stack: list[tuple[int, Any]] = [(-1, root)]
    for idx, (indent, line) in enumerate(lines):
        while len(stack) > 1 and stack[-1][0] >= indent:
            stack.pop()
        parent = stack[-1][1]
        if line.startswith("- "):
            if isinstance(parent, list):
                parent.append(_coerce_yaml_scalar(line[2:]))
            continue
        if ":" in line:
            k, v = line.split(":", 1)
            key = k.strip()
            v_strip = v.strip()
            if v_strip and not v_strip.startswith(('"', "'")) and " #" in v_strip:
                v_strip = v_strip.split(" #", 1)[0].strip()
            if v_strip == "":
                next_is_list = (
                    idx + 1 < len(lines)
                    and lines[idx + 1][0] > indent
                    and lines[idx + 1][1].startswith("- ")
                )
                container: Any = [] if next_is_list else {}
                parent[key] = container
                stack.append((indent, container))
            else:
                parent[key] = _coerce_yaml_scalar(v_strip)
    return root


def load_composition_config(
    config_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Load config/composition.yaml using PyYAML (with stdlib YAML/JSON fallback)."""
    path = Path(config_path) if config_path else DEFAULT_COMPOSITION_CONFIG_PATH
    if not path.exists():
        raise FileNotFoundError(f"Composition config not found: {path}")
    text = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        return dict(yaml.safe_load(text) or {})
    except ImportError:
        return _parse_composition_yaml_stdlib_v2(text)


def compute_composition_config_hash(config: dict[str, Any]) -> str:
    """Compute SHA-256 hash over the substantive composition rules and thresholds."""
    payload = {
        k: v
        for k, v in config.items()
        if k
        not in (
            "approved_by",
            "approved_at",
            "approved_config_hash",
            "approval_status",
            "approval_revoked_at",
            "approval_scope",
        )
    }
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def require_composition_approval(
    config_or_path: dict[str, Any] | Path | str | None = None,
) -> dict[str, Any]:
    """
    Verify that composition configuration has an active human approval,
    a valid world_level_rule, and a complete parameter_classification with zero 'unclear'.
    """
    cfg = (
        dict(config_or_path)
        if isinstance(config_or_path, dict)
        else load_composition_config(config_or_path)
    )

    if str(cfg.get("approval_revoked_at") or "").strip():
        raise CompositionApprovalError(
            f"Composition approval was revoked at {cfg['approval_revoked_at']!r}."
        )
    if str(cfg.get("approval_status") or "").strip().lower() != "approved":
        raise CompositionApprovalError(
            "Composition refused: approval_status must be 'approved' in config/composition.yaml."
        )
    if (
        not str(cfg.get("approved_by") or "").strip()
        or not str(cfg.get("approved_at") or "").strip()
    ):
        raise CompositionApprovalError(
            "Composition refused: approved_by and approved_at must be non-empty."
        )

    expected_hash = compute_composition_config_hash(cfg)
    recorded_hash = str(cfg.get("approved_config_hash") or "").strip()
    if recorded_hash and recorded_hash != expected_hash:
        raise CompositionApprovalError(
            "Composition refused: approved_config_hash does not match current configuration."
        )

    w_rule = cfg.get("world_level_rule")
    method = (
        str(w_rule.get("method") or "").strip()
        if isinstance(w_rule, dict)
        else str(w_rule or "").strip()
    )
    if method not in VALID_WORLD_LEVEL_RULES:
        raise CompositionApprovalError(
            f"Composition refused: world_level_rule.method must be one of {sorted(VALID_WORLD_LEVEL_RULES)} (got {method!r})."
        )
    if method == "copy_designated_parent" and isinstance(w_rule, dict):
        if (
            not w_rule.get("bias_warning_acknowledged")
            or not str(w_rule.get("justification") or "").strip()
        ):
            raise CompositionApprovalError(
                "Composition refused: copy_designated_parent requires bias_warning_acknowledged=true and justification."
            )

    pclass = cfg.get("parameter_classification")
    if not isinstance(pclass, dict) or not pclass:
        raise CompositionApprovalError(
            "Composition refused: parameter_classification must be a non-empty approved mapping."
        )
    unclear = [k for k, v in sorted(pclass.items()) if str(v) == "unclear"]
    if unclear:
        raise CompositionApprovalError(
            f"Composition refused: unresolved 'unclear' parameters in classification: {unclear}."
        )
    invalid = [
        k for k, v in sorted(pclass.items()) if str(v) not in VALID_PARAM_CLASSES
    ]
    if invalid:
        raise CompositionApprovalError(
            f"Composition refused: invalid parameter classes for {invalid}."
        )

    return cfg
