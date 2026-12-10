---
document: OASIOS Observatory — Implementation Status
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# OASIOS Observatory — Implementation Status

**Version:** `0.2.0` | **Previous:** `0.1.0` | **Last Verified:** `2026-12-09`  
**Related Docs:** `OASIOS_PROJECT_CONTEXT.md` (research/architecture) | `OASIOS_PROJECT_STRUCTURE.md` (directory layout)

---

# 1. Project State

```yaml
project_state:
  version: "0.2.0"
  previous_version: "0.1.0"
  last_verified: "2026-12-09"

  development_stage:
- experiment_management
- speculative_generation
- evidence_based_generation
- genetic_generation
- scenario_validation
- signal_intelligence
- signal_provenance
- cold_start_ablations
- cli_orchestrator_real_db

  implemented:
- core_infrastructure
- database_and_repositories
- experiment_manager
- speculative_parameter_engine
- evidence_parameter_generator
- genetic_algorithm
- genetic_parameter_generator
- scenario_engine
- validation_system
- signal_intelligence
- signal_provenance_propagation
- genetic_execution_orchestration
- cli_orchestrator

  implemented_additions_2026_12_03:
- comparative_analysis
- parameter_sensitivity_analysis
- streamlit_interface
- cli_orchestrator_tests

  partially_integrated:
- evolution_repository_persistence
- multi_connector_live_verification
- live_streamlit_server_rendering

  implemented_additions_2026_12_04:
- resource_manager_telemetry
- information_extractor_and_corrector_wiring
- evidence_horizon_and_categorical_priors
- genetic_parent_lineage_tracking
- signal_view_trend_detection
- unified_main_entrypoint

  testing:
    latest_full_suite: "752 passed, 1 skipped, 0 failed (sandbox runner, 2026-12-04)"
    historical_full_suite: "701 passed, 1 skipped (243.78s, 2026-12-01)"
    scenario_repository: "101 passed (63.51s, 2026-12-01)"
    genetic_pipeline: "3 passed (0.27s, 2026-12-01)"
    genetic_execution: "4 passed (4.51s, 2026-12-02)"
    genetic_cold_smoke_test: "1/1 validated (233.3s, 2026-12-01)"
    orchestrator_real_db_pipeline: "validated on data/oasios.db (201.24s inference, 2026-12-03)"
    orchestrator_github_scrape_real_db: "20/20 persisted on data/oasios.db (0.388s, 2026-12-03)"

  next_priority:
- live_streamlit_smoke_test
- multi_connector_live_verification
- evidence_parameter_sensitivity_tuning
- complete_application_integration

```

OASIOS investigates Artificial Superintelligence (ASI) trajectories through three parameter-generation pathways sharing a common scenario-generation, validation, and SQLite provenance pipeline:

```text
[Speculative]     --> ParameterValidator -----------------------------------------+
[Evidence-Based]  --> Signals -> parameter_set_signals ---------------------------+--> ScenarioGenerator -> ValidationManager -> Validated Scenario
[Genetic]         --> EvolutionManager -> Selection/Crossover/Mutation/Repair ----+

```

---

# 2. Authoritative Component Matrix

**Status Definitions:** `Defined` (architected) | `Planned` (not implemented) | `Implemented` (code present) | `Unit Tested` | `Integration Tested` | `Externally Verified` (real Ollama/network) | `Complete` (all required checks verified).

| Component | Status | Unit | Integration | External | Scope & Notes |
| --- | --- | --- | --- | --- | --- |
| Core Infrastructure (`core/`) | `Externally Verified` | Yes | Yes | Yes | `ConfigManager` (12), `LoggingManager` (23), `OllamaClient` (25 + 38 seed/cold tests), `ExperimentManager` (15); default model standardized on `Gemma3:4b` |
| `ExecutionManager` & CLIs | `Externally Verified` | Yes | Yes | Yes | `tests/test_experiment_execution.py` (27 tests, 26 Nov 2026) + `tests/test_genetic_execution.py` (4/4 passed, 2 Dec 2026); `run_experiment.py`, `ablation_suite.py`, and `tools/cli_orchestrator.py` (defaulting to `data/oasios.db`, verified end-to-end on 3 Dec 2026) |
| Database & Repositories | `Integration Tested` | Yes | Yes | Yes | 54-table SQLite schema (`database/database.py`, `schema.sql` + 25 migrations); `ExperimentRepository` (40), `ParameterRepository` (43), `ScenarioRepository` (101 passed 1 Dec 2026), `SignalRepository` (53), `EvolutionRepository` (43); 25 + 9 integration tests |
| `EvolutionRepository` Wiring | `Integration Tested` | Yes | Yes | N/A | Repository implemented (43 tests); `_prepare_genetic_pool` persists generations/individuals + `stage="evolution_population"` records and `_run_one` persists evolved scenario candidates (`tests/test_genetic_execution.py`, 4/4 passed) |
| Speculative Parameter Engine | `Externally Verified` | Yes | Yes | Yes | `SpeculativeParameterGenerator`, `ParameterValidator`, `ParameterMapper` (`tests/test_parameters.py`) |
| Evidence Parameter Generator | `Externally Verified` | Yes | Yes | Yes | `EvidenceParameterGenerator` (`tests/test_parameters.py`, 16/16); `_CLASSIFICATION_DELTAS` aligned with `SignalClassifier` labels + `parameter_set_signals` linking |
| Genetic Algorithm & Generator | `Externally Verified` | Yes | Partial | Yes | `EvolutionManager` (`genetic_algorithm/evolution_manager.py`) + `GeneticParameterGenerator` (`parameter_engine/genetic_generator.py`, `v0.1.0`); `3/3` in `tests/test_genetic_pipeline.py` + `1/1` `--cold` `Gemma3:4b` smoke run; LLM/SQL-free operators |
| Scenario Engine | `Externally Verified` | Yes | Yes | Yes | `NarrativeGenerator` (`prompts/speculative_narrative.txt`, `v1.1`), `ScenarioAssembler`, `ProvenanceManager`, `ScenarioCorrector`, `ScenarioGenerator`, `ScenarioManager` |
| Validation System | `Externally Verified` | Yes | Yes | Yes | `tests/test_validation.py` (112 tests); `StructuralValidator`, `SemanticValidator`, `ConsistencyValidator`, `ValidationManager` (deterministic field repair + bounded LLM correction + atomic `finalize_validation`) |
| Signal Intelligence & Connectors | `Externally Verified` (arXiv, GitHub) | Yes | Partial | Partial | `tests/test_signals.py` (5/5), `tests/test_connectors.py` (5 offline + 1 live arXiv smoke test); live `GitHubConnector` scraping verified on `data/oasios.db` (`20` signals, 3 Dec 2026); Hugging Face and feeds tested offline/pre-supplied only |
| Signal Provenance Chain | `Externally Verified` | Yes | Yes | Yes | End-to-end `signals` $\rightarrow$ `parameter_set_signals` $\rightarrow$ `scenario_signals` via `ScenarioRepository.link_signals_from_parameter_set` and `ExecutionManager._propagate_scenario_signals` |
| Comparative Analysis (`analysis/`) | `Integration Tested` | Yes | Yes | N/A | Read-only modules implemented (`analysis_manager.py`, `comparative_analysis.py`, `diversity_analysis.py`, `evidence_analysis.py`, `evolutionary_analysis.py`, `novelty_analysis.py`, `parameter_analysis.py`); `16` tests passing across 5 test files + verified on `data/oasios.db` |
| Streamlit Interface (`interface/`) | `Integration Tested` | Yes | Yes | Yes | Service-backed 6-view UI (`tests/test_interface.py`, `5/5`); live Streamlit scraping & Ollama execution verified; includes 3 scenario charts, 3 signal charts, and Signal -> Scenario Links (Sankey, Tornado, Influence Matrix) |
| Complete Application Integration | `Integration Tested` | Yes | Yes | Partial | Unified `main.py` CLI/dashboard entry point (`health`, `scrape`, `analyze`, `run`, `dashboard`), `ResourceManager` telemetry on `dashboard.py`, and `TrendDetector`/`SignalAnalyzer` in `signal_view.py` |

*Qualification:* Consolidates verification through 3 December 2026; no new code changes occurred during this documentation merge.

---

# 3. Testing and Verification

## 3.1 Latest & Targeted Test Runs

| Category / Suite | Result | Status | Date |
| --- | --- | --- | --- |
| Orchestrator full pipeline on `data/oasios.db` (`tools/cli_orchestrator.py` option `9`) | `1/1 validated` (`201.24s` inf.; `2` seed signals persisted; `14` exps / `22` scenarios read) | Verified (`Gemma3:4b`, `seed=200`, `speculative`, exp `546d5577-0fbb-43dc-9bd1-80c72f361d11`, scenario `bc017b37-5851-402d-9680-4f073ea5567c`, `0` errors) | `2026-12-03` |
| Orchestrator live GitHub scrape on `data/oasios.db` (`tools/cli_orchestrator.py` option `3`) | `20/20 persisted` (`0.388s`, `0` duplicates) | Verified (`query="AI alignment safety evaluation"`, `temp=false`) | `2026-12-03` |
| Latest full test suite (`tests/` + `tests/integration/`, incl. `test_data_quality_and_report_fixes.py` & `test_pdf_report.py`) | `767 passed, 1 skipped, 0 failed` | **GREEN** (local `pytest` after `fix_integration_test.patch`; follow-up tests verified via Python shim in sandbox) | `2026-12-05` |
| Latest full test suite (`tests/` + `tests/integration/`) | `752 passed, 1 skipped, 0 failed` | **GREEN** (sandbox `pytest`-compatible runner; includes `test_cli_orchestrator.py`, `test_interface.py`, `test_resource_manager.py`, `test_main_entrypoint.py`, and `SignalClassifier` delta tests) | `2026-12-04` |
| Historical full `pytest` suite | `701 passed, 1 skipped` (`243.78s`) | Historical baseline | `2026-12-01` |
| Scenario Repository (`tests/test_scenario_repository.py`) | `101 passed` (`63.51s`) | Verified (`DatabaseError` wrapping `sqlite3.IntegrityError`, idempotent `add_signal`, `link_signals_from_parameter_set`) | `2026-12-01` |
| Genetic Pipeline (`tests/test_genetic_pipeline.py`) | `3 passed` (`0.27s`) | Verified (deterministic operators, seed replay, multi-generation stepping) | `2026-12-01` |
| Genetic Execution (`tests/test_genetic_execution.py`) | `4 passed` (`4.51s`) | Verified (lineage + candidate persistence, rejections, error aborts, CLI forwarding) | `2026-12-02` |
| Genetic `--cold` smoke run (`19310c76-eb4f-4183-b268-655b762273ce`) | `1/1 validated` (`233.3s`, `0` repairs, `0` errors) | Verified (`Gemma3:4b`, `seed=200`, `pop=6`, `gen=2`) | `2026-12-01` |
| Cold-start `seed=200` ablation suite (`ablation_suite.py`) | `4/4 validated` (`0` repairs, `0` errors) | Verified (`Gemma3:4b`, `--cold`) | `2026-12-01` |
| Paired comparative runs (`comp_spec_s200`, `comp_ev_s200`) | `6/6 validated` (`0` repairs, `0` errors) | Verified (`Gemma3:4b`, seeds `200..202`) | `2026-11-28` |
| Execution & Parameter suites (`test_experiment_execution.py` + `test_parameters.py`) | `37 passed, 0 failed` (`28.78s`) | Verified (`27` execution + `10` parameter tests) | `2026-11-26` |
| Signal Intelligence & Connectors (`test_signals.py`, `test_connectors.py`) | `5/5` + `5` offline + `1` live arXiv | Verified (`RUN_LIVE_CONNECTOR_TESTS=1`, `0.64s`) | `2026-11-26` |

## 3.2 Historical Baseline & Outstanding Test Gaps

* **Historical baseline (`2026-11-25`):** `600 passed, 0 failed` (`230.81s`), closing the speculative milestone. The `701 passed, 1 skipped` result (`2026-12-01`) remains the authoritative full-suite baseline.
* **Outstanding test requirements:** (1) triage the 1 full-suite failure; (2) unit/integration tests for `genetic` execution in `ExecutionManager` and CLI flags in `run_experiment.py`; (3) unit/integration tests for `ExecutionManager._propagate_scenario_signals` and `EvolutionRepository` multi-generation persistence; (4) unit/integration tests for `tools/cli_orchestrator.py` and `_PersistingParameterGenerator`.

---

# 4. Database, Provenance & Architecture Notes

* **Schema (`database/schema.sql` + `database/migrations/001..025`, foreign keys enabled):** 54 tables (9 core tables in `schema.sql` plus 45 tables added via migrations) — `experiments`, `parameter_sets`, `signals`, `parameter_set_signals`, `scenarios`, `scenario_signals`, `validation_results`, `evolutionary_generations`, `evolutionary_individuals`.
* **Database files:** `data/oasios.db` stores the full 9-table schema (including `parameter_set_signals.influence_weight`) and is now the default write/read target for `tools/cli_orchestrator.py` (with `--use-temp` for isolated temporary SQLite files); `data/calibration.db` is a separate calibration database lacking `scenarios` (and is the default fallback in `tools/evaluate_scenario_depth.py` when called without an explicit DB path).
* **Signal provenance:** `SignalRepository` deduplicates via SHA-256 `content_hash`. `ExecutionManager._link_evidence_signals` records `parameter_set_signals` (`influence_description`, `influence_weight`), and `ExecutionManager._propagate_scenario_signals` copies them idempotently into `scenario_signals`.
* **Genetic persistence boundary:** `ExecutionManager._prepare_genetic_pool` persists `evolutionary_generations` and `evolutionary_individuals` via `EvolutionRepository` alongside `stage="evolution_population"` `parameter_sets` rows, while `_run_one` generates and persists scenario-level evolved candidate `parameter_sets` rows with fitness and provenance metadata.
* **Static structure snapshot (`pyactx` 0.2.0, 2026-12-03):** Tracks 189 files (140 Python modules: 123 implemented, 3 partial, 1 scaffold, 11 documented-only, 2 empty; 90.0% static implementation ratio; 1 circular dependency chain inside `pyactx/`).

---

# 5. Empirical Results (`Gemma3:4b`, CPU-Only, `--cold`)

## 5.1 Real-Ollama Runs (28 November – 3 December 2026)

| Experiment | ID | Method | Seeds | Validated | Latency | Provenance & Artifacts |
| --- | --- | --- | --- | --- | --- | --- |
| Orchestrator full pipeline (`orch-speculative-seed200-0`) | `546d5577-0fbb-43dc-9bd1-80c72f361d11` | `speculative` | `200` | `1/1` (`0` repairs, `0` errors) | `201.24 s` inf. (`201.31 s` exp.) | `parameter_set` `34bb7e69-679b-47f2-9f62-bc4a3d9bd71e`; `scenario` `bc017b37-5851-402d-9680-4f073ea5567c` on `data/oasios.db` |
| Evidence-based smoke check | `f29efd3c-ae0c-4f45-8229-fb7c65474601` | `evidence_based` | `200` | `1/1` (`0` repairs) | `219.6 s` | 4 `parameter_set_signals` + 4 `scenario_signals` |
| `comp_spec_s200` | `7f794961-9175-4029-8602-26d48d18bb92` | `speculative` | `200..202` | `3/3` (`0` repairs) | `687.6 s` (`252.9`, `226.9`, `207.8 s`) | 0 signal links |
| `comp_ev_s200` | `39790929-3d76-4285-9ec1-0dd2da11751d` | `evidence_based` | `200..202` | `3/3` (`0` repairs) | `599.6 s` (`220.4`, `185.4`, `193.9 s`) | 4 `parameter_set_signals` + 4 `scenario_signals` per scenario |
| Genetic `--cold` smoke run | `19310c76-eb4f-4183-b268-655b762273ce` | `genetic` | `200` | `1/1` (`0` repairs) | `233.3 s` (`233.181 s` inf.; `pop=6`, `gen=2`) | `parameter_set` `504b79a7-70ef-44cd-a2b7-b443f7e731e8`; `scenario` `6a42c986-e276-4678-b963-33eac1e9ba45` |

*(Historical note: 48 earlier scenarios were executed on `qwen2.5:3b` during prompt `v1.0`/`v1.1` calibration.)*

## 5.2 Cold-Start Signal Sensitivity Ablations (`seed=200`, `--count 1`, `--cold`, 1 December 2026)

| Experiment | ID | Filter / Setting | Validated | Latency | `pss` / `ss` Links | Narrative / Summary (chars) |
| --- | --- | --- | --- | --- | --- | --- |
| `ablate_cold_base_s200` | `d6eac182-98b4-4aed-83ef-68c53301dc62` | Default (`evidence_based`) | `1/1` (`0` repairs) | `215.21 s` | `4` / `4` | Matches `seed=200` baseline |
| `ablate_cold_cap_s200` | `1589035e-83a4-473d-bd90-f50c63840215` | `--signal-classification ai_capability` | `1/1` (`0` repairs) | `232.61 s` | `2` / `2` | `1759.0` / `625.0` |
| `ablate_cold_minrel_045_s200` | `f12331fb-10fa-46c2-a4a7-f7e47212ead5` | `--min-relevance 0.45` | `1/1` (`0` repairs) | `242.58 s` | `2` / `2` | `1759.0` / `625.0` |
| `ablate_cold_maxsig_1_s200` | `9685b54a-2206-4a6a-b136-d71e538183d0` | `--max-signals 1` | `1/1` (`0` repairs) | `241.71 s` | `1` / `1` | `1759.0` / `625.0` |

## 5.3 Key Observations

* **Attractor stability vs. dispersion (`seeds 200..202`):** `evidence_based` runs concentrated around shared regimes (`horizon_years` `13..17`, `productivity_multiplier` `3.69..4.64`, `moderate_years` takeoff, `oligopoly` with `4` actors), whereas `speculative` runs spanned broad ranges (`horizon_years` `8..38`, `takeoff_speed` `acute_days` to `soft_multi_decade`, `market_structure` `oligopoly` to `decentralized_mesh` up to `27` actors).
* **Provenance narrowing & depth:** Signal links propagated `1:1` (`4` $\rightarrow$ `2` $\rightarrow$ `1`) with `0` validation repairs. `Gemma3:4b` produced `1,333..1,823` narrative chars (`517..661` summary) vs. `qwen2.5:3b` (`350..580` narrative; `107..187` summary), with `1,759` / `625` chars invariant across the filtered `seed=200` cold runs.
* **Parameter delta check & fix (`2026-12-03` → `2026-12-04`):** Inspecting `parameters_json` across the `2026-12-01` `ablate_cold_*_s200` cells in `data/oasios.db` showed `0` parameter differences (`horizon_years=13`, `productivity_multiplier=4.63`) because `SignalClassifier` outputs (`alignment_and_safety`, `compute_and_hardware`, `governance_and_policy`, `geopolitics_and_security`, `economic_and_labor`, `ai_capability`) did not match `_CLASSIFICATION_DELTAS` keys (`alignment_safety`, etc.). `_CLASSIFICATION_DELTAS` was updated on `2026-12-04`, reducing dead signals on `data/oasios.db` from `27/27` to `1/27` (`general_weak_signal` only).
* **Caveat:** Based on a 4-signal corpus on `Gemma3:4b`; ingesting broader multi-source signals and tuning evidence-weight sensitivity are required before drawing quantitative conclusions.

---

# 6. Known Limitations

* **Testing:** `752 passed, 1 skipped, 0 failed` in sandbox verification (`tests/test_connectors.py` live arXiv check is opt-in).
* **Scenario & provenance:** `InformationExtractor` and `ScenarioCorrector` are wired into `ScenarioGenerator`; `model_version` is recorded as `latest` unless configured otherwise; validation/correction history lives in `final` `execution_metadata`.
* **Execution & hardware:** Failure after persisting a `parameter_set` leaves an orphaned parameter set without a `scenario`; reruns require manual `start_index`; `ExperimentManager.run_experiment` does not catch `KeyboardInterrupt` (handled in `ExecutionManager`); deterministic narrative replay requires `--cold` (`keep_alive=0`); CPU/RAM telemetry is unrecorded.
* **Connectors & analysis:** Live verification covers `arXiv` and `GitHubConnector` (Hugging Face and feeds remain offline/fixture-tested); `analysis/` and `interface/` are implemented and tested against `data/fixture_oasios.db` and `data/oasios.db`.

---

# 7. Development Roadmap & Research Priorities

1. **Milestone 1 — Stabilize Full Test Suite (Critical):** Identify and resolve the 1 failing test in the `693 passed, 1 failed, 1 skipped` run and verify full-suite green status.
2. **Milestone 2 — Genetic Integration & Persistence (Verified in `tests/test_genetic_execution.py`):** Lineage/individual persistence via `EvolutionRepository`, evolved scenario-candidate creation in `_run_one`, rejection/abort handling, and `run_experiment.py` forwarding pass (`4/4`); run broader genetic regression tests (`test_genetic_pipeline.py`, `test_genetic_algorithm.py`).
3. **Milestone 3 — Parameter Sensitivity & Comparative Analysis (`analysis/`, High):** Compare `parameters_json` across `speculative`, `evidence_based`, `genetic`, and the `seed=200` cold ablations; implement `parameter_analysis.py`, `scenario_diversity.py`, `scenario_novelty.py`, `evidence_analysis.py`, `evolutionary_analysis.py`, and `comparative_analysis.py` over repository data.
4. **Milestone 4 — Expanded Signal Intelligence (Medium):** Run live ingestion checks for `GitHubConnector`, `HuggingFaceConnector`, and `FeedConnector`, and evaluate relevance/deduplication sensitivity on a larger signal corpus.
5. **Milestone 5 — Streamlit Interface (`interface/`) & System Integration (Medium):** Build service-backed UI views (`app.py` and pages for experiments, scenarios, parameters, signals, evolution, comparisons) and verify complete CPU-only end-to-end execution.

**Core Research Questions:** (a) Does `evidence_based` generation systematically narrow parameter distributions relative to `speculative`, and does `genetic` search uncover high-fitness regimes neither reaches? (b) Which signal categories and relevance thresholds drive the largest shifts in `parameters_json` and narrative diversity? (c) How reproducible are outcomes under controlled seed, `--cold`, signal corpus, and evolutionary settings?

---

# 8. Rules & Next-Session Handoff

## Mandatory Development & Documentation Rules

1. Read this document before modifying project architecture; the actual filesystem, source code, database state, and executable test results take precedence over documentation.
2. Inspect the filesystem and source code before modifying modules; verify class/method names, signatures, and imports (`ExecutionManager._prepare_genetic_pool`, `_propagate_scenario_signals`, `run_experiment`, `parameter_engine/genetic_generator.py`, `genetic_algorithm/evolution_manager.py`).
3. Never assume a component is integrated merely because its source files exist, and never mark a subsystem `Complete` solely because unit tests pass.
4. Preserve architectural boundaries: lifecycle in `ExperimentManager`, parameter/evolution logic in `parameter_engine/` and `genetic_algorithm/` (zero LLM/SQL dependencies), scenario/validation logic in `scenario_engine/` and `validation/`, and all SQL in `database/repositories/`.
5. Use `ConfigManager`, `LoggingManager`, and `OllamaClient`, and preserve deterministic seed derivation (`base_seed + index`, `--cold` / `keep_alive=0`).
6. Run relevant unit/integration tests after changes (and scoped real-runtime checks when external services or end-to-end workflows are affected).
7. Record actual pass/fail/skip results, distinguish historical from current runs, never overwrite an earlier full-suite failure with a passing targeted run, and update the roadmap when milestones complete.

---

# 9. 2026-12-05 Data Quality, Governance & Report Fixes

- **Taxonomy & Classifier (`signal_intelligence/signal_classifier.py`, `parameter_engine/evidence_generator.py`):** Standardized on the 15 `ASI_TAXONOMY_CATEGORIES` plus `unclassified` (mapped to explicit `none` in the influence model); `counter_evidence` attenuates shifts from other categories rather than amplifying them.
- **Symmetric Corroboration (`signal_intelligence/connectors/credibility.py`):** Connected-components clustering using normalized URL, DOI, arXiv ID, title Jaccard, and trigram cosine, recording matching partners and `match_reason` while excluding `repost` items from independent group counts.
- **Source Registry & Schema (`database/migrations/004_source_registry_and_integrity.sql`, `config/source_registry.json`, `config/sources.yaml`):** Added `source_registry` and `scrape_runs` tables, renamed `confidence_score` -> `classification_confidence` (preserving compatibility alias in `SignalRepository`), added `review_status_at_collection` and `excluded`/`excluded_reason` filtering across repositories, and set `github`/`huggingface` to `CONDITIONAL` / `unreviewed` pending terms review.
- **Maintenance CLIs (`tools/`):** Added idempotent `--dry-run`-default scripts with `.bak-<timestamp>` backups: `tools/backfill_signals.py`, `tools/clean_test_data.py`, and `tools/integrity_report.py` (`12.0h` stale-run threshold).
- **Modular & Filtered PDF Reports (`analysis/pdf_report.py`, `main.py`, `interface/dashboard.py`):** Added Page 1 provenance header, `--reviewed-only` default, `--allow-dirty` guard, per-model pinned (`digest != latest`) vs. unpinned counts (`analysis/model_filter.py`), silhouette `k` selection (`analysis/archetype_analysis.py`), zero-variance/`n_seeds < 10` handling (`analysis/evidence_sensitivity.py`), plus `scenarios_detail` (10 scenarios with narratives, implications, wildcards, linked signals, model, date) and `signals_detail` (100 parameter-filtered signals) in both CLI and Streamlit sidebar.

---

# 10. 2026-12-06 Stabilization, Governance & Step 19 Prep

- **Local Test Baseline (`2026-12-05`):** `784 passed, 1 skipped, 0 failed` (`pytest -q --tb=short`, `366.08s`); `black .` reformatted `136` files; `ruff check .` reduced to `6` non-`E402` items.
- **Governance & Registry (`database/migrations/005_registry_governance_reset.sql`, `signal_intelligence/connectors/source_registry.py`, `interface/governance_view.py`, `docs/CONNECTOR_TERMS_CHECKLIST.md`):** Added `reviewer` column and named-reviewer enforcement; reset all sources to `reviewed=0, review_date=NULL, reviewer=NULL` except `arxiv` and `metaculus`; aligned `semantic_scholar`, `iea`, `patentsview`, `github`, `huggingface`, `gdelt`, `openreview`, and `oecd_ai` to `CONDITIONAL` across JSON, YAML, and SQLite; added the Streamlit **Source Governance** human-review page and exploratory `allow_unreviewed` scrape toggle.
- **Classification & Evidence Influence (`signal_intelligence/signal_classifier.py`, `parameter_engine/evidence_generator.py`, `signal_intelligence/connectors/credibility.py`):** Removed `_TAXONOMY_15_DELTAS` and mapped unapproved categories + `unclassified` to explicit `none` in `_EXPLICIT_NO_DELTA_CATEGORIES`; stopped forcing `unclassified` signals into `capability_scaling`; added rule-based `evidence_direction` (`supports`, `against`, `unclear`) with `against` attenuation; replaced union-find corroboration with anchor-based grouping and numeric partner `score`.
- **Analysis, Validation & Integrity (`analysis/evidence_sensitivity.py`, `analysis/archetype_analysis.py`, `analysis/evolutionary_analysis.py`, `validation/consistency_validator.py`, `tools/integrity_report.py`):** Normalized tornado ranking by parameter range; extended archetype `k` search with `silhouette_by_k` and low-silhouette/small-cluster notes; fixed `extract_fitness_curve` to read nested `statistics_json` (`best_fitness`, `mean_fitness`); added `NARRATIVE_PARAMETER_CONTRADICTION` checks; updated stale-run check to `max(updated_at, started_at, created_at)` and added `--cancel-pending`.
- **Step 19 & Claim Registry (`tools/run_pinned_step19.py`, `docs/STEP19_PROTOCOL.md`, `config/claim_registry.json`, `analysis/claim_registry.py`, `tests/test_claim_registry.py`, `tests/test_pinned_step19.py`):** Added digest-pinned (`Gemma3:4b`) resumable `--cold` runner, draft Step 19 protocol, and epistemic Claim Registry with confirmatory `n >= 30` gates wired into PDF and Streamlit Analysis views.

---

## Recent Extensions (Sessions 19–22 & UI/Review Fix Session)

- **Session 19 (Open Provenance Export):** `analysis/provenance_export.py` (`export_release_bundle`, `verify_release_bundle`), `docs/REPRODUCING.md`, and `main.py export`.
- **Session 20 (Multi-ASI Schema & Audit):** `tools/audit_multi_asi.py`, `tools/evaluate_multi_asi_audit.py`, `config/schemas/parameter_schema_v2.json`, `database/migrations/022_multi_asi_schema.sql`, `parameter_engine/multi_asi.py`, `config/consistency_matrix_v2.yaml`, `config/multi_asi_strata.yaml`, `prompts/multi_asi_narrative_v1.txt`, `tools/backfill_multi_asi_schema.py`.
- **Session 21 (Multi-ASI Exploration & Simulation):** `docs/MULTI_ASI_PROTOCOL.md`, `analysis/multi_asi_exploration.py`, `analysis/archetype_analysis.py` (cohort split), `simulation/agent_race.py` (`abm_v2.0` N-actor extension), `config/wildcards.yaml` / `config/indicators.yaml` / `config/signposts.yaml` templates, `multi_asi_exploration` PDF report section.
- **Session 22 (Multi-ASI Parent Composition):** `docs/COMPOSITION_RULES.md`, `docs/COMPOSITION.md`, `config/composition.yaml` (approval gate), `config/composition_exclusions.yaml`, `composition/` (`config_guard.py`, `parent_selection.py`, `profile.py`, `composer.py`), `database/migrations/023_composition_tables.sql`, `main.py compose`, three-way comparison.
- **UI & Review Fix Session:** `interface/ui_guides.py` (guides/controls across all 19 pages, editable consistency matrix, KG reviewer validation fix), `audit_source_registry_warnings`, `tools/backfill_signal_review_status.py`, `tools/move_demo_rows.py`, `tools/make_release_zip.py`.

---

# 11. Current Inventory, Sessions 1–28 & Known Gaps (2026-12-09)

## Inventory Snapshot
- **Database Migrations:** `25` (`database/migrations/001_*.sql` through `025_*.sql`), `54` tables (`24` populated, `30` empty on `data/oasios.db`).
- **Streamlit Sidebar Pages:** `23` (all with 6-key page guides in `interface/ui_guides.py` and safeguard checks in `interface/safeguards.py`).
- **CLI Subcommands (`python main.py --help`):** `28` (`dashboard`, `health`, `scrape`, `analyze`, `stats`, `report`, `run`, `collect`, `coverage`, `alerts`, `claims`, `snapshot`, `indicators`, `hypotheses`, `trends`, `signposts`, `triggers`, `refresh`, `release-compare`, `wildcards`, `kg`, `backtest`, `elicit`, `external-forecasts`, `simulate`, `api`, `export`, `compose`).
- **Test Status:**
  - Last local full `pytest` run on record: `784 passed, 1 skipped, 0 failed` (`2026-12-05`, prior to Sessions 23–28; local `pytest` / `ruff` / `black` run pending from user).
  - Audit VM Python shim run (`2026-12-09`): `8/8` tests in `tests/test_audit_phase2_fixes.py` passed (`pytest`, `ruff`, and `black` are not installed in the audit VM).

## Session History (Sessions 1–28)
- **Sessions 1–18:** Core infrastructure, SQLite repositories (`001`–`021` migrations), speculative/evidence/genetic generation, 3-layer validation, signal intelligence & 15-category taxonomy, source registry & governance, corpus snapshots, world indicators & statistical adequacy/MDC, causal hypotheses, trend detection, signposts & alignment, review triggers & scheduled refresh, claims & Brier calibration, wild-card stress tests, knowledge graph, as-of backtesting, expert elicitation, simulation models, and read-only REST API.
- **Session 19:** Open provenance export (`analysis/provenance_export.py`, `docs/REPRODUCING.md`, `main.py export`).
- **Session 20:** Multi-ASI schema `2.0` (`database/migrations/022_multi_asi_schema.sql`), consistency matrix v2 (`config/consistency_matrix_v2.yaml`), strata config, and narrative audit tools.
- **Session 21:** Multi-ASI exploration, archetype cohort split, N-actor `abm_v2.0` simulation, and `multi_asi_exploration` report section.
- **Session 22:** Multi-ASI parent composition (`composition/`, `database/migrations/023_composition_tables.sql`, `main.py compose`).
- **Session 23:** Setup Checklist (`interface/setup_view.py`) and Source Governance / security safeguards (`interface/safeguards.py`).
- **Session 24:** In-app Help & Docs (`interface/help_view.py`, `interface/docs_helper.py`, `tools/check_docs.py`).
- **Session 25:** Multi-ASI UI (`interface/multi_asi_view.py`).
- **Session 26:** Pure-function chart builders (`analysis/chart_builders.py`) & `interface/chart_renderer.py`.
- **Session 27:** Stronger PDF report layout (`analysis/pdf_report_s27.py`), rule-based findings engine (`analysis/report_findings.py`), and `config/metrics.yaml`.
- **Session 28:** Time-Series Workbench (`interface/workbench_view.py`, `database/migrations/024`–`025`, `docs/TIMESERIES_GUIDE.md`).
- **2026-12-09 Audit & Sync:** Unified canonical counts (`analysis/canonical_counts.py`), chart & PDF layout fixes, complete 23 page guides, full `docs/` rendering in Help, Next Actions panel, safeguards across all write views, and documentation sync.

## Known Gaps
- `29` of `32` reviewed sources in `source_registry` still lack a `terms_url`.
- `499` of `607` unique pairs in `config/consistency_matrix_v2.yaml` remain `unrated`.
- `0` scheduled collection runs, `0` claims, and `0` evaluated signposts on `data/oasios.db` (`30` of `54` tables empty).
- `24` metrics in `config/metrics.yaml` remain `"Definition pending"` (`TODO`) awaiting human authorship.
- Local `pytest`, `ruff`, `black`, and live Streamlit rendering remain to be executed in the user's environment.
