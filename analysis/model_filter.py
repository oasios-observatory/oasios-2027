"""Model-version cohort partitioning for OASIOS scenarios."""

from __future__ import annotations

from typing import Any, Sequence


def is_pinned_model_version(version: Any) -> bool:
    """Return True if model_version is a pinned tag/digest rather than empty or 'latest'."""
    if not version or not isinstance(version, str):
        return False
    cleaned = version.strip().lower()
    return bool(cleaned) and cleaned != "latest"


def partition_scenarios_by_model(
    scenarios: Sequence[dict[str, Any]],
    *,
    target_model: str = "Gemma3:4b",
) -> dict[str, list[dict[str, Any]]]:
    """Separate scenarios into pinned target model, unpinned 'latest' target model, and other models."""
    target_lower = target_model.strip().lower()
    pinned_target: list[dict[str, Any]] = []
    unpinned_latest: list[dict[str, Any]] = []
    other_models: list[dict[str, Any]] = []

    for scen in scenarios:
        if scen.get("excluded"):
            continue
        m_name = str(scen.get("model_name") or "").strip().lower()
        m_ver = scen.get("model_version")
        if m_name == target_lower:
            if is_pinned_model_version(m_ver):
                pinned_target.append(scen)
            else:
                unpinned_latest.append(scen)
        else:
            other_models.append(scen)

    return {
        "target_model": target_model,
        "pinned_target": pinned_target,
        "unpinned_target_latest": unpinned_latest,
        "other_models": other_models,
    }


def summarize_model_cohorts(
    scenarios: Sequence[dict[str, Any]],
) -> dict[str, dict[str, int]]:
    """Return per-model counts of pinned (digest/tag != 'latest') vs unpinned scenarios."""
    summary: dict[str, dict[str, int]] = {}
    for scen in scenarios:
        if scen.get("excluded"):
            continue
        m_name = str(scen.get("model_name") or "unspecified").strip() or "unspecified"
        m_ver = scen.get("model_version")
        bucket = summary.setdefault(
            m_name,
            {"pinned": 0, "unpinned_latest": 0, "unpinned_missing": 0, "total": 0},
        )
        bucket["total"] += 1
        if is_pinned_model_version(m_ver):
            bucket["pinned"] += 1
        elif isinstance(m_ver, str) and m_ver.strip().lower() == "latest":
            bucket["unpinned_latest"] += 1
        else:
            bucket["unpinned_missing"] += 1
    return dict(sorted(summary.items()))
