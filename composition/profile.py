"""System profile extraction, deterministic naming, and narrative name-collision detection."""

from __future__ import annotations

import re
from typing import Any, Sequence

from composition.parent_selection import _extract_params


def detect_name_collisions(
    system_names: Sequence[str],
    parent_narratives: Sequence[str],
) -> list[dict[str, str]]:
    """Rule-based check for assigned system names appearing inside parent narratives."""
    collisions: list[dict[str, str]] = []
    for idx, narr in enumerate(parent_narratives):
        text = str(narr or "")
        for sname in system_names:
            if re.search(rf"\b{re.escape(sname)}\b", text, re.IGNORECASE):
                collisions.append(
                    {
                        "system_name": sname,
                        "parent_index": str(idx),
                        "reason": f"Assigned system name {sname!r} appears in parent {idx} narrative.",
                    }
                )
    return collisions


def build_system_profiles(
    parents: Sequence[dict[str, Any]],
    parameter_classification: dict[str, str],
    system_names: Sequence[str],
    pset_by_id: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Build one profile per parent from per_system parameters only,
    assign distinct deterministic names, and detect narrative name collisions.
    """
    pmap = pset_by_id or {}
    if len(system_names) < len(parents):
        raise ValueError(
            f"Not enough system_names ({len(system_names)}) for {len(parents)} parents."
        )

    assigned_names = [str(system_names[i]) for i in range(len(parents))]
    per_system_paths = sorted(
        path for path, cls in parameter_classification.items() if cls == "per_system"
    )

    profiles: list[dict[str, Any]] = []
    narratives: list[str] = []
    for idx, sc in enumerate(parents):
        params = _extract_params(sc, pmap)
        extracted: dict[str, Any] = {}
        for path in per_system_paths:
            if "." not in path:
                continue
            sec, fld = path.split(".", 1)
            val = (params.get(sec) or {}).get(fld)
            if val is not None:
                extracted[path] = val
        profiles.append(
            {
                "system_name": assigned_names[idx],
                "parent_id": str(sc.get("id") or ""),
                "per_system_parameters": extracted,
            }
        )
        narratives.append(str(sc.get("narrative") or ""))

    collisions = detect_name_collisions(assigned_names, narratives)
    return {
        "assigned_names": assigned_names,
        "profiles": profiles,
        "name_collisions": collisions,
        "has_collision": len(collisions) > 0,
    }
