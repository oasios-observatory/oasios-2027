---
document: Multi-ASI Scenario Composition Procedure
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# Multi-ASI Scenario Composition Procedure

## 1. Overview
Multi-ASI composition constructs exploratory multi-system scenarios by combining two or three compatible legacy or single-system parent scenarios under an explicitly human-approved configuration (`config/composition.yaml`).

Composition is **blocked** until a human fills in `approval_status: "approved"`, `approved_by`, `approved_at`, `approved_config_hash`, `world_level_rule.method`, and a complete `parameter_classification` (with zero `unclear` entries) in `config/composition.yaml`.

## 2. Procedure
1. **Parent Selection (`composition/parent_selection.py`):** Filters candidate parents by horizon window (`horizon_window_years`, default `3`), identical `schema_version`, identical pinned `model_digest`, `well-formed` status, no `unreviewed_import` dependence, signal overlap (`<= max_signal_overlap`, default `0.50`), and parent reuse cap (`<= max_parent_reuse`, default `3`).
2. **Emergence Timing:** Reads `horizon_years` strictly from structured parameters (marking `unknown` if missing). Pairs within `peers_offset_years` (default `2`) are labeled `peers`; larger offsets are labeled `leader_follower`. Narrative-based extraction is disabled by default and tagged `assessed_by=llm` if enabled.
3. **System Profiles (`composition/profile.py`):** Extracts `per_system` parameters per parent, assigns deterministic system names from `config/composition.yaml`, and flags rule-based collisions with names appearing in parent narratives.
4. **World-Level Resolution & Interaction Layer (`composition/composer.py`):** Applies the approved world-level rule (`matrix_constrained_selection`, `conservative_combination`, or non-default `copy_designated_parent`), sets `multi_asi` interaction parameters from the configured grid (`config/composition.yaml`), derives `capability_distribution` and `frontier_actor_count`, and builds pairwise `multi_asi.relationships`.
5. **Compatibility & Narrative Validation:** Evaluates the composed configuration against `config/consistency_matrix_v2.yaml`, `ParameterValidator`, and `config/composition_exclusions.yaml`, recording any rejections with reasons in `composition_attempts`. Narratives must pass the Session 20 `ConsistencyValidator`, include all assigned system names, and avoid leaking parent-specific names across systems.

## 3. What Composed Scenarios Can and Cannot Show
- **Can show:** How distinct per-system alignment, architecture, and takeoff profiles interact under explicit world-level assumptions and interaction regimes, and where parent assumptions conflict.
- **Cannot show:** Likelihood or probability of any multi-ASI configuration. Composed scenarios share parents and linked signals (`composed from parents`, never `evidence_based`) and **are not independent samples**.

## 4. CLI and UI Entry Points

- **Dry-run planning (CLI):** `python main.py compose --dry-run` (or `--arity 2 --limit 5 --seed 42`) previews compatible parent pairs, rejections, and configuration hashes without writing to SQLite.
- **Execution (CLI):** `python main.py compose --apply --model-digest <digest>` runs composition only when `config/composition.yaml` is human-approved and a pinned `model_digest` is supplied.
- **UI:** Open the **Multi-ASI** page and select the **Parent Composition Planner** tab for read-only dry-run previews.

## 5. Configuration Files & Tables

- `config/composition.yaml`: Approval gate (`approval_status`, `approved_by`, `approved_at`, `approved_config_hash`), `world_level_rule`, `parameter_classification`, deterministic system names, and `multi_asi` grid.
- `config/composition_exclusions.yaml`: Explicit incompatible cross-system parameter exclusions.
- `config/consistency_matrix_v2.yaml`: Version 2 pairwise consistency ratings (`607` unique pairs).
- `composition_attempts` (SQLite table): Records parent-pair compatibility evaluations and rejection reasons.
- `docs/COMPOSITION_RULES.md`: Detailed parameter-level composition rules and world-level resolution invariants.
- `docs/MULTI_ASI_PROTOCOL.md`: Protocol for schema `2.0` multi-ASI scenario generation and three-way method comparison (`direct`, `perturbed`, `composed`).
- `analysis/multi_asi_helpers.py`: Computes `schema_version == "2.0"` strata coverage and deduplicated Matrix v2 counts.
