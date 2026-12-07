"""Multi-ASI scenario composition from parent scenarios."""

from composition.config_guard import (
    CompositionApprovalError,
    compute_composition_config_hash,
    load_composition_config,
    require_composition_approval,
)
from composition.parent_selection import (
    compute_signal_overlap,
    extract_emergence_timing,
    select_parent_sets,
)
from composition.profile import build_system_profiles, detect_name_collisions

__all__ = [
    "CompositionApprovalError",
    "build_system_profiles",
    "compute_composition_config_hash",
    "compute_signal_overlap",
    "detect_name_collisions",
    "extract_emergence_timing",
    "load_composition_config",
    "require_composition_approval",
    "select_parent_sets",
]
