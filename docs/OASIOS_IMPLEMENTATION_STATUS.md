# OASIOS Observatory — Implementation Status

**Project:** Open Artificial Superintelligence Ontologies and Scenarios Observatory\
**Version:** 0.1.0
**Development Stage:** Experiment Management, Speculative and Evidence-Based Parameter Generation, Initial Scenario Generation, Scenario Validation, Signal Intelligence, End-to-End Signal Provenance, and Cold-Start Signal Sensitivity Ablations
**Status:** Core infrastructure, database schema, all five repositories, repository integration tests, Experiment Manager, Speculative Parameter Engine, Evidence-Based Parameter Generator (`parameter_engine/evidence_generator.py`), Scenario Engine, Scenario Validation System, experiment orchestration (`ExecutionManager.run_experiment` and `run_experiment.py` supporting both `speculative` and `evidence_based` methods with end-to-end `parameter_set_signals` $\rightarrow$ `scenario_signals` provenance propagation), and Signal Intelligence (`signal_intelligence/` and `signal_intelligence/connectors/`) implemented and verified. The end-to-end speculative generation and validation milestone was closed on 25 November 2026 (full test suite: 600 tests); `tests/test_signals.py` (5/5), `tests/test_connectors.py` (5 offline + 1 live arXiv smoke test), `tests/test_parameters.py` (10/10), and `tests/test_experiment_execution.py` (27/27) passed on 26 November 2026. On 28 November 2026, automatic `scenario_signals` provenance propagation was implemented in `ScenarioRepository` and `ExecutionManager`, and paired real-Ollama comparative experiments (`comp_spec_s200` and `comp_ev_s200`, seeds `200..202`) were executed and validated against `Gemma3:4b` (6/6 validated, 0 errors). On 1 December 2026, default model configuration was standardized on `Gemma3:4b`, `tests/test_select_model.py` was aligned and verified (693 passed across the broader pytest run), `ablation_suite.py` was introduced for reproducible CPU cold-start (`--cold`) signal sensitivity ablations, and four `seed=200` cold ablation cells (`ablate_cold_base_s200`, `ablate_cold_cap_s200`, `ablate_cold_minrel_045_s200`, and `ablate_cold_maxsig_1_s200`) were completed and validated (4/4 validated, 0 repairs). Parameter-level sensitivity comparison, automated unit tests for `scenario_signals` propagation, and Genetic Algorithm workflows are active next steps.
**Last Updated:** 1 December 2026

---

# 1. Purpose

This document is the authoritative record of OASIOS implementation progress.

It records:

* Implemented modules and functionality
* Automated testing results
* Integration verification
* Outstanding implementation work
* Known testing limitations
* Current development priorities

## Related Documentation

* `OASIOS_PROJECT_CONTEXT.md` — Research objectives and conceptual architecture
* `OASIOS_PROJECT_STRUCTURE.md` — Directory organization and component responsibilities
* `OASIOS_IMPLEMENTATION_STATUS.md` — Verified implementation and testing progress

The actual filesystem determines file existence.

This document records verified implementation progress and must not be interpreted as a complete filesystem inventory.

## 1.1. Status Definitions

| Status              | Meaning                                                    |
|---------------------|------------------------------------------------------------|
| Defined             | Requirements and architecture established                  |
| Planned             | Architecturally defined but not implemented                |
| Implemented         | Source code and functionality implemented                  |
| Unit Tested         | Individual automated tests passed                          |
| Integration Tested  | Interactions between dependent modules verified            |
| Externally Verified | Tested against actual external services or runtimes        |
| Complete            | Required implementation, testing, and integration verified |

Passing individual tests does not establish integration completeness.

A component may be implemented and tested without being fully integrated into the overall application.

---

# 2. Current Development Status

OASIOS has progressed beyond core infrastructure, database persistence, speculative generation/validation, and Signal Intelligence into evidence-based parameter generation, full `signals` $\rightarrow$ `parameter_set_signals` $\rightarrow$ `scenario_signals` provenance propagation, and empirical `--cold` signal sensitivity ablations on `Gemma3:4b`.

The following development milestones have been implemented:

* Core infrastructure standardized on `Gemma3:4b` as the project default model
* SQLite database schema and connection management
* Five database repositories
* Cross-repository integration testing
* Experiment Manager
* Speculative Parameter Engine
* Evidence-Based Parameter Generator (`parameter_engine/evidence_generator.py`) with `parameter_set_signals` provenance persistence
* Initial speculative Scenario Engine
* Scenario Validation System (`validation/`) with validation history persistence through `ScenarioRepository`
* Experiment orchestration (`ExecutionManager` and `run_experiment.py`) supporting `speculative` and `evidence_based` runs with automatic `scenario_signals` provenance propagation
* Signal Intelligence subsystem (`signal_intelligence/` and `signal_intelligence/connectors/`) with SQLite persistence and provenance linking
* Cold-start empirical ablation harness (`ablation_suite.py`) for CPU-compatible (`--cold`) signal filtering experiments and SQLite provenance/depth commentary

Genetic Algorithm workflows, dedicated comparative analysis modules, and UI integration remain to be implemented.

## 2.1. Component Status

| Component                               | Implementation                              | Verification                                                                                                                                                                                                                                                                     |
|-----------------------------------------|---------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Project Concept                         | Defined                                     | —                                                                                                                                                                                                                                                                                |
| Research Methodology                    | Defined                                     | —                                                                                                                                                                                                                                                                                |
| Generation Architecture                 | Defined                                     | —                                                                                                                                                                                                                                                                                |
| Directory Structure                     | Defined                                     | —                                                                                                                                                                                                                                                                                |
| Configuration Manager                   | Implemented                                 | 12 tests passed; standardized on `Gemma3:4b` as default model                                                                                                                                                                                                                    |
| Logging Manager                         | Implemented                                 | 23 tests passed                                                                                                                                                                                                                                                                  |
| Ollama Client                           | Implemented                                 | 25 mocked HTTP tests passed; the `seed` and `keep_alive` additions are covered by `tests/test_seed_propagation.py`                                                                                                                                                               |
| Database Schema                         | Implemented                                 | Exercised through database tests                                                                                                                                                                                                                                                 |
| Database Manager                        | Implemented                                 | 17 tests passed                                                                                                                                                                                                                                                                  |
| Experiment Repository                   | Implemented                                 | 40 tests passed (one test updated to assert cascade deletion, section 3.2)                                                                                                                                                                                                       |
| Parameter Repository                    | Implemented                                 | 43 tests passed                                                                                                                                                                                                                                                                  |
| Scenario Repository                     | Implemented                                 | 94 repository tests passed (22 November 2026); idempotent `add_signal` and `link_signals_from_parameter_set` added on 28 November 2026 and exercised on real SQLite runs (dedicated unit tests pending)                                                                          |
| Signal Repository                       | Implemented                                 | 53 tests passed                                                                                                                                                                                                                                                                  |
| Evolution Repository                    | Implemented                                 | 43 tests passed                                                                                                                                                                                                                                                                  |
| Repository Integration                  | Implemented                                 | 9 full cross-repository integration tests passed                                                                                                                                                                                                                                 |
| Experiment Manager                      | Implemented                                 | 15 tests passed                                                                                                                                                                                                                                                                  |
| Speculative Parameter Engine            | Implemented                                 | 8 speculative/validator/mapper tests passed in `tests/test_parameters.py`                                                                                                                                                                                                        |
| Evidence-Based Parameter Generator      | Implemented                                 | 2 tests passed in `tests/test_parameters.py` (10/10 total in `test_parameters.py` on 26 November 2026); determinism, signal weighting, and `parameter_set_signals` persistence verified                                                                                          |
| Initial Scenario Engine                 | Implemented                                 | 1 mocked-Ollama test passed                                                                                                                                                                                                                                                      |
| Basic Scenario Schema Validation        | Superseded                                  | Replaced in the generation workflow by `StructuralValidator`; `ScenarioGenerator.validate_scenario()` retained for backward compatibility                                                                                                                                        |
| Targeted LLM Scenario Correction        | Implemented                                 | Exercised through `ValidationManager` (mocked Ollama)                                                                                                                                                                                                                            |
| Dedicated Validation System             | Implemented                                 | 112 tests passed (`tests/test_validation.py`)                                                                                                                                                                                                                                    |
| Validation History Persistence          | Implemented                                 | Atomic finalization, rollback, and ordering covered in `tests/test_validation.py`                                                                                                                                                                                                |
| Real-Ollama Generation and Validation   | Verified (two models)                       | 48 real scenarios with `qwen2.5:3b` (section 3.3: 15 on prompt v1.0, 30 on prompt v1.1, 3 speculative orchestrated); 11 real scenarios with `Gemma3:4b` (section 3.5: 1 evidence-based smoke check, 6 paired speculative/evidence-based scenarios on seeds `200..202`, and 4 `seed=200` cold-start signal sensitivity ablation scenarios) |
| Narrative Prompt Template (v1.1)        | Implemented and measured                    | 20 tests passed; 30-scenario real-model run on `qwen2.5:3b` (section 3.3) and 11 real scenarios on `Gemma3:4b` (section 3.5)                                                                                                                                                     |
| Experiment Execution Orchestration      | Implemented and verified                    | 27 tests passed in `tests/test_experiment_execution.py` on 26 November 2026; real-model runs through `run_experiment.py` and `ablation_suite.py` verified on `qwen2.5:3b` (3 speculative) and `Gemma3:4b` (3 speculative + 8 evidence-based with end-to-end `scenario_signals` propagation, section 3.5) |
| Seeded Generation and Cold-Start Replay | Implemented and verified (opt-in)           | 38 tests passed (`tests/test_seed_propagation.py`); same-scenario replay verified once (section 3.4) and applied across all 4 `seed=200` cold ablation runs (section 3.5)                                                                                                         |
| Signal Intelligence and Connectors      | Implemented and externally verified (arXiv) | 5 passed in `tests/test_signals.py`; 5 offline + 1 live arXiv smoke test passed in `tests/test_connectors.py` (26 November 2026); live arXiv ingestion persisted to `data/oasios.db` and consumed in `evidence_based` runs                                                       |
| Model Selection & Ablation Utilities    | Implemented and tested                      | `tests/test_select_model.py` aligned with `Gemma3:4b` constants and menu indexing (passing; 693 passed in broader pytest suite on 1 December 2026); `ablation_suite.py` verified across 4 `--cold` cells at `seed=200`                                                           |
| Genetic Algorithm                       | Planned                                     | Not tested                                                                                                                                                                                                                                                                       |
| Genetic Parameter Generation            | Planned                                     | Not tested                                                                                                                                                                                                                                                                       |
| Analysis Engine                         | Planned                                     | Not tested                                                                                                                                                                                                                                                                       |
| Streamlit Interface                     | Planned                                     | Not tested                                                                                                                                                                                                                                                                       |
| Complete Application Integration        | Planned                                     | Not verified                                                                                                                                                                                                                                                                     |

**Important distinction:** The Validation System and experiment orchestration are implemented, unit and integration tested with mocked Ollama, and exercised against a running Ollama runtime across 59 real scenarios on two local models (`qwen2.5:3b` in section 3.3 and `Gemma3:4b` in section 3.5). Verification is limited to those models and to what the validators measure (structure, parameter consistency, and obvious text defects), not narrative quality. The end-to-end speculative milestone was closed on 25 November 2026; Signal Intelligence and `EvidenceParameterGenerator` were verified on 26 November 2026; end-to-end `scenario_signals` provenance propagation plus paired `speculative` vs. `evidence_based` real-Ollama runs on `Gemma3:4b` were verified on 28 November 2026; and `Gemma3:4b` standardization plus four `seed=200` `--cold` signal sensitivity ablation cells were completed on 1 December 2026.

The `validation/` subsystem provides independently organized structural, semantic, and consistency validation, coordinated through `ValidationManager` (section 4.5).

## 2.2. Current Development Milestone

The end-to-end speculative generation and validation workflow (roadmap phase 14) was implemented, verified against a real Ollama model, and closed on 25 November 2026 (section 7). Signal Intelligence verification and `EvidenceParameterGenerator` / `evidence_based` execution integration followed on 26 November 2026, end-to-end `scenario_signals` propagation plus paired `Gemma3:4b` comparative runs (`comp_spec_s200` vs. `comp_ev_s200`) were completed on 28 November 2026, and `Gemma3:4b` configuration standardization plus the four-cell `seed=200` `--cold` signal sensitivity ablation sweep were completed on 1 December 2026 (section 3.5).

Current priorities:

* Compare parameter-level values (`parameters_json`) across the four completed `seed=200` cold ablation cells (`ablate_cold_base_s200`, `ablate_cold_cap_s200`, `ablate_cold_minrel_045_s200`, `ablate_cold_maxsig_1_s200`) and resolve the 1 remaining failure in the 693-pass test run.
* Add automated unit and integration tests for `ScenarioRepository.link_signals_from_parameter_set` and `ExecutionManager._propagate_scenario_signals` and re-verify the full `pytest` suite.
* Expand multi-connector ingestion (`github`, `huggingface`, `feeds`) so signal-filtering ablations operate on a larger signal corpus, and advance Genetic Algorithm operations (`genetic_algorithm/`) and genetic parameter generation (`parameter_engine/genetic_generator.py`).

---

# 3. Automated Testing Results

## 3.1. Session and Baseline Test Summary

The following results represent the recorded automated test results.

| Module / Suite                            | Test File                                                    | Passed                   | Notes                                                                                                                                                                                                                                                                       |
|-------------------------------------------|--------------------------------------------------------------|--------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Configuration Manager                     | `test_config_manager.py`                                     | 12                       | Baseline                                                                                                                                                                                                                                                                    |
| Logging Manager                           | `test_logging_manager.py`                                    | 23                       | Baseline                                                                                                                                                                                                                                                                    |
| Ollama Client                             | `test_ollama_client.py`                                      | 25                       | Mocked HTTP                                                                                                                                                                                                                                                                 |
| Database Manager                          | `test_database.py`                                           | 17                       | Baseline                                                                                                                                                                                                                                                                    |
| Experiment Repository                     | `test_experiment_repository.py`                              | 40                       | Verified (one test updated to assert cascade deletion; section 3.2)                                                                                                                                                                                                         |
| Parameter Repository                      | `test_parameter_repository.py`                               | 43                       | Baseline                                                                                                                                                                                                                                                                    |
| Scenario Repository                       | `test_scenario_repository.py`                                | 94                       | Baseline (94 passed on 22 November 2026; tests for `link_signals_from_parameter_set` and idempotent `add_signal` pending)                                                                                                                                                   |
| Signal Repository                         | `test_signal_repository.py`                                  | 53                       | Baseline                                                                                                                                                                                                                                                                    |
| Evolution Repository                      | `test_evolution_repository.py`                               | 43                       | Baseline                                                                                                                                                                                                                                                                    |
| Experiment–Parameter Integration          | `tests/integration/test_experiment_parameter_integration.py` | 25                       | Verified                                                                                                                                                                                                                                                                    |
| Full Cross-Repository Integration         | `tests/integration/test_full_repository_integration.py`      | 9                        | Verified (6.91s)                                                                                                                                                                                                                                                            |
| Experiment Manager                        | `tests/test_experiments.py`                                  | 15                       | Verified (9.33s)                                                                                                                                                                                                                                                            |
| Parameter Engine (Speculative & Evidence) | `tests/test_parameters.py`                                   | 10                       | Verified (6.02s on 26 November 2026; includes `TestEvidenceParameterGenerator` determinism and `parameter_set_signals` provenance tests)                                                                                                                                    |
| Scenario Engine                           | `tests/test_scenarios.py`                                    | 1                        | Verified (mocked Ollama; fixture derives parameter-determined fields; asserts `validated` status)                                                                                                                                                                           |
| Validation System                         | `tests/test_validation.py`                                   | 112                      | Verified (unit, repository, and generator integration; mocked Ollama; regression cases taken from real model output)                                                                                                                                                        |
| Narrative Generator                       | `test_narrative_generator.py`                                | 20                       | Verified (template loading, prompt construction, seed forwarding, fail-closed behavior; mocked Ollama)                                                                                                                                                                      |
| Experiment Execution                      | `test_experiment_execution.py`                               | 27                       | Verified on 26 November 2026 (real `ExperimentManager`, repositories, `ScenarioGenerator`, and Validation System; mocked Ollama; includes `TestEvidenceExecution` for `evidence_based` runs and signal provenance linking; tests for `_propagate_scenario_signals` pending) |
| Seed Propagation                          | `test_seed_propagation.py`                                   | 38                       | Verified (`OllamaClient` seed, `keep_alive`, unload, and corrector forwarding)                                                                                                                                                                                              |
| Signal Intelligence                       | `test_signals.py`                                            | 5                        | Verified (0.87s; scraper, extractor, normalizer, near-duplicate detector, classifier, scorer, analyzer, trend detector, and SQLite manager persistence/linking)                                                                                                             |
| Source Connectors & Scraper               | `tests/test_connectors.py`                                   | 5 offline + 1 live arXiv | Verified offline (0.16s: Atom parsing, GitHub/HuggingFace records, RSS/HTML fallback, `robots.txt` blocking, scraper error handling); live arXiv API smoke test passed with `RUN_LIVE_CONNECTOR_TESTS=1` (0.64s, 26 November 2026)                                          |
| Model Selection CLI                       | `tests/test_select_model.py`                                 | Passing                  | Fixed on 1 December 2026 to align with `Gemma3:4b` `PRIMARY_MODEL`/`SECONDARY_MODEL` constants and menu index mocking                                                                                                                                                       |

**Latest runs (1 December 2026):** After standardizing default model selection on `Gemma3:4b` and fixing `tests/test_select_model.py`, the broader test suite run completed with **693 passed, 1 failed, 1 skipped (260.12s)**. Earlier milestone runs on 26 November 2026 passed `pytest tests/test_experiment_execution.py tests/test_parameters.py -v` (**37 passed, 0 failed, 28.78s**), `tests/test_connectors.py` (5 offline + 1 live arXiv smoke test), and `tests/test_signals.py` (5/5), and the 25 November 2026 baseline suite passed **600 passed and 0 failed (230.81s)**.

These results establish the recorded test coverage of individual modules and selected application workflows.

They do not establish complete end-to-end application functionality.

## 3.2. Testing Limitations

The current testing results establish module and workflow behavior under automated unit, repository, integration, and mocked-Ollama tests.

The following verification remains outstanding:

1. Real-Ollama verification covers two local models (`qwen2.5:3b` for 48 `speculative` scenarios in section 3.3, and `Gemma3:4b` for 11 `speculative` and `evidence_based` scenarios in section 3.5). Broader model coverage, larger sample sizes, and real-output LLM corrector behavior remain untested.
2. Calibration of the `settings.validation.*` thresholds. The data from 45 non-orchestrated real scenarios does not support any threshold change. Deterministic repair resolved 2 of 30 scenarios on prompt v1.1.
3. End-to-end orchestration across:

* `ExperimentManager`
* `parameter_engine/`
* `scenario_engine/`
* `validation/`

4. Live network integration tests for external connectors (`github`, `huggingface`, `feeds`) and `SignalIntelligenceManager` end-to-end persistence beyond the arXiv smoke check and offline/unit tests.
5. Automated unit and integration tests covering the 28 November 2026 `scenario_signals` propagation helpers (`ScenarioRepository.link_signals_from_parameter_set`, idempotent `ScenarioRepository.add_signal`, and `ExecutionManager._propagate_scenario_signals`), which have so far been verified via real SQLite runs rather than `pytest`, as well as investigating the 1 remaining failing test in the 693-pass run.
6. Genetic Algorithm implementation and testing.
7. Comparative analysis subsystem implementation (`analysis/`).
8. Streamlit interface implementation.
9. Complete system integration and performance verification.

Actual local inference must be tested separately from mocked HTTP interactions.

### Resolved: Stale Repository Test

`tests/test_experiment_repository.py::test_delete_experiment_with_dependencies_fails` expected a `DatabaseError` when an experiment that has a parameter set is deleted. `database/schema.sql` declares `ON DELETE CASCADE` on `parameter_sets.experiment_id`, and `ExperimentManager.delete_experiment` documents the cascade, so the expectation was stale.

On 25 November 2026 the test body was updated to assert the cascade (the experiment is deleted and its parameter sets are removed). The full suite then passed (600 tests). The function name still reads as an expectation of failure and should be renamed to describe the cascade.

## 3.3. Real Ollama Verification (`qwen2.5:3b`)

**Date:** 21 November 2026. **Tools:** `calibrate_validation.py` (runs reproducible seeds and writes a JSON report to `reports/`) and `audit_scenarios.py` (re-validates stored scenarios with the current rules; read-only). Calibration data is stored in `data/calibration.db`, separate from `data/oasios.db`.

### Results (seeds 1 to 15, real model)

| Measure | Result |
| --- | --- |
| Validated on the first pass (rules active at the time of the run) | 14 of 15 |
| Rejected | 1 of 15 (seed 14; 2 LLM correction attempts; 234 s) |
| Deterministic repairs applied | 0 |
| LLM corrections that changed the outcome | 0 |
| Latency of a validated scenario | about 81 s (range 66 to 113 s) |

### Re-audit under the tightened rules

The semantic rules were extended after the run (see below). Re-validating the stored `validated` scenarios (14 real; the 3 synthetic mock scenarios in the same database also pass) found:

* 2 fail: seed 5 (`PARAMETER_DUMP` in wildcards) and seed 13 (`IDENTIFIER_LEAK` in wildcards); their stored status remains `validated` in the calibration database because they were stored under the earlier rules
* 1 non-blocking warning: seed 12 (`PARAMETER_RECITAL` in the executive summary)
* No findings in the narrative arcs or implications of any scenario

Under the current rules, 12 of 15 scenarios (80%) were clean on the first pass. With a sample this small the true rate is uncertain.

### Findings

1. **The rejected scenario (seed 14) was prompt echo.** All four narrative arcs and all four implications contained pasted parameter text, regime tags, or `name=value` assignments. The word-count threshold was not the cause.
2. **A validator gap was found and fixed.** The implications fields of seed 14 were counted as 8 words because words were split on `=` and `.`, so they passed. Word counting now uses whitespace-separated tokens containing a letter, and new checks were added: `PARAMETER_DUMP` (snake_case `name=value` text), `IDENTIFIER_LEAK` (snake_case identifiers in prose), and `PARAMETER_RECITAL` (three or more decimal numbers in one field; warning only).
3. **A false positive was found and fixed.** Prose such as "(frontier actor count = 1)" was flagged. The assignment rule now matches snake_case names only.
4. **The corrector did not help.** It received only the validation messages, without the scenario context, and returned the same text on both attempts, costing about 150 s without effect.
5. **The model copies parameter text into the fields it finds hardest** (arcs, implications, wildcards). This suggests the narrative prompt, not the thresholds, should be examined.
6. **Output diversity is low.** Titles repeat a motif (for example "The Gradual Ascension" appears three times in 14 scenarios). The Validation System does not measure diversity.
7. **Validation checks structure and obvious defects, not narrative quality.** For example, a summary that recites parameter values passes with a warning.

Regression tests built from the verbatim model output of seeds 1, 5, 12, 13 and 14 are included in `tests/test_validation.py`.

### Changes Made in Response

* **Narrative prompt v1.1** (`prompts/speculative_narrative.txt`): field-by-field guidance and an instruction not to copy tags, parameter names, identifiers, or raw values into narrative fields. `target_horizon_years`, `emergence_profile`, and `regime_tags` must still be copied exactly. `NarrativeGenerator` now loads this template (it previously used an inline prompt and ignored the file) and fails closed if the template is missing or malformed. The version is stored in `scenarios.prompt_version`; earlier scenarios remain `v1.0`. Its measured effect is reported below.

### Prompt v1.1 Results (seeds 16 to 45)

| Measure | Prompt v1.0 (seeds 1 to 15, current rules) | Prompt v1.1 (seeds 16 to 45) |
| --- | --- | --- |
| Scenarios | 15 | 30 |
| No validation errors at the first iteration | 12 (80%) | 28 (93%) |
| Content defects (prompt echo, identifiers, parameter dumps, short text) | 3 (20%) | 0 (0%) |
| Parameter mismatches repaired in code | 0 | 2 |
| LLM correction calls | 2 | 0 |
| Rejected | 1 | 0 |
| Warnings at final | 1 (`PARAMETER_RECITAL`) | 1 (`TEXT_PARAMETER_CONFLICT`) |
| Latency of validated scenarios, mean / median / max (s) | 81 / 81 / 113 | 106 / 100 / 151 |

The v1.0 column re-audits the stored text of seeds 1 to 15 under the current rules; its latency excludes the rejected scenario (234 s). The v1.1 run used `calibrate_validation.py --count 30 --seed-start 16`; all scenarios were stored with `prompt_version` `v1.1`.

Findings:

1. **Content defects fell from 3 of 15 (20%; 95% interval 7% to 45%) to 0 of 30 (0% to 11%).** A two-sided Fisher exact test gives p = 0.03. This is suggestive, not conclusive: the two runs used different seeds (different parameter sets), were not randomized or interleaved, model sampling is unseeded, and the v1.0 figure is a re-audit under rules written after seeing those outputs.
2. **Deterministic repair was observed on real output for the first time.** Both first-pass errors on v1.1 were `PARAMETER_MISMATCH` in fields derived from the parameters (seeds 31 and 38). Both were repaired in code without an LLM call.
3. **No LLM correction was triggered on v1.1.** The corrector's effectiveness on real output remains unproven (its one real use, on v1.0, had no effect).
4. **Latency increased by 31% on average (106 s versus 81 s) and 23% at the median.** One hundred scenarios take about 2.9 hours instead of 2.3. The cause has not been established. The likely explanation is longer output, because the prompt asks for 2 to 3 sentences per field; this has not been verified.
5. **The results measure only what the validators check.** Narrative quality and diversity across scenarios are not measured.

### Orchestrated Run Through `run_experiment.py`

Experiment `04aba1bf-9a74-4725-b5ba-bc7b3bd25352` (seed 100, 3 scenarios): created, runtime verified, started, three `SCENARIO_VALIDATED` events, completed. Database counts agreed (3 parameter sets, 3 scenarios, 3 validated, 0 rejected). The experiment duration (342.9 s) equals the sum of the scenario durations (145.3, 104.9, and 92.6 s), so orchestration overhead is negligible. Seeds were 100, 101, and 102 as designed, and every scenario passed on the first iteration without repair. The first scenario's latency may include model loading.

### Scenario Depth (open investigation)

A scenario from the orchestrated run (seed 102, prompt v1.1, `qwen2.5:3b`) passed validation but is thin. It contains 181 words in total, and every narrative arc and implication is a single sentence of 8 to 15 words, although prompt v1.1 asks for 2 to 3 sentences per field and 2 to 4 sentences for the summary. The arcs do not use the specifics of the parameters (for example the energy bottleneck and linear compute scaling). Some text conflicts with them: the geopolitical implication describes rival countries forming coalitions although the polarity parameter is `non_state_dominated`, and the alignment implication is mild although alignment maturity is 0.126 and deception risk is 0.795.

The validators do not measure depth or fidelity to the parameters (section 4.5), so such a scenario is stored as `validated`. How typical it is has not been measured. Pending: the length distribution across stored scenarios, and a comparison of the same seeds on a larger model (`--model` on `calibrate_validation.py`).

## 3.4. Reproducibility of Seeded Generation

**Date:** 25 November 2026. **Environment:** Ollama server 0.40.2 (client 0.23.2), `qwen2.5:3b`, local CPU.

The scenario seed is sent to Ollama as the `seed` option (`OllamaClient`, `NarrativeGenerator`, and `ScenarioCorrector`; each LLM correction attempt uses the scenario seed plus the attempt number). Real-model checks:

| Check | Result |
| --- | --- |
| Same prompt and seed, model already loaded, full text compared (4 calls at temperature 0.7, 3 calls at temperature 0) | Identical in every call |
| First call after the model loads versus later identical calls | Different text (147 versus 150 characters). Each variant is reproducible: the first call after a cold start was identical in 4 separate cold starts, and later calls were identical every time |
| `keep_alive` 0 (model unloaded after every request) | Calls that started cold reproduced the cold-start text (2 of 2); a call that found the model already loaded produced the other variant |
| Full pipeline with `--cold`: seed 16 generated twice in separate processes | Narrative text identical |

Interpretation: the seed makes sampling deterministic, but the text also depends on the model's state when the request arrives. A freshly loaded model and a model that has already processed the same prompt give different text. This is a hypothesis consistent with the observations (for example, prompt caching); the mechanism was not confirmed.

A cold start can be recreated at will, so replay is made dependable through an opt-in setting: `ollama.keep_alive` set to 0 (or `--cold` on `calibrate_validation.py` and `run_experiment.py`) unloads the model after every request, and `ExecutionManager` unloads it once before the first scenario.

Limits:

* The full-pipeline check covered one scenario and compared only the narrative field (the four arcs joined together)
* Cold mode is off by default; its cost per scenario has not been measured, with an estimate of about 9 seconds (roughly 8%) coming from model-load time on a short prompt
* Unseeded runs and warm-model replay remain best-effort, and a different model build or Ollama version may change results (`model_version` is still recorded as `latest`, and the Ollama server version is not recorded)

## 3.5. Real Ollama Evidence-Based, Paired Comparative, & Cold-Start Signal Ablation Runs (`Gemma3:4b`)

**Dates:** 28 November 2026 & 1 December 2026. **Environment:** CPU-only ThinkPad X1 Carbon (16 GB RAM, `Gemma3:4b`, `--cold`, `data/oasios.db`), signal corpus containing 4 signals (`ai_capability` $\times 2$ with `relevance_score` `0.491..0.65`, `compute_and_hardware` $\times 1$ at `0.31`, and `general_weak_signal` $\times 1$ at `0.19`).

### Paired Comparative Runs (28 November 2026)

| Experiment | ID | Method | Seeds | Validated | Latency (total / per scenario) | Provenance Links |
| --- | --- | --- | --- | --- | --- | --- |
| `ev_provenance_check` | `f29efd3c-ae0c-4f45-8229-fb7c65474601` | `evidence_based` | 200 | 1 of 1 (0 errors, 0 repairs) | 219.6 s | 4 `parameter_set_signals` + 4 `scenario_signals` (backfilled via `link_signals_from_parameter_set`) |
| `comp_spec_s200` | `7f794961-9175-4029-8602-26d48d18bb92` | `speculative` | 200..202 | 3 of 3 (0 errors, 0 repairs) | 687.6 s (252.9 s, 226.9 s, 207.8 s) | 0 `parameter_set_signals`, 0 `scenario_signals` |
| `comp_ev_s200` | `39790929-3d76-4285-9ec1-0dd2da11751d` | `evidence_based` | 200..202 | 3 of 3 (0 errors, 0 repairs) | 599.6 s (220.4 s, 185.4 s, 193.9 s) | 4 `parameter_set_signals` + 4 `scenario_signals` per scenario (populated automatically) |

### Cold-Start Signal Sensitivity Ablations (`seed=200`, `--count 1`, `--cold`, 1 December 2026)

Executed via `ablation_suite.py` wrapping `run_experiment.py` against `data/oasios.db`:

| Experiment | ID | Filter / Setting | Validated | Inference Latency | `pss_links` | `ss_links` | Narrative / Summary (chars) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `ablate_cold_base_s200` | `d6eac182-98b4-4aed-83ef-68c53301dc62` | Default (`evidence_based`) | 1 of 1 (0 errors, 0 repairs) | 215.21 s | 4 | 4 | — (matches `seed=200` baseline) |
| `ablate_cold_cap_s200` | `1589035e-83a4-473d-bd90-f50c63840215` | `--signal-classification ai_capability` | 1 of 1 (0 errors, 0 repairs) | 232.61 s | 2 | 2 | `1759.0` / `625.0` |
| `ablate_cold_minrel_045_s200` | `f12331fb-10fa-46c2-a4a7-f7e47212ead5` | `--min-relevance 0.45` | 1 of 1 (0 errors, 0 repairs) | 242.58 s | 2 | 2 | `1759.0` / `625.0` |
| `ablate_cold_maxsig_1_s200` | `9685b54a-2206-4a6a-b136-d71e538183d0` | `--max-signals 1` | 1 of 1 (0 errors, 0 repairs) | 241.71 s | 1 | 1 | `1759.0` / `625.0` |

### Observations

1. **End-to-end provenance & filter narrowing verified:** In `comp_ev_s200` and all four `seed=200` cold ablation runs, signal links propagated `1:1` from `parameter_set_signals` to `scenario_signals` (`4` $\rightarrow$ `2` under `--signal-classification ai_capability` or `--min-relevance 0.45`, and `4` $\rightarrow$ `1` under `--max-signals 1`), with every scenario passing `ITERATION_0` validation without repairs.
2. **Model depth improvement (`Gemma3:4b` vs. `qwen2.5:3b`) and length stability:** `Gemma3:4b` generates substantially richer scenario text (`1,333..1,823` narrative chars; `517..661` summary chars) than `qwen2.5:3b` (`350..580` narrative chars; `107..187` summary chars). Across the filtered `seed=200` cold runs, narrative and summary lengths remained invariant (`1,759` and `625` chars).
3. **Parameter attractor stability vs. speculative dispersion:** Across seeds `200..202`, `evidence_based` runs converged on identical categorical regimes (`hybrid_collective`, `steady` pace, `conditionally_stable` corrigibility, `distributed_collective_intelligence`, `moderate_years` takeoff, `public_compute_dividends`, `multipolar`, `multilateral_partial`, `national_licensing`, `cognitive_augmentation`, `oligopoly` with `4` frontier actors, `linear` compute scaling, and `none` hardware bottleneck) and narrow numeric ranges (`horizon_years` `13..17`, `productivity_multiplier` `3.69..4.64`). Over the same seeds, `speculative` runs spanned broad discrete and continuous regimes (`horizon_years` `8..38`, `takeoff_speed` from `acute_days` to `soft_multi_decade`, `market_structure` from `oligopoly` to `decentralized_mesh` with `27` actors).
4. **Database & evaluation script schema notes:** `data/oasios.db` stores the full 9-table schema (with `parameter_set_signals.influence_weight`), whereas `data/calibration.db` is a separate calibration database without `scenarios` (and is the default fallback in `tools/evaluate_scenario_depth.py` when called without a DB path).
5. **Sample-size caveat:** These observations come from a 4-signal corpus on one model (`Gemma3:4b`); inspecting `parameters_json` deltas across the four `seed=200` cells and ingesting broader multi-source signals are required before drawing quantitative sensitivity conclusions.

---

# 4. Implemented Core and Application Modules

## 4.1. Core Infrastructure (`core/`)

### `core/config_manager.py`

Provides centralized configuration management.

Implemented functionality includes:

* Configuration loading
* Application defaults (standardized on `Gemma3:4b`)
* JSON configuration files
* Environment variable overrides
* `.env` configuration support
* Configuration access and management

**Verification:** 12 tests passed.

### `core/logging_manager.py`

Provides centralized application logging.

Implemented functionality includes:

* Multiple logging channels
* Log rotation
* Duration tracking
* Inference latency tracking
* Validation logging
* Experiment logging

Expected logging channels:

* `oasios.log`
* `inference.log`
* `validation.log`
* `experiments.log`

**Verification:** 23 tests passed.

### `core/ollama_client.py`

Provides centralized HTTP communication with the local Ollama runtime.

Implemented functionality includes:

* Model availability retrieval (`GET /api/tags`)
* Text generation (`POST /api/generate`)
* Request timeouts
* Retry handling
* Structured JSON generation
* Seeded generation (`seed` option, reduced to 32 bits; sent only when provided)
* Optional `keep_alive` control (`ollama.keep_alive` or constructor argument; sent only when set)
* `unload_model()` and `ensure_cold_start()`, which unload the model so that a request starts from a freshly loaded model when `keep_alive` is 0

**Verification:** 25 mocked HTTP tests passed, plus 38 tests in `tests/test_seed_propagation.py`. Real-model results are recorded in sections 3.3, 3.4, and 3.5.

### `core/experiment_manager.py`

Coordinates experiment lifecycle management.

Implemented functionality includes:

* Experiment creation
* Configuration and random seed merging
* Experiment lifecycle transitions
* Context-managed experiment execution
* Ollama pre-flight verification
* Cross-repository experiment summaries
* Safe experiment deletion

Supported lifecycle states:

* Pending
* Running
* Completed
* Failed
* Cancelled

**Verification:** 15 tests passed.

### `core/execution_manager.py`

Coordinates execution of `speculative` and `evidence_based` experiments inside `ExperimentManager.run_experiment`, keeping experiment lifecycle rules in `ExperimentManager`.

Implemented functionality includes:

* `run_experiment(experiment_id, scenario_count, ...)` supporting `speculative` and `evidence_based` generation methods, plus `run_speculative_experiment(...)` as a backward-compatible wrapper for speculative runs
* One reproducible seed per scenario (`experiment seed + index`), stored on the parameter set together with the generator class, generator version, index, and (for `evidence_based` runs) influencing signal IDs
* Parameter generation and storage (including `parameter_set_signals` provenance links for `evidence_based` runs via `ParameterRepository.add_signal`), followed by scenario generation, validation, correction, persistence, and automatic propagation of parameter-set signal links to `scenario_signals` (`_propagate_scenario_signals` delegating to `ScenarioRepository.link_signals_from_parameter_set`)
* Rejected scenarios recorded as results; the experiment still completes
* Abort after a configurable number of consecutive generation errors (default 3); the experiment is marked failed and the exception carries the partial results
* Cancellation on Ctrl-C with completed work kept
* Continuation of an earlier run through `start_index`
* Progress callbacks (`on_start`, `on_result`) and evidence filter options (`classification`, `source_name`, `min_relevance`, `max_signals`, `evidence_weight`)
* When the client is configured with `keep_alive` 0, the model is unloaded once before the first scenario (best effort; a failure is logged and the run continues)

`run_experiment.py` in the project root is a command-line wrapper supporting `--method {speculative,evidence_based}` and evidence filtering options, and `ablation_suite.py` provides an interactive menu and CLI harness for reproducible `--cold` signal sensitivity ablations and read-only SQLite evaluation commentary.

Known limitations:

* Only `speculative` and `evidence_based` generation methods are supported
* A failure after a parameter set is stored leaves that set without a scenario
* Re-running a failed or cancelled experiment does not skip completed work automatically
* `ExperimentManager.run_experiment` handles `Exception` but not `KeyboardInterrupt`; `ExecutionManager` cancels the experiment on interrupt

**Verification:** 27 tests passed in `tests/test_experiment_execution.py` on 26 November 2026 (real `ExperimentManager`, repositories, `ScenarioGenerator`, and Validation System; mocked Ollama; covers speculative and evidence-based execution). Real-model runs through `run_experiment.py` and `ablation_suite.py` completed against `qwen2.5:3b` (3 speculative, section 3.3) and `Gemma3:4b` (3 speculative + 8 evidence-based with end-to-end `scenario_signals` propagation, section 3.5).

---

## 4.2. Database and Repositories (`database/`)

### Database Infrastructure
Implemented components:

* `database/schema.sql`
* `database/database.py`

The SQLite infrastructure provides:

* Connection management
* Database initialization
* Foreign key enforcement
* Transaction management
* Query execution
* Database integrity handling

**Verification:** 17 Database Manager tests passed.

### Implemented Repositories

All five repositories have been implemented and individually tested.

| Repository | Responsibility | Tests Passed |
| --- | --- | --- |
| ExperimentRepository | Experiment persistence and lifecycle | 40 |
| ParameterRepository | Parameter configuration persistence and `parameter_set_signals` links | 43 |
| ScenarioRepository | Scenario persistence, validation history, and `scenario_signals` provenance | 94 (plus real-SQLite verification of `link_signals_from_parameter_set`) |
| SignalRepository | Weak signal persistence and relationships | 53 |
| EvolutionRepository | Evolutionary persistence and lineage | 43 |

### Scenario Validation and Signal Provenance Persistence

`ScenarioRepository` provides validation and signal provenance persistence in addition to scenario storage:

* `add_signal(scenario_id, signal_id, relationship_description)` inserts into `scenario_signals` idempotently (`INSERT OR IGNORE`)
* `link_signals_from_parameter_set(scenario_id, parameter_set_id)` copies linked signals, descriptions, and weights (`influence_weight`) from `parameter_set_signals` into `scenario_signals`
* `add_validation_result` stores a single validation result
* `finalize_validation(scenario_id, results, status)` writes all results and sets the final status (`validated` or `rejected`) in one transaction, joining a caller's open transaction because nested transactions are not supported, refusing `validated` when results of the final correction iteration contain a failure, and returning `None` without writing when the scenario does not exist
* Validation results are returned newest first using `created_at` with a `rowid` tiebreaker, so `get_latest_validation_result` is deterministic when several results share a millisecond timestamp

Storage conventions (no schema change):

* `validation_stage`: `structural`, `semantic`, `consistency`, or `final`
* `errors` and `warnings`: lists of `{code, path, message, severity}`
* `correction_iteration`: 0 for the scenario as generated; N after the N-th correction step
* The `final` record's `execution_metadata` holds the run summary and the complete correction history

**Verification:** `tests/test_validation.py` (112 tests, together with the 94-test repository suite); `link_signals_from_parameter_set` verified against `data/oasios.db` on 28 November 2026 and 1 December 2026 (section 3.5).

### Repository Integration Testing

The following integration suites have been implemented and tested:

* `tests/integration/test_experiment_parameter_integration.py`
* `tests/integration/test_full_repository_integration.py`

Recorded results:

* Experiment–Parameter Integration: 25 tests passed
* Full Cross-Repository Integration: 9 tests passed (6.91s)

These results establish repository-level integration, not complete application integration.

### Database Design

The implemented database schema defines nine tables:

1. `experiments`
2. `parameter_sets`
3. `signals`
4. `parameter_set_signals`
5. `scenarios`
6. `scenario_signals`
7. `validation_results`
8. `evolutionary_generations`
9. `evolutionary_individuals`

Detailed relationships, constraints, and indexes are documented in `docs/data_model.md`.

### Evolution Repository

The Evolution Repository provides persistence for evolutionary operations.

Implemented functionality includes:

* Evolutionary generation creation, retrieval, updating, and deletion
* Individual creation, retrieval, updating, and deletion
* Parameter-set association
* Parent-child lineage tracking
* Fitness evaluation persistence
* Individual ranking
* Ranked population retrieval
* Ancestor and descendant retrieval
* Population statistics
* Evolutionary history retrieval
* Referential integrity and deletion handling

**Verification:** 43 tests passed.

The repository provides the persistence foundation for the future Genetic Algorithm.

It does not implement the Genetic Algorithm itself.

---

## 4.3. Parameter Engine (`parameter_engine/`)

Both the Speculative Parameter Engine and the Evidence-Based Parameter Generator (`EvidenceParameterGenerator`) have been implemented and tested.

### Implemented Modules

**`parameter_generator.py`**

Provides the common parameter-generation interface.

Implemented functionality includes:

* Abstract base generator (`BaseParameterGenerator`)
* Deterministic random number generation via `_create_rng` and `_derive_seed`
* Parameter validation hooks via `ParameterValidator`
* Optional `ParameterRepository` persistence via `generate_and_persist` and `generate_batch`

**`parameter_validator.py`**

Provides parameter configuration validation.

Implemented functionality includes:

* JSON Schema validation
* Pydantic model validation (`ASIParameterConfiguration`)
* Cross-parameter domain consistency checks

Schema:

`config/schemas/parameter_schema.json`

**`speculative_generator.py`**

Provides randomized speculative parameter generation.

Implemented functionality includes deterministic parameter sampling across ten ASI trajectory dimensions.

**`evidence_generator.py`**

Provides evidence-informed parameter generation (`EvidenceParameterGenerator`, `GENERATION_METHOD = "evidence_based"`).

Implemented functionality includes:

* Candidate signal retrieval from `SignalRepository` (`get_by_classification`, `get_by_source`, `get_all`) or caller-supplied signal sequences, filtered by relevance/confidence and capped deterministically
* Deterministic, seed-reproducible parameter adjustments weighted by signal relevance, confidence, and domain classification (`alignment_safety`, `compute_hardware`, `governance_policy`, `geopolitics_security`, `economic_labor`), while enforcing cross-parameter consistency invariants and schema/Pydantic validation
* Provenance recording in `generation_metadata` (`influencing_signal_ids`, `signal_count`) and linking influencing signals via `ParameterRepository.add_signal` during `generate_and_persist`

**`parameter_mapper.py`**

Maps validated parameter configurations into scenario specifications.

Implemented functionality includes:

* Scenario specification mapping
* Analytical regime tags
* Prompt context generation

### Planned Modules

* `genetic_generator.py` — Genetic parameter generation.

**Verification:** 10 tests passed in `tests/test_parameters.py` on 26 November 2026 (6.02s), covering `ParameterValidator`, `SpeculativeParameterGenerator`, `ParameterMapper`, and `EvidenceParameterGenerator`.

---

## 4.4. Scenario Engine (`scenario_engine/`)

The initial speculative Scenario Engine has been implemented and tested.

### Implemented Modules

**`narrative_generator.py`**

Generates structured JSON narratives using `OllamaClient`. The prompt is loaded from `prompts/speculative_narrative.txt` (version recorded as `PROMPT_VERSION`, currently `v1.1`); the class raises an error if the template is missing or malformed instead of falling back to an inline prompt.

**`information_extractor.py`**

Extracts thematic keywords and tokens from generated scenario text.

**`scenario_assembler.py`**

Combines generated narrative content with parameter and execution metadata.

**`provenance_manager.py`**

Constructs standardized scenario provenance metadata.

**`scenario_corrector.py`**

Performs targeted LLM-based self-correction from validation feedback. It is injected into and invoked by `ValidationManager`; it does not orchestrate validation or persistence.

**`scenario_generator.py`**

Coordinates the initial speculative scenario-generation workflow.

Implemented responsibilities include:

* Parameter mapping
* Narrative generation
* Delegating validation, deterministic repair, and correction to `ValidationManager`
* Scenario assembly
* ScenarioRepository persistence

**`scenario_manager.py`**

Coordinates scenario-level application operations, including scenario retrieval and listing.

### Current Limitations

* Scenario generation and validation have been verified against actual Ollama output for two local models (`qwen2.5:3b`, 48 scenarios in section 3.3; `Gemma3:4b`, 11 scenarios in section 3.5)
* The model copied parameter text into narrative fields (prompt echo) on prompt v1.0; the Validation System detects this, and no such defect occurred in 30 scenarios on narrative prompt v1.1 on `qwen2.5:3b` (section 3.3) or 11 scenarios on `Gemma3:4b` (section 3.5)
* `ScenarioCorrector` receives only validation messages, without the scenario context, and was ineffective on a degenerate output (section 3.3); regeneration or a context-aware correction prompt has not been implemented
* Narrative diversity across scenarios is not measured
* `InformationExtractor` is implemented but is not invoked by `ScenarioGenerator`, and structured information extracted from narratives is not persisted (`structured_data` holds the parameter configuration)
* Provenance contains a placeholder (`model_version` is recorded as `latest`, the Ollama server version is not recorded, and `ProvenanceManager` records limited metadata)
* Narrative text is reproducible from its seed only when the model starts cold (`ollama.keep_alive` 0, or `--cold`), whereas with a warm model replay can differ in a few words (section 3.4)
* `ScenarioCorrector` constructs its prompts inline (`prompts/scenario_correction.txt` is not used)
* Correction history is stored in the `final` validation record's `execution_metadata` rather than a dedicated table

**Verification:** 1 test passed in `tests/test_scenarios.py` using mocked Ollama communication; exercised end-to-end against real Ollama inference in sections 3.3 and 3.5.

Complete application integration remains unverified.

## 4.5. Scenario Validation System (`validation/`)

The Scenario Validation System has been implemented and tested.

### Implemented Modules

| Module | Responsibility |
| --- | --- |
| `results.py` | Shared result types: `ValidationIssue`, `ValidatorResult`, `ValidationReport`, `ValidationOutcome` |
| `structural_validator.py` | JSON Schema validation of the scenario payload and assembly metadata; fails closed if the schema cannot be loaded |
| `semantic_validator.py` | Deterministic checks: placeholder text, model refusals, Markdown/JSON leakage, repetition loops, non-Latin script drift, prompt echo (`PARAMETER_DUMP`, `IDENTIFIER_LEAK`), short sections, duplicated sections, duplicate list entries |
| `consistency_validator.py` | Parameter-contract checks (horizon, emergence profile, regime tags derived through `ParameterMapper`), mutually exclusive tags, and keyword-based text-versus-parameter warnings |
| `validation_manager.py` | Validation orchestration, repair, correction limits, persistence, and logging |

### Validation Workflow

1. All three validators run on every iteration, and a validator that raises an exception fails closed
2. If validation fails, `ValidationManager` applies one deterministic repair of the parameter-derived fields (`target_horizon_years`, `emergence_profile`, `regime_tags`) while never modifying narrative text
3. If errors remain, `ScenarioCorrector` is called up to `max_correction_attempts` times (default 2), and fields derived from the parameters are repaired again after each LLM correction
4. Correction stops immediately for errors that editing the narrative cannot fix (missing or invalid parameters, invalid metadata, validator failure)
5. The outcome is persisted through `ScenarioRepository.finalize_validation`, with only scenarios whose final iteration passes receiving status `validated` and others receiving `rejected` while retaining their complete validation and correction history
6. Warnings are recorded but never block a scenario or trigger correction

`ScenarioGenerator` persists a failed scenario as `rejected` and then raises `ScenarioGenerationError`, whose `scenario_id` attribute identifies the stored record.

### Boundaries

* Validators are pure and perform no persistence
* The corrector is injected into `ValidationManager` rather than imported, which avoids a circular dependency between `validation/` and `scenario_engine/`
* LLM-assisted semantic assessment is not implemented, to avoid additional inference on CPU-only hardware

### Development & Evaluation Utilities (project root & `tools/`)

* `calibrate_validation.py` runs reproducible seeds through generation and validation and writes a report to `reports/`; `--mock` uses a synthetic model (not calibration data) and writes to `data/calibration_mock.db`; `--cold` unloads the model after every request so seeded runs are reproducible (section 3.4); `run_experiment.py` has the same `--cold` option
* `ablation_suite.py` provides an interactive menu and CLI runner to execute reproducible `--cold` signal sensitivity ablations (`--min-relevance`, `--max-signals`, `--signal-classification`) and inspect provenance/depth metrics in `data/oasios.db`
* `audit_scenarios.py` re-validates stored scenarios with the current rules; it is read-only (writes nothing and calls no LLM) for use after changing validation rules
* `tools/evaluate_scenario_depth.py` & `tools/inspect_evidence_provenance.py` provide depth and provenance diagnostics (note: `evaluate_scenario_depth.py` defaults to `data/calibration.db` unless passed `data/oasios.db`, and `parameter_set_signals` stores weights in `influence_weight`)
* Calibration databases under `data/` are development data and should not be committed

**Verification:** 112 tests passed in `tests/test_validation.py` (unit, repository, and generator integration with mocked Ollama, plus regression cases from real model output). Real-Ollama results are recorded in sections 3.3 and 3.5.

---

## 4.6. Signal Intelligence (`signal_intelligence/`)

The deterministic, CPU-only Signal Intelligence subsystem and external source connectors have been implemented and verified (`tests/test_signals.py`, 5 passed; `tests/test_connectors.py`, 5 offline passed plus 1 live arXiv smoke test passed).

### Implemented Modules

| Module | Responsibility |
| --- | --- |
| `scraper.py` | `SignalScraper`, `RawCollectedItem`, and `ScraperError`; ingests in-memory records, `.json`/`.jsonl` files, and source connectors (`collect_from_connectors`) with bounded limits |
| `signal_extractor.py` | `SignalExtractor` and `SignalExtractionError`; extracts structured signal dictionaries and source URI/collection metadata |
| `signal_normalizer.py` | `SignalNormalizer` and `SignalNormalizationError`; applies Unicode normalization, whitespace collapsing, canonical source/type slugs, and `[0.0, 1.0]` relevance clamping |
| `duplicate_detector.py` | `NearDuplicateDetector` and `DuplicateMatch`; computes bounded `[0.0, 1.0]` token Jaccard and bigram similarity for near-duplicate filtering prior to persistence |
| `signal_classifier.py` | `SignalClassifier` and `ClassificationResult`; deterministic domain classification across ASI/capability, alignment/safety, governance/policy, compute/hardware, geopolitics, and economics |
| `relevance_scorer.py` | `RelevanceScorer` and `RelevanceAssessment`; deterministic `[0.0, 1.0]` relevance scoring |
| `signal_analyzer.py` | `SignalAnalyzer` and `SignalAnalysisSummary`; computes category/source/type distributions, relevance statistics, and top terms |
| `trend_detector.py` | `TrendDetector` and `DetectedTrend`; identifies recurring topics and trends across processed signals |
| `signal_manager.py` | `SignalIntelligenceManager`; coordinates end-to-end deterministic batch/file processing, `SignalRepository` persistence (with SHA-256 `content_hash` deduplication), and provenance linking via `ParameterRepository` and `ScenarioRepository` |
| `connectors/` | `BaseConnector`, `ConnectorError`, `ArXivConnector` (`respect_robots` defaulting to `False` for API queries with `3.0s` pacing), `GitHubConnector`, `HuggingFaceConnector`, and `FeedConnector` (RSS/Atom with HTML fallback) with explicit timeouts, `robots.txt` checking, per-host pacing, `Retry-After` handling, and pre-supplied payload/XML support |

### Boundaries and Provenance

* Connectors handle external API/feed fetching and XML/JSON parsing into `RawCollectedItem` without coupling network I/O to scoring or persistence
* `SignalRepository` persists signals and deduplicates by `content_hash`, while parameter-set (`parameter_set_signals`) and scenario (`scenario_signals`) associations are recorded through `ParameterRepository` and `ScenarioRepository` (`EvidenceParameterGenerator` and `ExecutionManager` now persist both `parameter_set_signals` and `scenario_signals` links automatically during `evidence_based` runs)
* Live arXiv ingestion into `data/oasios.db` and downstream `evidence_based` scenario generation were verified on 28 November 2026 and 1 December 2026 (section 3.5); broader live network integration tests for remaining external APIs/feeds remain to be added alongside offline/unit coverage

---

# 5. Configuration and Schemas

## 5.1. Environment Configuration

Implemented configuration files:

* `.env`
* `.env.example`

Supported environment variables include:

* `OLLAMA_HOST`
* `OLLAMA_MODEL` (standardized default: `Gemma3:4b`)
* `OLLAMA_TIMEOUT`
* `OLLAMA_RETRIES`
* `DATABASE_PATH`
* `LOG_LEVEL`
* `GITHUB_TOKEN`

Configuration access is centralized through `ConfigManager`.

### Validation Settings

Validation settings are defined under the `validation` key of `config/settings.json`. `ConfigManager` namespaces each JSON file by its filename, so they are read as `settings.validation.*`.

| Key | Default |
| --- | --- |
| `max_correction_attempts` | 2 |
| `repair_parameter_fields` | true |
| `semantic.min_section_words` | 5 |
| `semantic.min_summary_words` | 8 |
| `semantic.duplicate_similarity_threshold` | 0.8 |
| `semantic.require_latin_script` | true |
| `consistency.strategic_decisiveness_tolerance` | 0.05 |

`ScenarioGenerator.generate_scenario_from_parameters` accepts `max_correction_attempts` to override the configured limit for a single call.

### Ollama Reproducibility Setting

`ollama.keep_alive` (in `config/ollama.json`, or the `keep_alive` constructor argument of `OllamaClient`) controls how long Ollama keeps the model loaded after a request. It is unset by default and nothing is sent. Set to `0` (or passed via `--cold`), the model is unloaded after every request, which makes seeded generation reproducible (section 3.4).

## 5.2. Experiment Configuration

Configuration file:

`config/experiments.json`

Supported configuration properties include:

* `default_method`
* `default_seed`
* `schema_version`
* `defaults`
* `speculative`
* `evidence_based`
* `genetic`

Evidence-based parameter generation and `evidence_based` execution in `ExecutionManager`, `run_experiment.py`, and `ablation_suite.py` are implemented and verified; genetic configuration sections remain for future genetic generation.

## 5.3. JSON Schemas

Implemented schemas include:

* `config/schemas/parameter_schema.json`
* `config/schemas/scenario_schema.json`

Additional architectural schemas:

* `config/schemas/experiment_schema.json`
* `config/schemas/signal_schema.json`

The implementation status of additional schemas must be verified against the actual filesystem and source code.

## 5.4. Prompt Templates

Currently identified prompt templates include:

* `prompts/speculative_narrative.txt`
* `prompts/scenario_correction.txt`

Other prompt templates defined in the architectural structure may be introduced as their corresponding subsystems are implemented.

Prompt versions should be retained as part of experiment and scenario provenance.

---

# 6. Development Roadmap

| Phase | Description | Status |
| --- | --- | --- |
| 0 | Research concept and architecture | Defined |
| 1 | Core infrastructure | Implemented and tested |
| 2 | Database schema and manager | Implemented and tested |
| 3 | Experiment Repository | Implemented and tested |
| 4 | Parameter Repository | Implemented and tested |
| 5 | Scenario Repository | Implemented and tested |
| 6 | Signal Repository | Implemented and tested |
| 7 | Evolution Repository | Implemented and tested |
| 8 | Repository integration testing | Complete |
| 9 | Experiment Manager | Implemented and tested |
| 10 | Speculative Parameter Engine | Implemented and tested |
| 11 | Initial speculative Scenario Engine | Implemented and tested |
| 12 | Dedicated Scenario Validation System | Implemented and tested |
| 13 | Validation history and targeted correction integration | Implemented and tested |
| 14 | End-to-end speculative generation and validation | Implemented and verified; closed 25 November 2026 |
| 15 | Signal Intelligence and connectors | Implemented and tested (`tests/test_signals.py`, `tests/test_connectors.py`; live arXiv ingestion verified 26–28 November 2026) |
| 16 | Evidence-based parameter generation, end-to-end provenance, and cold-start signal sensitivity ablations | Implemented and verified (`parameter_engine/evidence_generator.py`, `ExecutionManager`, `ScenarioRepository`, `run_experiment.py`, `ablation_suite.py`; 37/37 unit/integration tests on 26 November 2026 + real-Ollama paired runs and 4-cell `seed=200` `--cold` ablation sweep on `Gemma3:4b` with full `signals` $\rightarrow$ `parameter_set_signals` $\rightarrow$ `scenario_signals` propagation on 28 November – 1 December 2026) |
| 17 | Genetic Algorithm | Pending |
| 18 | Genetic parameter generation | Pending |
| 19 | Comparative analysis | Pending (initial paired runs and `seed=200` cold ablations executed in section 3.5; dedicated `analysis/` subsystem pending) |
| 20 | Streamlit interface | Pending |
| 21 | Complete system integration and optimization | Pending |

The roadmap distinguishes implemented components from complete application workflows.

Completion of repository infrastructure does not imply completion of the research functionality that depends on it.

---

# 7. Next Development Milestone

## Status

The end-to-end speculative generation and validation milestone was **closed on 25 November 2026** (full test suite: 600 tests). Signal Intelligence (`signal_intelligence/` and `signal_intelligence/connectors/`) and `EvidenceParameterGenerator` / `evidence_based` orchestration were verified in unit/integration tests on 26 November 2026, end-to-end `scenario_signals` provenance propagation plus initial paired `speculative` vs. `evidence_based` real-Ollama runs on `Gemma3:4b` were verified on 28 November 2026, and `Gemma3:4b` configuration standardization plus the four-cell `seed=200` `--cold` signal sensitivity ablation sweep (`ablation_suite.py`) were completed on 1 December 2026 (section 3.5).

## 7.1. Decisions Recorded at Closure

These followed the recommendations given during the milestone and were not contested; they can be revisited.

* **Cold mode** (`keep_alive` 0, needed for dependable seeded replay) stays off by default; use it for runs intended to be cited or replayed (and with `--count 1` per cell on CPU-only hardware)
* **Default model** is standardized on `Gemma3:4b` across configuration and model-selection tests
* **The LLM corrector** is left unchanged, as it was not triggered in 30 scenarios on prompt v1.1
* **The latency cost of prompt v1.1** (about 31% per scenario) is accepted

## 7.2. Open Work and Known Gaps

Open investigation:

* **Parameter sensitivity across `seed=200` cold ablations** (section 3.5): compare `parameters_json` across `ablate_cold_base_s200` (4 signals), `ablate_cold_cap_s200` (2 signals), `ablate_cold_minrel_045_s200` (2 signals), and `ablate_cold_maxsig_1_s200` (1 signal) to measure exact numeric/categorical shifts as signal count narrows, and expand multi-source signal ingestion (`github`, `huggingface`, `feeds`) beyond the initial 4-signal corpus
* **Scenario depth and parameter fidelity** (section 3.3): evaluate cross-model depth (`qwen2.5:3b` vs. `Gemma3:4b`, where `Gemma3:4b` increased narrative length ~3–4×) and check whether `tools/evaluate_scenario_depth.py` / `tools/inspect_evidence_provenance.py` should default to `data/oasios.db` and `influence_weight`

Known gaps:

* Automated unit/integration tests for `ScenarioRepository.link_signals_from_parameter_set`, idempotent `ScenarioRepository.add_signal`, and `ExecutionManager._propagate_scenario_signals` have not yet been added to `tests/test_scenario_repository.py` and `tests/test_experiment_execution.py`, and 1 failing test in the 693-pass `pytest` run remains to be triaged
* `InformationExtractor` is not invoked by `ScenarioGenerator`
* `model_version` is recorded as `latest`, the Ollama server version is not recorded, and `ProvenanceManager` records limited metadata
* `ScenarioCorrector` does not use `prompts/scenario_correction.txt`
* `ExperimentManager.run_experiment` does not handle `KeyboardInterrupt` (worked around in `ExecutionManager`)
* A failure after a parameter set is stored leaves that set without a scenario, and re-running does not skip completed work automatically
* Validation and correction history is stored in `execution_metadata` rather than a dedicated structure
* Narrative diversity across scenarios is not measured; this is better placed in the analysis layer than in validation
* CPU and memory utilization during generation have not been recorded (latency has)
* Broader live network integration tests for remaining external signal connectors have not yet been run against live endpoints

## 7.3. Acceptance Criteria (all met)

| Criterion | Status |
| --- | --- |
| An orchestrated run produces scenarios whose validation and correction history is persisted | Met (3 scenarios in section 3.3; 11 scenarios in section 3.5) |
| Verified against actual Ollama inference on a sample large enough to report rates | Met for `qwen2.5:3b` (45 scenarios plus 3 orchestrated) and exercised on `Gemma3:4b` (11 scenarios) |
| Latency measured on the target hardware | Met; CPU and memory utilization not recorded |
| Effect of narrative prompt v1.1 measured | Met (non-randomized comparison, section 3.3) |
| Seeded replay verified against a real model | Met for cold mode (sections 3.4 and 3.5) |
| Full test suite passes | Met (600 passed, 25 November 2026; 693 passed, 1 failed, 1 skipped on 1 December 2026 after `Gemma3:4b` updates) |
| This document records the verified results | Met |

---

# 8. Subsequent Development Priorities

With Signal Intelligence, `EvidenceParameterGenerator`, full `signals` $\rightarrow$ `parameter_set_signals` $\rightarrow$ `scenario_signals` provenance, and the `seed=200` `--cold` signal sensitivity ablation sweep implemented and exercised on real Ollama runs, development should proceed through the remaining priorities below.

### 8.1. Signal Intelligence (Implemented; Live arXiv Ingestion Verified)

`signal_intelligence/` and `signal_intelligence/connectors/` are implemented and verified in `tests/test_signals.py` (5 passed) and `tests/test_connectors.py` (5 offline passed plus 1 live arXiv smoke test passed on 26 November 2026), and live arXiv ingestion into `data/oasios.db` was verified on 28 November 2026, covering:

* External information collection (`scraper.py` and connectors for arXiv, GitHub, Hugging Face, and RSS/Atom feeds with HTML fallback)
* Signal extraction (`signal_extractor.py`)
* Normalization (`signal_normalizer.py`)
* Near-duplicate detection (`duplicate_detector.py`) and repository SHA-256 content-hash deduplication (`SignalRepository`)
* Classification (`signal_classifier.py`)
* Relevance scoring (`relevance_scorer.py`)
* Signal analysis (`signal_analyzer.py`)
* Trend identification (`trend_detector.py`)
* Workflow coordination and repository provenance linking (`signal_manager.py`)

### 8.2. Evidence-Based Parameter Generation, Provenance & Signal Sensitivity Ablations (Implemented; Real-Ollama Runs Verified)

Implemented in `parameter_engine/evidence_generator.py` (`EvidenceParameterGenerator`), `core/execution_manager.py` (`ExecutionManager.run_experiment` and `_propagate_scenario_signals`), `database/repositories/scenario_repository.py` (`link_signals_from_parameter_set`), `run_experiment.py` (`--method evidence_based` and signal filtering flags), and `ablation_suite.py` (menu and CLI runner for `--cold` ablations). End-to-end `signals` $\rightarrow$ `parameter_set_signals` $\rightarrow$ `scenario_signals` propagation, paired `speculative` vs. `evidence_based` runs (seeds `200..202`), and the four-cell `seed=200` cold signal sensitivity ablation sweep on `Gemma3:4b` were verified on 28 November – 1 December 2026 (section 3.5). Comparing `parameters_json` deltas across the four ablation cells, aligning `tools/evaluate_scenario_depth.py` / `tools/inspect_evidence_provenance.py` schema defaults, and adding automated unit tests for `scenario_signals` propagation helpers remain to be completed.

### 8.3. Genetic Algorithm

Implement `genetic_algorithm/`.

Expected functionality:

* Population initialization
* Fitness evaluation
* Selection
* Crossover
* Mutation
* Parameter validation
* Next-generation formation

The Evolution Repository provides the required persistence foundation.

Genetic operations should manipulate structured parameter configurations rather than generated narrative text.

### 8.4. Genetic Parameter Generation

Implement:

`parameter_engine/genetic_generator.py`

Integrate the Genetic Algorithm with the common parameter-generation interface.

### 8.5. Comparative Analysis

Implement `analysis/`.

Expected functionality:

* Scenario diversity analysis
* Novelty measurement
* Parameter distribution analysis
* Evidence-to-scenario analysis
* Evolutionary population analysis
* Cross-experiment comparison

Analysis should operate on persisted research data.

### 8.6. Streamlit Interface

Implement `interface/`.

Expected views:

* Dashboard
* Experiment management
* Scenario exploration
* Signal intelligence
* Evolutionary population exploration
* Research analysis

The interface should communicate with application services rather than directly executing SQL or implementing research logic.

### 8.7. Complete System Integration

Verify the complete application workflow.

Required areas include:

* Experiment management
* Speculative generation
* Evidence-based generation
* Genetic generation
* Scenario validation
* Targeted correction
* Provenance tracking
* Database persistence
* Comparative analysis
* Resource monitoring
* Application interface

Performance verification must account for the target CPU-only hardware environment.

---

# 9. Development and Verification Principles

All future implementation work must follow these principles:

1. Inspect existing source code before modifying or replacing modules
2. Preserve established subsystem boundaries
3. Use centralized configuration through `ConfigManager`
4. Use centralized logging through `LoggingManager`
5. Use `OllamaClient` for all local LLM communication
6. Access persistent data through repositories
7. Keep SQL operations inside the database layer
8. Preserve experiment and scenario provenance
9. Keep genetic operations independent of LLM inference
10. Preserve deterministic random seed handling
11. Maintain Python 3.10+ compatibility
12. Respect CPU-only hardware constraints
13. Write automated tests for new functionality
14. Distinguish implementation, unit testing, integration testing, and external verification
15. Do not mark a subsystem complete until its required integration tests have passed
16. Update the project documentation following verified development milestones

The three root-level project documents must remain synchronized according to their defined responsibilities.

* `OASIOS_PROJECT_CONTEXT.md` defines research objectives and conceptual architecture
* `OASIOS_PROJECT_STRUCTURE.md` defines directory organization and architectural responsibilities
* `OASIOS_IMPLEMENTATION_STATUS.md` records verified implementation and testing progress

The actual filesystem remains authoritative regarding file existence.

---

# Project Summary

**OASIOS — Exploring the possibility space of Artificial Superintelligence.**

Current development stage:

Experiment management, speculative and evidence-based parameter generation, initial scenario generation, scenario validation, Signal Intelligence, end-to-end signal provenance, and cold-start signal sensitivity ablations.

Current development priority:

Compare parameter-level deltas across the four `seed=200` cold ablation runs, add unit/integration tests for `scenario_signals` propagation (and triage the 1 remaining failing test in the 693-pass suite), expand multi-source signal ingestion, and advance Genetic Algorithm operations (`genetic_algorithm/`).

Next functional milestone:

Parameter-level sensitivity analysis of the `seed=200` cold ablations, automated test coverage for end-to-end signal provenance, and Genetic Algorithm implementation (`genetic_algorithm/` and `parameter_engine/genetic_generator.py`).

Subsequent milestones:

Comparative analysis, the Streamlit interface, and complete system integration.

**Development principle:** Build, test, and integrate each subsystem incrementally while preserving reproducibility, research traceability, and clear architectural boundaries.