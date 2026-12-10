---
document: OASIOS Glossary
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# OASIOS Glossary

- **Adequacy**: A pre-analysis data-sufficiency gate for indicator series (`adequate`, `marginal`, or `insufficient`) based on observation count, cadence coverage, and missingness.
- **analysis_plan**: A pre-registered question, series, recipe, parameters, cut-off date, and no-effect criterion hashed before execution (`plan_hash`).
- **Archetype**: A cluster of generated scenario parameter profiles produced by deterministic clustering (silhouette-selected `k` with a minimum cluster size constraint); archetypes are exploratory groupings, never probability estimates.
- **Claim**: An immutable, short-horizon, binary or numeric falsifiable statement registered with an explicit target date, resolution source, and optional Brier probability prior.
- **Consistency matrix**: A human-authored, versioned lookup table (`config/consistency_matrix.yaml` and `config/consistency_matrix_v2.yaml`) rating pairwise parameter combinations as `consistent`, `conditional`, `inconsistent`, or `unrated`.
- **doubling_time**: Estimated periods required for a quantity to double under a constant log-linear growth rate (`ln(2) / slope`), conditional on the model structure.
- **Hypothesis**: A versioned causal or structural assumption in `causal_hypotheses` linking a cause (`indicator`, `signal_category`, `parameter`, or `event`) to an effect, with explicit mechanism, rationale, and human author.
- **independent ASI system** *(draft, for human approval)*: A system with its own goals that is controlled by a distinct actor. Instances or components of one system, and a collective that acts as one agent, count as one system.
- **Indicator alignment**: Independent evidence-alignment counts per archetype (`aligned`, `mixed`, `contradicted`, `not_applicable`) from active signposts; values are not normalized across archetypes and are not probabilities or likelihoods.
- **Influence model**: The deterministic mapping (`_CLASSIFICATION_DELTAS` in `parameter_engine/evidence_generator.py`) from 15-category signal classifications to scenario parameter adjustments (`none` for unmapped categories).
- **MDC**: Minimum Detectable Change — The smallest shift or effect size detectable in an indicator series given its length, variance, and test alpha; non-detection below MDC does not imply no change occurred.
- **Multi-ASI**: The schema `2.0` parameter block (`number_of_asis`, `capability_distribution`, `inter_asi_alignment`, `inter_asi_interaction`, `control_structure`, `frontier_actor_count`, `relationships`) representing multiple independent ASI systems.
- **real_time**: Observations collected and time-stamped as they occurred (`backfilled = 0`).
- **retrospective**: Observations backfilled from historical archives using publication or event dates (`backfilled = 1`), reflecting historical availability rather than real-time awareness.
- **Reviewed source**: A signal or indicator source in `source_registry` (`reviewed = 1`) whose access class (`OPEN`, `CONDITIONAL`, `EXCLUDED`), license, and `terms_url` have been audited by a human reviewer.
- **Scenario**: A structured parameter configuration paired with a narrative generated under `speculative`, `evidence_based`, `genetic`, or `composed` pathways; scenarios are exploratory possibilities, never probability estimates.
- **series_definition**: An immutable, versioned specification of a time series (source, query, frequency, transformation, time basis, mode).
- **Signpost**: A human-authored observable condition linked to an indicator, trend, or signal query and associated with one or more scenario archetypes.
- **Snapshot**: An immutable, SHA-256-hashed frozen corpus of signals (`corpus_snapshots`) used to anchor reproducible analysis, evidence-based generation, and backtesting.
- **Weak signal**: A collected external article, filing, or data item in `signals`, classified into the 15-category ASI taxonomy (or `unclassified`) with source provenance and review status.
- **Well-formed**: A scenario or parameter configuration that passes structural schema validation, semantic rules, and consistency-matrix checks; `well-formed` indicates internal consistency rather than empirical truth or probability.
- **Backtesting**: As-of historical replay (`python main.py backtest`) of stored snapshots without look-ahead leakage (`excluded_backfilled`).
- **Elicitation**: Structured anonymous Delphi-style expert probability rounds (`python main.py elicit`) keeping `human` and `llm` panelists separate.
- **Stress test**: Deterministic wild-card perturbation checks (`python main.py wildcards`) evaluating parameter coherence under the consistency matrix without generating narratives.
