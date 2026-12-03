# OASIOS Observatory — Implementation Status

**Version:** `0.2.0` | **Previous:** `0.1.0` | **Last Verified:** `2026-12-03`  
**Related Docs:** `OASIOS_PROJECT_CONTEXT.md` (research/architecture) | `OASIOS_PROJECT_STRUCTURE.md` (directory layout)

---

# 1. Project State

```yaml
project_state:
  version: "0.2.0"
  previous_version: "0.1.0"
  last_verified: "2026-12-03"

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

  planned:
- complete_application_integration

  testing:
    latest_full_suite: "727 passed, 1 skipped, 0 failed (sandbox runner, 2026-12-03)"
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

| Component                          | Status                                | Unit   | Integration   | External  | Scope & Notes                                                                                                                                                                                                                                                                        |
|------------------------------------|---------------------------------------|--------|---------------|-----------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Core Infrastructure (`core/`)      | `Externally Verified`                 | Yes    | Yes           | Yes       | `ConfigManager` (12), `LoggingManager` (23), `OllamaClient` (25 + 38 seed/cold tests), `ExperimentManager` (15); default model standardized on `Gemma3:4b`                                                                                                                           |
| `ExecutionManager` & CLIs          | `Externally Verified`                 | Yes    | Yes           | Yes       | `tests/test_experiment_execution.py` (27 tests, 26 Nov 2026) + `tests/test_genetic_execution.py` (4/4 passed, 2 Dec 2026); `run_experiment.py`, `ablation_suite.py`, and `tools/cli_orchestrator.py` (defaulting to `data/oasios.db`, verified end-to-end on 3 Dec 2026)             |
| Database & Repositories            | `Integration Tested`                  | Yes    | Yes           | Yes       | 9-table SQLite schema (`database/database.py`, `schema.sql`, 17 tests); `ExperimentRepository` (40), `ParameterRepository` (43), `ScenarioRepository` (101 passed 1 Dec 2026), `SignalRepository` (53), `EvolutionRepository` (43); 25 + 9 integration tests                         |
| `EvolutionRepository` Wiring       | `Integration Tested`                  | Yes    | Yes           | N/A       | Repository implemented (43 tests); `_prepare_genetic_pool` persists generations/individuals + `stage="evolution_population"` records and `_run_one` persists evolved scenario candidates (`tests/test_genetic_execution.py`, 4/4 passed)                                             |
| Speculative Parameter Engine       | `Externally Verified`                 | Yes    | Yes           | Yes       | `SpeculativeParameterGenerator`, `ParameterValidator`, `ParameterMapper` (`tests/test_parameters.py`)                                                                                                                                                                                |
| Evidence Parameter Generator       | `Externally Verified`                 | Yes    | Yes           | Yes       | `EvidenceParameterGenerator` (`tests/test_parameters.py`, 10/10); weighted adjustments + `parameter_set_signals` linking                                                                                                                                                             |
| Genetic Algorithm & Generator      | `Externally Verified`                 | Yes    | Partial       | Yes       | `EvolutionManager` (`genetic_algorithm/evolution_manager.py`) + `GeneticParameterGenerator` (`parameter_engine/genetic_generator.py`, `v0.1.0`); `3/3` in `tests/test_genetic_pipeline.py` + `1/1` `--cold` `Gemma3:4b` smoke run; LLM/SQL-free operators                            |
| Scenario Engine                    | `Externally Verified`                 | Yes    | Yes           | Yes       | `NarrativeGenerator` (`prompts/speculative_narrative.txt`, `v1.1`), `ScenarioAssembler`, `ProvenanceManager`, `ScenarioCorrector`, `ScenarioGenerator`, `ScenarioManager`                                                                                                            |
| Validation System                  | `Externally Verified`                 | Yes    | Yes           | Yes       | `tests/test_validation.py` (112 tests); `StructuralValidator`, `SemanticValidator`, `ConsistencyValidator`, `ValidationManager` (deterministic field repair + bounded LLM correction + atomic `finalize_validation`)                                                                 |
| Signal Intelligence & Connectors   | `Externally Verified` (arXiv, GitHub) | Yes    | Partial       | Partial   | `tests/test_signals.py` (5/5), `tests/test_connectors.py` (5 offline + 1 live arXiv smoke test); live `GitHubConnector` scraping verified on `data/oasios.db` (`20` signals, 3 Dec 2026); Hugging Face and feeds tested offline/pre-supplied only                                    |
| Signal Provenance Chain            | `Externally Verified`                 | Yes    | Yes           | Yes       | End-to-end `signals` $\rightarrow$ `parameter_set_signals` $\rightarrow$ `scenario_signals` via `ScenarioRepository.link_signals_from_parameter_set` and `ExecutionManager._propagate_scenario_signals`                                                                              |
| Comparative Analysis (`analysis/`) | `Integration Tested`                  | Yes    | Yes           | N/A       | Read-only modules implemented (`analysis_manager.py`, `comparative_analysis.py`, `diversity_analysis.py`, `evidence_analysis.py`, `evolutionary_analysis.py`, `novelty_analysis.py`, `parameter_analysis.py`); `16` tests passing across 5 test files + verified on `data/oasios.db` |
| Streamlit Interface (`interface/`) | `Integration Tested`                  | Yes    | Yes           | No        | Service-backed views implemented (`__init__.py`, `dashboard.py`, `experiment_view.py`, `scenario_view.py`, `signal_view.py`, `evolution_view.py`, `analysis_view.py`); `tests/test_interface.py` (`2/2` with mocked `streamlit`) + read-only loaders verified on `data/oasios.db`    |
| Complete Application Integration   | `Planned`                             | No     | No            | No        | End-to-end cross-method workflow and CPU telemetry not yet verified as a unified system                                                                                                                                                                                              |

*Qualification:* Consolidates verification through 3 December 2026; no new code changes occurred during this documentation merge.

---

# 3. Testing and Verification

## 3.1 Latest & Targeted Test Runs

| Category / Suite | Result | Status | Date |
| --- | --- | --- | --- |
| Orchestrator full pipeline on `data/oasios.db` (`tools/cli_orchestrator.py` option `9`) | `1/1 validated` (`201.24s` inf.; `2` seed signals persisted; `14` exps / `22` scenarios read) | Verified (`Gemma3:4b`, `seed=200`, `speculative`, exp `546d5577-0fbb-43dc-9bd1-80c72f361d11`, scenario `bc017b37-5851-402d-9680-4f073ea5567c`, `0` errors) | `2026-12-03` |
| Orchestrator live GitHub scrape on `data/oasios.db` (`tools/cli_orchestrator.py` option `3`) | `20/20 persisted` (`0.388s`, `0` duplicates) | Verified (`query="AI alignment safety evaluation"`, `temp=false`) | `2026-12-03` |
| Latest full test suite (`tests/` + `tests/integration/`) | `727 passed, 1 skipped, 0 failed` | **GREEN** (sandbox `pytest`-compatible runner; includes `test_cli_orchestrator.py` & `test_interface.py`) | `2026-12-03` |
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

* **Schema (`database/schema.sql`, foreign keys enabled):** 9 tables — `experiments`, `parameter_sets`, `signals`, `parameter_set_signals`, `scenarios`, `scenario_signals`, `validation_results`, `evolutionary_generations`, `evolutionary_individuals`.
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
* **Parameter delta check (`2026-12-03`):** Inspecting `parameters_json` across all four `ablate_cold_*_s200` cells in `data/oasios.db` showed `0` parameter differences (`horizon_years=13`, `productivity_multiplier=4.63`) despite provenance narrowing (`4 -> 2 -> 1`).
* **Caveat:** Based on a 4-signal corpus on `Gemma3:4b`; ingesting broader multi-source signals and tuning evidence-weight sensitivity are required before drawing quantitative conclusions.

---

# 6. Known Limitations

* **Testing:** `701 passed, 1 skipped` full suite; dedicated `genetic` orchestration/CLI tests, `tools/cli_orchestrator.py` tests, and `EvolutionRepository` integration tests are pending.
* **Scenario & provenance:** `InformationExtractor` is not invoked by `ScenarioGenerator`; `ScenarioCorrector` uses inline prompts rather than `prompts/scenario_correction.txt` and lacks full scenario context on degenerate output; `model_version` is recorded as `latest`; validation/correction history lives in `final` `execution_metadata`.
* **Execution & hardware:** Failure after persisting a `parameter_set` leaves an orphaned parameter set without a `scenario`; reruns require manual `start_index`; `ExperimentManager.run_experiment` does not catch `KeyboardInterrupt` (handled in `ExecutionManager`); deterministic narrative replay requires `--cold` (`keep_alive=0`); CPU/RAM telemetry is unrecorded.
* **Connectors & analysis:** Live verification covers `arXiv` and `GitHubConnector` (Hugging Face and feeds remain offline/fixture-tested); `analysis/` and `interface/` are not yet implemented.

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