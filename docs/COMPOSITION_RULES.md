---
document: Multi-ASI Composition Rules (Revised Draft for Human Approval)
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# Multi-ASI Composition Rules (Revised Draft for Human Approval)

**Status:** Draft for human approval (v2). Composition is blocked until `config/composition.yaml` specifies an approved `world_level_rule`, an approved `parameter_classification`, `approved_config_hash` matching the file contents, `approval_status: approved`, and non-empty `approved_by` and `approved_at` fields.

## 1. Five-Class Parameter Model

Every parameter in `config/schemas/parameter_schema.json` (v1.0) and `config/schemas/parameter_schema_v2.json` (v2.0 `multi_asi` block) belongs to one of five classes:

| Class | Meaning |
| :--- | :--- |
| `per_system` | Intrinsic property of an individual ASI system; preserved separately per parent without aggregation. |
| `world_level` | Shared environmental, economic, or institutional condition across all systems. |
| `relational` | Pairwise or graph property describing relationships between specific ASIs. |
| `derived` | Aggregate or structural property calculated deterministically from per-system/relational inputs via a versioned formula. |
| `unclear` | Ambiguous or multi-scope parameter awaiting human classification before composition can run. |

### Schema Parameter Classification Table

| Parameter Path | Classification | One-Line Reason |
| :--- | :--- | :--- |
| `ai_capability_progression.pace` | `unclear` | Multi-scope: may require splitting into per-system pace and a derived aggregate capability progression. |
| `ai_capability_progression.recursive_self_improvement_rate` | `per_system` | Intrinsic capability-growth property of an individual ASI; preserved per system (optional `derived` aggregate). |
| `ai_capability_progression.horizon_years` | `per_system` | Emergence year per parent determines relative timing (`peers` vs. `leader_follower`). |
| `technological_development.compute_scaling` | `unclear` | Could reflect an individual system's hardware stack or shared global compute scaling. |
| `technological_development.algorithmic_efficiency_gain` | `unclear` | Could be proprietary to one system or shared across the broader research ecosystem. |
| `technological_development.hardware_bottleneck` | `world_level` | Physical energy, semiconductor, and memory constraints are shared macro-level limits. |
| `ai_architecture.paradigm` | `per_system` | Model architecture belongs to each individual system. |
| `ai_architecture.agentic_autonomy` | `per_system` | Degree of autonomous action is a design property of each system. |
| `ai_architecture.interpretability_level` | `per_system` | Internal transparency/interpretability is a property of a specific system's architecture. |
| `economic_transformation.automation_displacement` | `world_level` | Labor displacement is an economy-wide outcome across all deployed systems. |
| `economic_transformation.productivity_multiplier` | `world_level` | Aggregate macroeconomic productivity gain is a shared world-level outcome. |
| `economic_transformation.distribution_model` | `world_level` | Income/compute distribution regime applies society-wide. |
| `governance_regime.regulatory_model` | `world_level` | Regulatory framework governs the overall jurisdiction or international order. |
| `governance_regime.enforcement_capacity` | `world_level` | Institutional enforcement capacity is a property of the governance environment. |
| `governance_regime.international_coordination` | `world_level` | Coordination level (`fragmented` to `global_consensus`) is an inter-state world property. |
| `alignment_and_control.alignment_maturity` | `per_system` | Alignment maturity characterizes how well a specific system is aligned to its objectives. |
| `alignment_and_control.corrigibility` | `per_system` | Corrigibility is a per-system control property. |
| `alignment_and_control.deception_risk` | `per_system` | Propensity for deceptive alignment is an individual system property; never collapsed into a world-level max. |
| `geopolitical_competition.race_intensity` | `world_level` | Competitive pressure characterizes the shared strategic environment across actors. |
| `geopolitical_competition.polarity` | `unclear` | Multi-scope: derived from system count/capability distribution or set as a world-level constraint. |
| `geopolitical_competition.espionage_and_proliferation` | `world_level` | Leakage and proliferation rate describes the shared security environment. |
| `human_ai_relationship.integration_mode` | `unclear` | Could vary per system or describe the dominant societal mode of integration. |
| `human_ai_relationship.human_agency_preservation` | `unclear` | Multi-scope: spans per-system design, institutional capacity, and derived aggregate effect. |
| `human_ai_relationship.societal_trust` | `world_level` | Public trust in AI systems is an aggregate societal attitude. |
| `technological_concentration.market_structure` | `unclear` | Parent `monopoly` conflicts with multiple independent systems; requires human rule or derivation. |
| `technological_concentration.open_source_viability` | `world_level` | Ecosystem-wide viability of open-weights models is a shared technological condition. |
| `technological_concentration.frontier_actor_count` | `derived` | Derived deterministically from the number of composed independent systems (and any nested sub-actors). |
| `asi_emergence.emergence_mode` | `per_system` | How a given system emerges (e.g., breakout vs. oracle) is specific to that system. |
| `asi_emergence.takeoff_speed` | `per_system` | Takeoff speed characterizes each system's transition dynamics. |
| `asi_emergence.strategic_decisiveness` | `unclear` | Multi-scope: per-system property with a potential derived collective balance measure. |
| `multi_asi.number_of_asis` | `derived` | Derived from composition arity (`two_to_three` or `many`). |
| `multi_asi.capability_distribution` | `derived` | Derived deterministically from the composed parents' per-system capability profiles. |
| `multi_asi.inter_asi_alignment` | `relational` | Aggregate summary of the pairwise inter-ASI relationship graph. |
| `multi_asi.inter_asi_interaction` | `relational` | Aggregate summary of the pairwise inter-ASI interaction graph. |
| `multi_asi.control_structure` | `relational` | Control/nesting structure across the composed systems (`independent` vs. `nested`). |
| `multi_asi.relationships` | `relational` | Pairwise relationship edges (`source`, `target`, `alignment`, `interaction`) supporting asymmetric/heterogeneous ties. |

*(Note: `parameter_schema.json` has no `controlling_actor` field; actor count and control are represented via `technological_concentration.frontier_actor_count` and `multi_asi.control_structure`.)*

## 2. Selectable Rules for World-Level Parameters

Once approved in `config/composition.yaml` (`world_level_rule`), exactly one of the following three rules is used:

- **Rule A — Designated Parent Copy (`copy_designated_parent`, non-default):**  
  Copies `world_level` parameters from a designated parent (`designated_parent_index`). Because this imposes one parent's environmental assumptions and creates an implicit hierarchy, it is **not** the default and requires explicit `justification` and `bias_warning_acknowledged: true` in `config/composition.yaml`. Outputs record that `world_level` parameters were inherited rather than independently derived.
- **Rule B — Matrix-Constrained Selection (`matrix_constrained_selection`):**  
  Filters candidate `world_level` values to those with zero `inconsistent` pairs against all parents' `per_system` profiles under `config/consistency_matrix_v2.yaml`, and selects deterministically using a recorded `seed`.  
  *Explicit epistemic distinction:* **Consistency** (no prohibited parameter combinations in the matrix) $\neq$ **Plausibility** (coherent under the modeled world) $\neq$ **Probability** (likelihood of the configuration). Matrix consistency is never treated as a probability estimate or zero-uncertainty guarantee.
- **Rule C — Documented Conservative Combination (`conservative_combination`):**  
  Applies **only** to approved `world_level` parameters (never to `per_system` parameters such as `recursive_self_improvement_rate` or `deception_risk`, nor to `unclear` parameters such as `algorithmic_efficiency_gain`):
  - **Numeric risk/pressure `world_level` fields** (`race_intensity`, `automation_displacement`):  
    $$v_{\text{composed}} = \max_{i \in \text{parents}} v_i$$
  - **Numeric safeguard/capacity `world_level` fields** (`enforcement_capacity`, `societal_trust`, `open_source_viability`):  
    $$v_{\text{composed}} = \min_{i \in \text{parents}} v_i$$
  - **Numeric macro `world_level` fields** (`productivity_multiplier`):  
    $$v_{\text{composed}} = \text{median}_{i \in \text{parents}}(v_i)$$
  - **Categorical `world_level` fields** (`regulatory_model`, `international_coordination`, `espionage_and_proliferation`, `hardware_bottleneck`, `distribution_model`): select the least-coordinated / highest-leakage parent value under a documented total order.

Optional `derived` metrics (such as `aggregate_capability_growth` from `per_system.recursive_self_improvement_rate` or `multi_asi.aggregate_deception_exposure` from `per_system.deception_risk`) require an explicit versioned formula, input dependencies, and validation rules, and **never** overwrite the individual `per_system` values.

## 3. Parent-Selection Filters, Independence, and Safeguards

1. **Parent-selection defaults:** `horizon_window_years: 3`, `peers_offset_years: 2`, `require_same_schema_version: true`, `require_pinned_model_digest: true`, `require_status: "well-formed"`, `exclude_unreviewed_import: true`, `max_parent_reuse: 3`, `parents_per_composition: [2, 3]`, `narrative_extraction_enabled: false`.
2. **Evidence independence beyond signal Jaccard:** Retain `max_signal_overlap: 0.50` ($J(A,B) = |A \cap B| / |A \cup B|$), and additionally measure and report **source provenance overlap**, **shared assumption overlap**, and **common model lineage** to distinguish signal diversity from evidence independence.
3. **Additional required safeguards:**
   - **Approval binding:** `approved_config_hash`, `classification_version`, `approval_scope`, `approval_revoked_at`, `approval_status`.
   - **Composition provenance (`composition_provenance`):** `composition_id`, `parent_ids`, `parent_digests`, `schema_version`, `composition_rule`, `random_seed`, `classification_version`, `consistency_matrix_version`, `configuration_hash`, `timestamp`.
   - **Uncertainty propagation (`uncertainty`):** `propagation_method`, `parent_uncertainty`, `derived_uncertainty`, `unresolved_parameters`.
   - **Contradiction handling:** Explicit policy (`reject`, `preserve_both`, `branch`, or `human_adjudication`)—never silently resolve substantive parent conflicts.
   - **Derived parameter validation & stability testing:** Versioned formulas with input-dependency checks and sensitivity testing across alternative parent combinations and rules.

## 4. Eleven-Step Composition Pipeline

1. **Parent validation** (schemas, provenance, pinned model digests, quality status).
2. **Independence assessment** (signal Jaccard, source, assumption, and model-lineage overlap).
3. **Parameter classification** (verify against approved classification registry; block if any `unclear` remains).
4. **Per-system preservation** (retain each ASI's `per_system` parameters distinctly).
5. **World-level resolution** (apply approved `world_level_rule`).
6. **Relational construction** (build `multi_asi.relationships` pairwise edge list/graph).
7. **Derived parameter calculation** (compute `derived` fields with explicit formulas and provenance).
8. **Post-composition consistency validation** (check completed composition against `consistency_matrix_v2.yaml` and `ParameterValidator`).
9. **Uncertainty propagation** (preserve parent uncertainty and unresolved assumptions).
10. **Provenance generation** (record all parent references, rule versions, seeds, and `configuration_hash`).
11. **Human approval** (require sign-off before downstream use).
