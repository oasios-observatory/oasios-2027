---
document: OASIOS Observatory — Project Context
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---


# OASIOS Observatory — Project Context

**Project:** Open Artificial Superintelligence Ontologies and Scenarios Observatory  
**Version:** 0.2.0  
**Project Type:** Experimental Research Platform  
**Last Updated:** 6 December 2026

---

## 1. Project Overview

OASIOS is a modular, experiment-driven research platform designed to explore alternative future scenarios involving artificial superintelligence (ASI).

The platform uses locally hosted large language models (LLMs) — standardized on `Gemma3:4b` via Ollama — to generate structured scenario narratives based on parameter configurations produced through three complementary approaches:

- Speculative generation.
- Evidence-based generation.
- Genetic generation.

Generated scenarios undergo structural, semantic, and consistency validation before admission into the validated scenario collection.

OASIOS also incorporates weak signal collection and analysis to support evidence-informed scenario generation.

The platform is an exploratory research system, not a predictive forecasting engine. Its purpose is to investigate the possibility space of ASI development, identify emerging patterns, and examine relationships between technological, economic, political, and societal developments.

The system prioritizes reproducibility, research traceability, modularity, and resource-efficient local execution on CPU-only hardware.

### 1.1. Current Development Stage

OASIOS has progressed across core infrastructure, repository persistence, Signal Intelligence, evidence-based parameter generation, end-to-end signal provenance (`signals` → `parameter_set_signals` → `scenario_signals`), real-Ollama paired comparative runs, reproducible `--cold` signal sensitivity ablations (`ablation_suite.py`), genetic execution integration (`tests/test_genetic_execution.py`), and production-database orchestrator execution (`tools/cli_orchestrator.py` targeting `data/oasios.db`).

The following components have been implemented and individually tested or verified through their respective automated test suites or real-Ollama runs:

- Configuration Manager (`core/config_manager.py`, standardized on `Gemma3:4b` as default model).
- Logging Manager.
- Ollama Client (`core/ollama_client.py`, supporting deterministic `seed` and `keep_alive=0` / `--cold` model unloading).
- SQLite Database Manager (`data/oasios.db` full 9-table schema).
- Experiment Repository.
- Parameter Repository (`parameter_set_signals` with `influence_weight`).
- Scenario Repository (with idempotent `add_signal` and `link_signals_from_parameter_set` provenance helpers).
- Signal Repository.
- Evolution Repository (with `ExecutionManager._prepare_genetic_pool` and `_run_one` candidate persistence verified in `tests/test_genetic_execution.py`).
- Cross-repository integration test suite.
- Experiment Manager (`core/experiment_manager.py`).
- Speculative Parameter Engine (`parameter_engine/speculative_generator.py`), `EvidenceParameterGenerator` (`parameter_engine/evidence_generator.py`), `GeneticParameterGenerator` (`parameter_engine/genetic_generator.py`), and parameter JSON schema.
- Genetic Algorithm subsystem (`genetic_algorithm/`):
  - `population.py`
  - `fitness.py`
  - `selection.py`
  - `crossover.py`
  - `mutation.py`
  - `evolution_manager.py`
- Genetic test suites (`tests/test_genetic_algorithm.py`, `tests/test_genetic_execution.py`, `tests/test_genetic_pipeline.py`).
- Initial Speculative Scenario Engine (`scenario_engine/`) and scenario JSON schema.
- Scenario Validation System (`validation/`) with validation history persistence through `ScenarioRepository`.
- Experiment execution orchestration (`core/execution_manager.py`, `run_experiment.py`, `ablation_suite.py`, and `tools/cli_orchestrator.py`), supporting `speculative`, `evidence_based`, and `genetic` workflows with automatic `scenario_signals` provenance propagation (`_propagate_scenario_signals`), `--cold` sensitivity ablations, and default persistence to `data/oasios.db`.
- Signal Intelligence subsystem (`signal_intelligence/`) and external source connectors (`signal_intelligence/connectors/`), verified via:
  - `tests/test_signals.py`
  - `tests/test_connectors.py`
  - Live arXiv and GitHub ingestion into `data/oasios.db`.

The database schema has been implemented, including tables, foreign key relationships, JSON validation constraints, and indexes.

All five database repositories have passed their individual automated test suites.

The Evolution Repository provides:

- Evolutionary generation management.
- Individual creation and retrieval.
- Fitness evaluation persistence.
- Individual ranking.
- Population retrieval and statistics.
- Parent-child lineage tracking.
- Ancestor and descendant retrieval.
- Evolutionary history retrieval.
- Generation and individual deletion.

The following higher-level components and investigations remain active or planned:

- Re-running the `seed=200` cold signal sensitivity ablations now that `EvidenceParameterGenerator._CLASSIFICATION_DELTAS` is aligned with `SignalClassifier` labels (`alignment_and_safety`, `compute_and_hardware`, `governance_and_policy`, `geopolitics_and_security`, `economic_and_labor`, `ai_capability`).
- Expanding live signal-filtering ablations across broader connector sources (`HuggingFaceConnector`, `FeedConnector`).
- Broader end-to-end regression and multi-generation verification of Genetic Algorithm execution (`genetic_algorithm/` and `parameter_engine/genetic_generator.py`) within experiment orchestration.
- Resource monitoring (`core/resource_manager.py`).

Detailed implementation progress and verification results are maintained in `docs/OASIOS_IMPLEMENTATION_STATUS.md`.

---

## 2. Research Objectives

OASIOS aims to:

- Explore alternative ASI development trajectories.
- Investigate how different initial conditions influence generated futures.
- Compare speculative and evidence-informed scenarios.
- Apply genetic algorithms to explore parameter combinations.
- Investigate scenario diversity, novelty, and convergence.
- Identify recurring patterns and critical uncertainties.
- Examine relationships between weak signals and generated scenarios.
- Support reproducible scenario-generation experiments.
- Investigate technological, economic, political, and societal developments.
- Explore alternative pathways toward artificial superintelligence.

The system should support systematic experimentation rather than produce isolated speculative narratives.

---

## 3. Generation Methodology

OASIOS supports three complementary parameter-generation approaches.

### 3.1. Speculative Generation

Speculative generation uses randomized parameter sampling to explore a broad possibility space.

Potential parameters include:

- AI capability progression.
- Technological development.
- AI architecture.
- Economic transformation.
- Governance.
- Alignment and control.
- Geopolitical competition.
- Human-AI relationships.
- Technological concentration.
- ASI emergence.

Random seeds and parameter configurations must be preserved to support experiment reproducibility.

### 3.2. Evidence-Based Generation

Evidence-based generation uses collected weak signals and emerging trends to influence parameter generation.

The workflow includes:

1. External information collection (including connectors for arXiv, GitHub, Hugging Face, and RSS/Atom/HTML feeds with per-host pacing, `Retry-After` backoff, and configurable `robots.txt` enforcement).
2. Signal extraction.
3. Normalization.
4. Near-duplicate detection and repository SHA-256 deduplication.
5. Classification.
6. Relevance scoring.
7. Signal analysis.
8. Trend identification.
9. Parameter mapping.
10. Evidence-informed parameter generation.

Parameter sets and scenarios retain references to the signals that influenced their generation (`parameter_set_signals` and `scenario_signals`).

The Signal Intelligence pipeline, connectors, `EvidenceParameterGenerator` (`parameter_engine/evidence_generator.py`), `ExecutionManager` / `ScenarioRepository` provenance propagation, and the `ablation_suite.py` cold-start ablation runner are implemented, with live arXiv and GitHub ingestion, paired `speculative` vs. `evidence_based` runs (`comp_spec_s200` / `comp_ev_s200`), and a four-cell `seed=200` `--cold` signal sensitivity sweep (`ablate_cold_base_s200`, `ablate_cold_cap_s200`, `ablate_cold_minrel_045_s200`, `ablate_cold_maxsig_1_s200`) verified on `Gemma3:4b`.

Parameter-level comparison across those ablation cells, dedicated unit/integration tests for the `scenario_signals` propagation helpers, and broader multi-connector signal ingestion are active next steps.

### 3.3. Genetic Generation

Genetic generation uses evolutionary algorithms to explore and evolve parameter configurations.

The intended operations include:

1. Population initialization.
2. Fitness evaluation.
3. Selection.
4. Crossover.
5. Mutation.
6. Parameter validation.
7. Next-generation formation.

Genetic operations should primarily manipulate structured parameters rather than narrative text.

Potential fitness dimensions include:

- Novelty.
- Diversity.
- Consistency.
- Plausibility.
- Strategic significance.

#### 3.3.1. Current Implementation Status

`EvolutionRepository` is implemented and individually tested, and the Genetic Algorithm modules (`genetic_algorithm/population.py`, `fitness.py`, `selection.py`, `crossover.py`, `mutation.py`, `evolution_manager.py`) along with `GeneticParameterGenerator` (`parameter_engine/genetic_generator.py`) and genetic test modules (`tests/test_genetic_algorithm.py`, `tests/test_genetic_execution.py`, `tests/test_genetic_pipeline.py`) are present in the codebase.

`EvolutionRepository` provides persistent storage and retrieval for evolutionary generations and individuals:

- Generation creation, retrieval, updating, and deletion.
- Individual creation, retrieval, updating, and deletion.
- Fitness evaluation storage.
- Individual ranking.
- Ranked population retrieval.
- Parent-child lineage tracking.
- Ancestor and descendant retrieval.
- Population statistics.
- Generation history retrieval.
- Referential integrity and deletion handling.

Lineage/population persistence and scenario-candidate creation in `ExecutionManager` have initial test and `--cold` smoke coverage; broader regression and multi-generation integration status is tracked in `docs/OASIOS_IMPLEMENTATION_STATUS.md`.

The Genetic Algorithm and Evolution Repository must remain separate architectural components:

- **Genetic Algorithm:** Performs evolutionary operations.
- **Evolution Repository:** Manages evolutionary persistence.

---

## 4. Scenario Generation Architecture

All three generation approaches share a common downstream scenario-generation pipeline.

### 4.1. Generation Workflow

```text
                  EXPERIMENT MANAGER
                          |
                          v
                 PARAMETER GENERATION
                          |
                          v
                 PARAMETER VALIDATION
                          |
                          v
                   PARAMETER MAPPING
                          |
                          v
                  SCENARIO GENERATOR
                          |
                          v
                 NARRATIVE GENERATION
                          |
                          v
             STRUCTURED INFORMATION EXTRACTION
                          |
                          v
                  SCENARIO ASSEMBLY
                          |
                          v
                  VALIDATION MANAGER
                          |
                          v
                  VALIDATION RESULTS
                          |
                 +--------+--------+
                 |                 |
                PASS              FAIL
                 |                 |
                 v                 v
           FINAL STORAGE     SCENARIO CORRECTOR
                                   |
                                   v
                              REVALIDATION
                                   |
                                   v
                            VALIDATION MANAGER
                                   |
                                   v
                              FINAL RESULT

```

The workflow is coordinated by the Scenario Generator, while individual components retain distinct responsibilities.

#### Component Responsibilities

| Component | Responsibility |
| --- | --- |
| Experiment Manager | Coordinates experiment lifecycle and execution. |
| Parameter Generator | Produces parameter configurations (`SpeculativeParameterGenerator`, `EvidenceParameterGenerator`, `GeneticParameterGenerator`). |
| Parameter Validator | Validates parameter configurations. |
| Parameter Mapper | Converts validated parameters into scenario specifications and prompt context. |
| Scenario Generator | Coordinates scenario-generation operations. |
| Narrative Generator | Generates narrative content through Ollama. |
| Information Extractor | Extracts structured information from generated narratives. |
| Scenario Assembler | Combines narrative and structured metadata. |
| Validation Manager | Coordinates scenario validation. |
| Structural Validator | Validates scenario structure and schema compliance. |
| Semantic Validator | Evaluates semantic requirements. |
| Consistency Validator | Evaluates internal logical consistency. |
| Scenario Corrector | Performs targeted LLM corrections. |
| Scenario Repository | Persists scenarios, signal provenance (`scenario_signals`), and validation history. |

### 4.2. Generation Principles

The following principles govern scenario generation:

1. Parameter generation and scenario generation remain separate.
2. Structured parameter configurations are the primary inputs.
3. Narrative generation uses locally hosted LLMs.
4. Structured information is extracted from generated narratives.
5. Scenario assembly combines narrative and structured metadata.
6. Parameter validation occurs before scenario generation.
7. Scenario validation occurs after scenario assembly.
8. Structural, semantic, and consistency validation are coordinated through `validation/`.
9. Validation failures can trigger targeted correction through `scenario_engine/scenario_corrector.py`.
10. Correction attempts are limited.
11. Parameter-derived scenario fields are repaired deterministically before any LLM correction is attempted.
12. Corrected scenarios must undergo validation again.
13. Validation and correction history must be recorded.
14. Only scenarios passing final validation enter the validated scenario collection.

The Scenario Generator coordinates these operations rather than independently implementing every validation, correction, or persistence mechanism.

Responsibilities remain separated:

* **Validation subsystem:** Responsible for validation orchestration.
* **Scenario Corrector:** Responsible for targeted LLM corrections.
* **Scenario Repository:** Responsible for persistence.

### 4.3. Validation Levels

OASIOS distinguishes between parameter validation, basic scenario schema validation, and comprehensive scenario validation.

| Validation Level | Responsibility | Component |
| --- | --- | --- |
| Parameter Validation | Parameter types, permitted ranges, schema compliance, and cross-parameter constraints. | `parameter_engine/parameter_validator.py` |
| Basic Scenario Schema Validation | Basic scenario JSON structure and schema compliance. | Superseded in the generation workflow by `validation/structural_validator.py`; `ScenarioGenerator.validate_scenario()` is retained for backward compatibility. |
| Structural Validation | Comprehensive scenario structure and schema compliance. | `validation/structural_validator.py` |
| Semantic Validation | Semantic requirements and narrative properties. | `validation/semantic_validator.py` |
| Consistency Validation | Internal logical consistency between scenario elements. | `validation/consistency_validator.py` |

Basic schema validation does not replace the comprehensive Scenario Validation System.

The comprehensive validation workflow must produce standardized results and support validation history persistence through `ScenarioRepository`.

### 4.4. Initial Functional Milestone

The first functional milestone is a complete speculative generation pipeline:

```text
              EXPERIMENT
                  |
                  v
          RANDOMIZED PARAMETERS
                  |
                  v
          PARAMETER VALIDATION
                  |
                  v
            PARAMETER MAPPING
                  |
                  v
             OLLAMA INFERENCE
                  |
                  v
          SCENARIO GENERATION
                  |
                  v
          INFORMATION EXTRACTION
                  |
                  v
           SCENARIO ASSEMBLY
                  |
                  v
          BASIC SCHEMA VALIDATION
                  |
                  v
             SQLITE STORAGE

```

This represents the initial scenario-generation milestone.

The subsequent validation milestone extends this workflow with:

* Comprehensive structural, semantic, and consistency validation.
* Targeted correction.
* Final validation.
* Validation history persistence.

Together, these milestones establish a reproducible working application before evidence-based and genetic generation are introduced.

---

## 5. Technical Stack

| Component | Technology |
| --- | --- |
| Programming language | Python 3.10+ |
| Local LLM runtime | Ollama (standardized default model: `Gemma3:4b`) |
| Database | SQLite (`data/oasios.db`) |
| Data interchange | JSON |
| Data validation | Pydantic / JSON Schema |
| Genetic algorithms | DEAP / Custom Python |
| HTTP requests | Requests / Python `urllib` |
| Web scraping / feeds | BeautifulSoup / Python `xml.etree.ElementTree` |
| Data processing | Pandas / NumPy |
| Visualization | Plotly |
| User interface | Streamlit |
| Testing | Pytest |

### 5.1. Hardware Constraints

**Target environment:**

* Intel Core i7 (ThinkPad X1 Carbon) or equivalent.
* 16 GB RAM.
* No dedicated GPU (CPU-only inference).
* Windows or Linux.
* Python 3.10+.

**Performance & memory discipline:**

* Use lightweight quantized models (`Gemma3:4b`).
* Execute inference sequentially.
* Use `--cold` (`keep_alive=0`) for seeded reproducibility and to unload the model between requests so 16 GB RAM machines avoid out-of-memory conditions (~201–243 s per cold scenario on CPU; run `--count 1` per ablation cell).
* Limit context length.
* Cache intermediate results.
* Monitor CPU, memory, and inference latency.
* Implement experiment checkpoints and recovery.

Ollama operates as an independent local service accessed through HTTP.

SQLite is included in Python's standard library.

---

## 6. System Architecture

OASIOS uses a modular architecture that separates infrastructure, research logic, persistence, validation, analysis, and user interaction.

| Subsystem | Responsibility |
| --- | --- |
| `core/` | Infrastructure, experiment lifecycle, and execution orchestration. |
| `config/` | Configuration and validation schemas. |
| `database/` | SQLite persistence and repositories. |
| `parameter_engine/` | Speculative, evidence-based, and genetic parameter generation, mapping, and validation. |
| `scenario_engine/` | Scenario generation, assembly, and targeted corrections. |
| `signal_intelligence/` | Weak signal collection, connectors, processing, and analysis. |
| `genetic_algorithm/` | Evolutionary parameter operations. |
| `validation/` | Structural, semantic, and consistency validation. |
| `analysis/` | Research and statistical analysis. |
| `interface/` | User interaction and visualization. |
| `prompts/` | Reusable LLM prompt templates. |
| `tests/` | Automated testing. |

The detailed directory organization and component boundaries are defined in `docs/OASIOS_PROJECT_STRUCTURE.md`.

### 6.1. Infrastructure Architecture

Core infrastructure provides shared services:

* Configuration management.
* Centralized logging.
* Local LLM communication.
* Database connection management.
* Experiment and execution orchestration.
* Resource monitoring.

Application components should use these shared services instead of implementing independent infrastructure mechanisms.

The principal infrastructure responsibilities are:

| Component | Responsibility |
| --- | --- |
| `ConfigManager` | Centralized application configuration (standardized on `Gemma3:4b`). |
| `LoggingManager` | Centralized logging. |
| `OllamaClient` | Local LLM communication (`seed` and `keep_alive` support). |
| `DatabaseManager` | Database connection and transaction management. |
| `ExperimentManager` | Experiment lifecycle and research workflow coordination. |
| `ExecutionManager` | Step-by-step orchestration of speculative, `evidence_based`, and `genetic` experiment runs inside `ExperimentManager.run_experiment`, including `parameter_set_signals` (`influence_weight`) and `scenario_signals` provenance propagation. |

Resource monitoring may be provided by a separate service as the architecture develops.

### 6.2. Persistence Architecture

SQLite (`data/oasios.db`) provides persistent storage for:

* Experiments.
* Parameter sets.
* Scenarios.
* Signals.
* Parameter-to-signal relationships (`parameter_set_signals`).
* Scenario-to-signal relationships (`scenario_signals`).
* Validation results.
* Evolutionary generations.
* Evolutionary individuals.

The five implemented repositories are:

1. Experiment Repository.
2. Parameter Repository.
3. Scenario Repository.
4. Signal Repository.
5. Evolution Repository.

Repositories encapsulate domain-specific database operations.

Application modules must access persistent data through repositories rather than distributing SQL statements throughout the application.

The Database Manager provides centralized connection and transaction management.

Validation and correction components must use the Scenario Repository for persistence rather than implementing independent database operations.

The existence of database structures and repository persistence methods does not, by itself, establish that the complete validation workflow has been integrated.

### 6.3. Database Design Principles

* Use SQLite foreign key constraints.
* Enable foreign key enforcement.
* Use transactions for multi-step operations.
* Store structured objects as JSON where appropriate.
* Maintain experiment and scenario provenance.
* Preserve evolutionary parent-child relationships.
* Support querying and filtering.
* Include creation and modification timestamps.
* Add indexes for frequently queried fields.
* Handle database errors consistently.
* Centralize SQL operations within repositories.
* Keep database infrastructure independent of application logic.

Detailed table definitions and relationships are maintained in `docs/data_model.md`.

---

## 7. Scenario Provenance

Scenario provenance is essential for reproducible research.

Each scenario retains, where applicable:

* Experiment ID.
* Parameter set ID.
* Generation method.
* Model name and version.
* Prompt version.
* Schema version.
* Random seed.
* Parent scenario IDs.
* Validation results.
* Correction history.

Evidence-based parameter sets and scenarios retain references to influencing signals:

* `parameter_set_signals` (storing `influence_description` and `influence_weight`)
* `scenario_signals` (storing `relationship_description`)

Genetic scenarios should retain their evolutionary lineage.

The Scenario Repository provides persistence support for:

* Scenario metadata.
* Generation information.
* Parent scenario references.
* Signal relationships (`add_signal` and `link_signals_from_parameter_set`).
* Validation history.

Repository-level persistence capabilities must be distinguished from the integration of validation and correction workflows.

The Evolution Repository provides persistence support for evolutionary provenance.

Each evolutionary individual retains references to:

* Its generation.
* Its parameter set.
* Its parent individuals.

Fitness evaluations and assigned rankings are stored alongside individual records.

Parent-child relationships support evolutionary lineage reconstruction, while recursive ancestor retrieval enables historical population analysis.

---

## 8. Research Analysis

OASIOS is intended to support comparative analysis across experiments and generated scenarios.

Potential analytical dimensions include:

* Scenario diversity.
* Scenario novelty.
* Parameter distributions.
* Recurring technological developments.
* Economic and societal transformation.
* Governance patterns.
* AI capability trajectories.
* Alignment and control outcomes.
* Convergence and divergence between scenarios.
* Relationships between weak signals and generated futures.
* Evolutionary population characteristics.

The Analysis subsystem should operate on stored experimental data rather than duplicate generation or persistence functionality.

Research conclusions should distinguish between:

1. Model-generated speculation.
2. Evidence-supported interpretations.
3. Statistical observations.
4. Researcher-defined assumptions.

Generated scenarios must not be treated as reliable predictions of future events.

---

## 9. Reproducibility and Experiment Management

Every experiment preserves sufficient information to reproduce or inspect its execution.

Important information includes:

* Experiment configuration.
* Parameter-generation method.
* Random seed.
* Parameter configurations.
* Model name and version.
* Prompt version.
* Schema version.
* Scenario outputs.
* Validation history.
* Execution metadata.
* Influencing signals, where applicable.
* Evolutionary lineage, where applicable.

The Experiment Manager coordinates application workflows and experiment lifecycle management, while `ExecutionManager` coordinates per-scenario execution (invoked via `run_experiment.py`, `ablation_suite.py`, or `tools/cli_orchestrator.py`).

Repositories remain responsible for persistence operations.

Reproducibility also requires retaining the relationship between generated parameter configurations, model execution settings (`--cold` / `keep_alive=0`), scenario outputs, and validation results.

---

## 10. Development Strategy

OASIOS follows incremental implementation.

The preferred development sequence is:

1. Core infrastructure.
2. Database infrastructure.
3. Database schema implementation.
4. Database repository implementation.
5. Repository integration testing.
6. Experiment management.
7. Speculative parameter generation.
8. Initial scenario generation.
9. Scenario validation and correction.
10. Signal Intelligence and connectors.
11. Evidence-based generation.
12. Genetic Algorithm implementation.
13. Comparative analysis.
14. User interface.
15. System integration and optimization.

### 10.1. Current Development Milestone

Core infrastructure, the database schema, all five database repositories, repository integration tests, Experiment Manager, speculative, evidence-based, and genetic parameter generation (`parameter_engine/`), Genetic Algorithm modules (`genetic_algorithm/`), initial Scenario Engine, Scenario Validation System, `ExecutionManager` / `run_experiment.py` / `ablation_suite.py` / `tools/cli_orchestrator.py`, and Signal Intelligence have been implemented in the codebase.

The current implementation includes:

* Experiment lifecycle management.
* Speculative, evidence-based, and genetic parameter generation (`SpeculativeParameterGenerator`, `EvidenceParameterGenerator`, and `GeneticParameterGenerator`).
* Genetic Algorithm operators and workflow coordination:
* Population.
* Fitness.
* Selection.
* Crossover.
* Mutation.
* `evolution_manager`.


* Parameter validation.
* Parameter-to-scenario mapping.
* Initial narrative generation.
* Scenario assembly.
* Structural, semantic, and consistency validation.
* Deterministic repair and limited targeted LLM correction.
* Final validation and persistence of validated and rejected scenarios with validation and correction history.
* Signal Intelligence pipeline:
* `scraper`
* `extractor`
* `normalizer`
* `duplicate_detector`
* `classifier`
* `relevance_scorer`
* `analyzer`
* `trend_detector`
* `signal_manager`


* Signal connectors:
* `arxiv`
* `github`
* `huggingface`
* `feeds`


* SQLite persistence and full parameter/scenario provenance linking (`parameter_set_signals` and `scenario_signals`).
* Interactive/CLI `--cold` signal sensitivity ablation runner (`ablation_suite.py`) and interactive/subcommand CLI orchestrator (`tools/cli_orchestrator.py`) defaulting to `data/oasios.db`.

The Information Extractor module is implemented but is not yet invoked by the generation workflow.

The Scenario Engine, Validation System, and experiment orchestration have undergone automated verification using mocked Ollama inference and real-model runs with:

* `qwen2.5:3b` (48 scenarios).
* `Gemma3:4b` (across `ev_provenance_check`, paired `comp_spec_s200` / `comp_ev_s200` runs on seeds 200–202, four `seed=200` `--cold` signal sensitivity ablation cells, a genetic `--cold` smoke run, and `tools/cli_orchestrator.py` full pipeline and live `GitHubConnector` ingestion against `data/oasios.db`).

The end-to-end speculative milestone was closed on 25 November 2026 (full test suite: 600 passed).

Signal Intelligence and `EvidenceParameterGenerator` were verified in automated tests on 26 November 2026.

End-to-end `scenario_signals` provenance propagation and initial paired `Gemma3:4b` runs were verified on 28 November 2026.

Default `Gemma3:4b` standardization, `tests/test_select_model.py` fixes (`701 passed, 1 skipped` full suite), and the four-cell `seed=200` `--cold` signal sensitivity ablation sweep were verified on 1 December 2026, followed by genetic execution tests (`4/4`) on 2 December 2026 and real-database `tools/cli_orchestrator.py` verification on 3 December 2026.

**Active development priority:**

* Re-run `seed=200` cold signal sensitivity ablations with the aligned `EvidenceParameterGenerator._CLASSIFICATION_DELTAS` mapping (`736 passed, 1 skipped, 0 failed` test baseline, with `analysis/` and `interface/` implemented and tested).
* Expand live connector verification (`HuggingFaceConnector`, `FeedConnector`) and multi-source signal ablations.
* Broaden end-to-end verification of Genetic Algorithm execution and implement `core/resource_manager.py`.

The authoritative development roadmap and implementation progress are maintained in `docs/OASIOS_IMPLEMENTATION_STATUS.md`.

---

## 11. Design Principles

1. **Modularity:** Each subsystem has a clearly defined responsibility.
2. **Reproducibility:** Experiments retain their configurations and execution history.
3. **Traceability:** Scenarios can be traced to their originating parameters and evidence.
4. **Resource efficiency:** Local inference and deterministic Python operations are prioritized.
5. **Extensibility:** New generation methods and analytical techniques can be introduced independently.
6. **Separation of concerns:** Generation, validation, storage, and analysis remain distinct operations.
7. **Validation first:** Invalid data must not enter the validated scenario collection.
8. **Incremental implementation:** Modules are implemented and tested before integration into larger workflows.
9. **Persistence abstraction:** Application modules access persistent data through repositories.
10. **Consistent error handling:** Infrastructure and repository errors follow clearly defined exception conventions.

---

## 12. Development Guidelines

When contributing to OASIOS:

* Preserve the agreed modular architecture.
* Inspect existing source code before modifying modules.
* Avoid unnecessary dependencies and architectural complexity.
* Respect the CPU-only hardware constraint (use `--cold` / `keep_alive=0` and `--count 1` per cell for reproducible seeded runs).
* Prefer local Ollama inference over cloud APIs.
* Use Pydantic and JSON Schema for structured validation.
* Keep genetic operations independent of LLM inference.
* Use SQLite repositories rather than embedding SQL throughout application modules.
* Record experiment metadata and scenario provenance.
* Write automated tests for individual modules.
* Distinguish implemented, tested, integrated, and externally verified functionality.
* Update documentation after completed milestones.
* Preserve established naming conventions and public interfaces.
* Verify foreign key relationships and transaction behavior.
* Maintain Python 3.10+ compatibility.
* Do not mark a subsystem complete until its required integration tests have passed.
* Keep the three primary project documents synchronized according to their defined responsibilities.

### 12.1. Documentation Responsibilities

The three primary project documents have distinct responsibilities:

| Document | Authority |
| --- | --- |
| `docs/OASIOS_PROJECT_CONTEXT.md` | Research objectives, methodology, and conceptual architecture. |
| `docs/OASIOS_PROJECT_STRUCTURE.md` | Agreed directory organization and component responsibilities. |
| `docs/OASIOS_IMPLEMENTATION_STATUS.md` | Verified implementation progress and testing results. |

The following rules establish documentation authority:

* The actual filesystem determines file existence.
* `docs/OASIOS_IMPLEMENTATION_STATUS.md` determines verified implementation progress.
* `docs/OASIOS_PROJECT_STRUCTURE.md` determines the agreed architectural organization.

---

## Project Summary

**OASIOS — Exploring the possibility space of Artificial Superintelligence.**

**Current Development Priority (2026-12-06):** Execute approved Step 19 digest-pinned `Gemma3:4b` runs (`tools/run_pinned_step19.py` per `docs/STEP19_PROTOCOL.md`), audit claims via `analysis/claim_registry.py`, and complete human source reviews in `interface/governance_view.py`.

**Previous Priority (2026-12-05):** Pin `Gemma3:4b` model digests in Ollama to reach >=30 well-formed scenarios per condition for confirmatory Step 19 sensitivity analysis, review `CONDITIONAL` connector terms (`github`, `huggingface`, RSS feeds), and maintain reproducible committed-tree PDF reporting (`--reviewed-only` default).

**Next Functional Milestone:** Parameter-level sensitivity analysis of `evidence_based` scenarios, automated test coverage for end-to-end signal provenance and orchestrator workflows, and integrated Genetic Algorithm verification.