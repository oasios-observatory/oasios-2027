---
document: OASIOS Observatory — Project Structure
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# OASIOS Observatory — Project Structure

**Project:** Open Artificial Superintelligence Ontologies and Scenarios Observatory  
**Version:** 0.2.0  
**Last Updated:** 6 December 2026

---

## 1. Purpose

This document defines the directory structure, organization, and architectural responsibilities of OASIOS.

It establishes:

- Project directory organization.
- Responsibilities of individual subsystems.
- Boundaries between application modules.
- Infrastructure access conventions.
- Database and repository conventions.
- Testing organization.

This document describes the agreed architecture, including implemented and planned components. A listed file or directory does not necessarily exist or have been implemented.

The actual filesystem determines file existence.

Implementation progress is maintained in `docs/OASIOS_IMPLEMENTATION_STATUS.md`.

Research objectives and conceptual architecture are documented in `docs/OASIOS_PROJECT_CONTEXT.md`.

The three primary project documents (`docs/OASIOS_PROJECT_CONTEXT.md`, `docs/OASIOS_PROJECT_STRUCTURE.md`, and `docs/OASIOS_IMPLEMENTATION_STATUS.md`) have distinct responsibilities and should reference one another rather than duplicate detailed information.

---

## 2. Project Directory Structure

The following represents the agreed architectural organization of OASIOS.

```text
OASIOS/
│
├── analysis/
│   ├── __init__.py
│   ├── analysis_manager.py
│   ├── comparative_analysis.py
│   ├── diversity_analysis.py
│   ├── evidence_analysis.py
│   ├── evolutionary_analysis.py
│   ├── novelty_analysis.py
│   ├── archetype_analysis.py
│   ├── evidence_sensitivity.py
│   ├── model_filter.py
│   ├── parameter_analysis.py
│   ├── pdf_report.py
│   └── statistical_runner.py
│
├── config/
│   ├── schemas/
│   │   ├── experiment_schema.json
│   │   ├── parameter_schema.json
│   │   ├── scenario_schema.json
│   │   └── signal_schema.json
│   ├── database.json
│   ├── experiments.json
│   ├── logging.json
│   ├── models.json
│   ├── ollama.json
│   ├── feeds.json
│   ├── settings.json
│   ├── source_registry.json
│   └── sources.yaml
│
├── core/
│   ├── __init__.py
│   ├── config_manager.py
│   ├── execution_manager.py
│   ├── experiment_manager.py
│   ├── logging_manager.py
│   ├── ollama_client.py
│   └── resource_manager.py
│
├── data/
│   ├── backups/
│   ├── exports/
│   ├── processed/
│   ├── raw/
│   └── oasios.db
│
├── database/
│   ├── migrations/
│   ├── repositories/
│   │   ├── __init__.py
│   │   ├── experiment_repository.py
│   │   ├── parameter_repository.py
│   │   ├── scenario_repository.py
│   │   ├── signal_repository.py
│   │   └── evolution_repository.py
│   ├── __init__.py
│   ├── database.py
│   └── schema.sql
│
├── docs/
│   ├── OASIOS_CODING_GUIDELINES.md
│   ├── OASIOS_IMPLEMENTATION_STATUS.md
│   ├── OASIOS_PROJECT_CONTEXT.md
│   ├── OASIOS_PROJECT_STRUCTURE.md
│   ├── architecture.md
│   ├── data_model.md
│   ├── development.md
│   ├── experiments.md
│   ├── installation.md
│   └── methodology.md
│
├── genetic_algorithm/
│   ├── __init__.py
│   ├── crossover.py
│   ├── evolution_manager.py
│   ├── fitness.py
│   ├── mutation.py
│   ├── population.py
│   └── selection.py
│
├── interface/
│   ├── __init__.py
│   ├── analysis_view.py
│   ├── dashboard.py
│   ├── evolution_view.py
│   ├── experiment_view.py
│   ├── scenario_view.py
│   └── signal_view.py
│
├── logs/
│
├── parameter_engine/
│   ├── __init__.py
│   ├── evidence_generator.py
│   ├── genetic_generator.py
│   ├── parameter_generator.py
│   ├── parameter_mapper.py
│   ├── parameter_validator.py
│   └── speculative_generator.py
│
├── prompts/
│   ├── evidence_interpretation.txt
│   ├── information_extraction.txt
│   ├── narrative_generation.txt
│   ├── parameter_generation.txt
│   ├── scenario_correction.txt
│   ├── scenario_generation.txt
│   ├── semantic_validation.txt
│   ├── speculative_narrative.txt
│   └── targeted_correction.txt
│
├── reports/
│   └── test_results.json
│
├── scenario_engine/
│   ├── __init__.py
│   ├── information_extractor.py
│   ├── narrative_generator.py
│   ├── provenance_manager.py
│   ├── scenario_assembler.py
│   ├── scenario_corrector.py
│   ├── scenario_generator.py
│   └── scenario_manager.py
│
├── signal_intelligence/
│   ├── connectors/
│   │   ├── __init__.py
│   │   ├── arxiv.py
│   │   ├── base.py
│   │   ├── feeds.py
│   │   ├── github.py
│   │   └── huggingface.py
│   ├── __init__.py
│   ├── duplicate_detector.py
│   ├── relevance_scorer.py
│   ├── scraper.py
│   ├── signal_analyzer.py
│   ├── signal_classifier.py
│   ├── signal_extractor.py
│   ├── signal_manager.py
│   ├── signal_normalizer.py
│   └── trend_detector.py
│
├── tests/
│   ├── integration/
│   │   ├── __init__.py
│   │   ├── test_experiment_parameter_integration.py
│   │   └── test_full_repository_integration.py
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_analysis_manager.py
│   ├── test_cli_orchestrator.py
│   ├── test_config_manager.py
│   ├── test_connectors.py
│   ├── test_database.py
│   ├── test_diversity_and_novelty.py
│   ├── test_evidence_analysis.py
│   ├── test_experiment_execution.py
│   ├── test_experiment_repository.py
│   ├── test_experiments.py
│   ├── test_evolution_repository.py
│   ├── test_evolutionary_analysis.py
│   ├── test_genetic_algorithm.py
│   ├── test_genetic_execution.py
│   ├── test_genetic_pipeline.py
│   ├── test_interface.py
│   ├── test_logging_manager.py
│   ├── test_narrative_generator.py
│   ├── test_ollama_client.py
│   ├── test_parameter_analysis.py
│   ├── test_parameter_repository.py
│   ├── test_parameters.py
│   ├── test_scenario_repository.py
│   ├── test_scenarios.py
│   ├── test_seed_propagation.py
│   ├── test_select_model.py
│   ├── test_signal_provenance.py
│   ├── test_signal_repository.py
│   ├── test_signals.py
│   ├── test_streaming.py
│   └── test_validation.py
│
├── tools/
│   ├── __init__.py
│   ├── cli_orchestrator.py
│   ├── create_oasios.py
│   ├── evaluate_scenario_depth.py
│   ├── inspect_evidence_provenance.py
│   ├── project_inspector.py
│   └── project_structure_verifier.py
│
├── validation/
│   ├── __init__.py
│   ├── consistency_validator.py
│   ├── results.py
│   ├── semantic_validator.py
│   ├── structural_validator.py
│   └── validation_manager.py
│
├── .env
├── .env.example
├── .gitignore
├── ablation_suite.py
├── audit_scenarios.py
├── calibrate_validation.py
├── main.py
├── pyproject.toml
├── README.md
├── requirements.txt
├── run_experiment.py
└── select_model.py

```

> **Important:** This is an architectural reference, not a verified filesystem inventory.

Directories such as `reports/`, `database/migrations/`, and `tests/integration/` represent organizational provisions and should be introduced when needed.

Generated databases, logs, temporary files, environment-specific configuration, and other runtime artifacts should be managed through `.gitignore`.

---

## 3. Directory Responsibilities

### 3.1. `analysis/`

Responsible for statistical, comparative, and research-oriented analysis of experiments and generated scenarios.

| Module | Responsibility |
| --- | --- |
| `analysis_manager.py` | Coordinates analytical workflows |
| `comparative_analysis.py` | Compares generated scenarios |
| `diversity_analysis.py` | Measures scenario diversity |
| `evidence_analysis.py` | Examines evidence-to-scenario relationships |
| `evolutionary_analysis.py` | Analyzes evolutionary populations |
| `novelty_analysis.py` | Measures scenario novelty |
| `archetype_analysis.py` | Silhouette-selected k-means clustering and possibility-space coverage |
| `evidence_sensitivity.py` | Step 19 category-level parameter sensitivity & reviewed vs. full comparison |
| `model_filter.py` | Per-model pinned (`digest != latest`) vs. unpinned scenario cohort partitioning |
| `parameter_analysis.py` | Analyzes parameter distributions |
| `claim_registry.py` | Epistemic Claim Registry and confirmatory `n >= 30` gate auditor |
| `pdf_report.py` | Modular, provenance-stamped PDF report generator (`full`, single-section, `scenarios_detail`, `signals_detail`) |
| `statistical_runner.py` | Multi-seed bootstrap CI, Cohen's d, and permutation tests |

Analysis operates on persisted research data rather than implementing independent generation or persistence functionality.

Research findings should distinguish between:

* Model-generated speculation.
* Evidence-supported interpretations.
* Statistical observations.
* Researcher-defined assumptions.

### 3.2. `config/`

Contains application configuration and structured data schemas.

| File | Responsibility |
| --- | --- |
| `settings.json` | General application settings |
| `database.json` | Database configuration |
| `experiments.json` | Experiment defaults |
| `logging.json` | Logging configuration |
| `models.json` | Available model definitions |
| `ollama.json` | Ollama connection and runtime configuration, including default model (`Gemma3:4b`) and `keep_alive` |
| `schemas/` | JSON schemas for structured application data |

Environment-specific overrides and sensitive configuration belong in `.env`.

`ConfigManager` provides centralized configuration access.

**Configuration precedence:**

1. Application defaults.
2. JSON configuration.
3. Environment variable overrides.
4. Explicit runtime overrides.

Schema validation and application configuration management are complementary responsibilities.

`ConfigManager` manages configuration access, while Pydantic and JSON Schema validate structured data.

### 3.3. `core/`

Contains foundational infrastructure and application orchestration.

#### Implemented modules

| Module | Responsibility |
| --- | --- |
| `config_manager.py` | Centralized application configuration (standardized on `Gemma3:4b` as default model) |
| `logging_manager.py` | Application logging |
| `ollama_client.py` | Local Ollama communication, including seeded generation and keep-alive control |
| `experiment_manager.py` | Experiment lifecycle and workflow coordination |
| `execution_manager.py` | Execution of speculative and evidence-based experiments |

`execution_manager.py` handles:

* `run_experiment` and `run_speculative_experiment`.
* Parameter generation.
* `parameter_set_signals` provenance linking through `_link_evidence_signals` (persisting `influence_weight`).
* Scenario generation.
* Validation.
* Persistence.
* Automatic signal provenance propagation to `scenario_signals` through `_propagate_scenario_signals` inside `ExperimentManager.run_experiment`.

#### Experiment and execution management boundaries

Experiment Manager and Execution Manager must retain distinct responsibilities.

* `ExperimentManager` owns lifecycle state and transitions.
* `ExecutionManager` owns the sequence of generation work and never changes lifecycle rules.

`run_experiment.py` in the project root is a command-line wrapper around both, supporting:

* `--method {speculative,evidence_based}`
* Evidence signal filters (`--signal-classification`, `--signal-source`, `--min-relevance`, `--max-signals`, `--evidence-weight`) and `--cold`.

`ablation_suite.py` in the project root provides an interactive menu and CLI harness wrapping `run_experiment.py` to run reproducible `--cold` signal sensitivity ablations and print read-only SQLite provenance/depth commentary.

`tools/cli_orchestrator.py` provides an interactive numbered menu and subcommand CLI (`generate`, `scrape`, `read-scenarios`, `analyze-signals`, `analyze-scenarios`, `compare-cohorts`, `analyze-evolution`, `all`, `menu`) targeting the configured production database (`data/oasios.db`) by default, with optional `--use-temp` isolation and a persistence adapter (`_PersistingParameterGenerator`) so parameter generators supply persisted parameter-set records to `ExecutionManager`.

### 3.4. `data/`

Contains persistent application data and generated research artifacts.

| Directory/File | Responsibility |
| --- | --- |
| `raw/` | Original collected information |
| `processed/` | Normalized and processed information |
| `exports/` | Exported research results |
| `backups/` | Database backups |
| `oasios.db` | Primary SQLite database containing the full 9-table schema (`experiments`, `parameter_sets`, `scenarios`, `signals`, `parameter_set_signals`, `scenario_signals`, `validation_results`, `evolutionary_generations`, `evolutionary_individuals`) |

Generated research data and development calibration databases (such as `data/calibration.db`, which holds calibration experiment stubs rather than full `scenarios` tables) should not be committed unnecessarily to version control.

`data/oasios.db` remains the authoritative persistence layer for structured application records.

### 3.5. `database/`

Responsible for SQLite persistence and repository operations.

#### Core components

| Component | Responsibility |
| --- | --- |
| `database.py` | Connection and transaction management |
| `schema.sql` | Relational database schema |
| `migrations/` | Future database schema migrations |
| `repositories/` | Domain-specific persistence operations |

#### Repository organization

| Repository | Responsibility |
| --- | --- |
| `ExperimentRepository` | Experiment definitions and lifecycle persistence |
| `ParameterRepository` | Parameter configuration persistence and `parameter_set_signals` relationships (`influence_weight`) |
| `ScenarioRepository` | Scenario persistence, validation history, and `scenario_signals` provenance (`add_signal`, `link_signals_from_parameter_set`) |
| `SignalRepository` | Weak signal persistence and relationships |
| `EvolutionRepository` | Evolutionary generations, individuals, fitness, rankings, and lineage |

All five repositories have been implemented and individually tested. Cross-repository integration tests have also been verified.

Implementation and testing status must remain consistent with `docs/OASIOS_IMPLEMENTATION_STATUS.md`.

#### Database Manager responsibilities

The Database Manager is responsible for:

* Connection management.
* Database initialization.
* Foreign key enforcement.
* Transaction management.
* Query execution.
* Batch query execution.
* Record retrieval.
* Database integrity checks.
* Context manager support.
* Database error handling.

The Database Manager owns connection and transaction infrastructure.

Repositories receive the Database Manager through dependency injection and must not independently create or close shared database connections.

#### Repository responsibilities

Repositories encapsulate SQL operations and expose domain-specific persistence methods.

They are responsible for:

* Creating, retrieving, updating, and deleting records.
* Validating persistence inputs.
* Serializing and deserializing structured JSON data.
* Enforcing domain-level relationships.
* Maintaining referential integrity.
* Performing atomic multi-step operations where necessary.
* Returning consistent domain data structures.

Application modules must access persistent data through repositories rather than distributing SQL statements throughout the application.

#### Database design

The current database schema defines nine tables:

1. `experiments`
2. `parameter_sets`
3. `signals`
4. `parameter_set_signals` (stores `parameter_set_id`, `signal_id`, `influence_description`, and `influence_weight`)
5. `scenarios`
6. `scenario_signals` (stores `scenario_id`, `signal_id`, and `relationship_description`)
7. `validation_results`
8. `evolutionary_generations`
9. `evolutionary_individuals`

Detailed table definitions, relationships, constraints, and indexes belong in `docs/data_model.md`.

#### Evolution Repository responsibilities

`EvolutionRepository` manages evolutionary persistence independently of genetic algorithm operations.

Its responsibilities include:

* Evolutionary generation creation and retrieval.
* Generation configuration and statistics management.
* Individual creation and retrieval.
* Parameter-set association.
* Parent-child lineage tracking.
* Fitness evaluation persistence.
* Individual ranking.
* Population retrieval.
* Ranked individual retrieval.
* Ancestor and descendant retrieval.
* Population statistics.
* Generation history.
* Individual and generation deletion.
* Evolutionary record counting and existence checks.

#### Important integrity requirements

* Individuals must reference existing generations and parameter sets.
* Parameter sets and generations must belong to the same experiment.
* Parents must belong to the same experiment as their children.
* Parent generations cannot be later than child generations.
* Ranking values must be positive integers when assigned.
* Multi-record ranking operations must be atomic.
* Deleting an individual should preserve its children by removing references to the deleted parent.

The repository uses the shared Database Manager rather than maintaining independent database connections.

### 3.6. `docs/`

Contains technical and research documentation.

| Document | Responsibility |
| --- | --- |
| `OASIOS_CODING_GUIDELINES.md` | Coding style and engineering conventions |
| `OASIOS_IMPLEMENTATION_STATUS.md` | Verified implementation and testing progress |
| `OASIOS_PROJECT_CONTEXT.md` | Project objectives, research methodology, and conceptual architecture |
| `OASIOS_PROJECT_STRUCTURE.md` | Directory organization, subsystem responsibilities, and architectural boundaries |
| `architecture.md` | Component interactions and architectural decisions |
| `data_model.md` | Database schema and entity relationships |
| `development.md` | Development workflow and conventions |
| `experiments.md` | Experiment design and execution |
| `installation.md` | Installation and environment setup |
| `methodology.md` | Research methodology |

These documents should reference one another rather than duplicate detailed contents.

### 3.7. `genetic_algorithm/`

Responsible for evolutionary operations on structured parameter configurations.

| Module | Responsibility | Status |
| --- | --- | --- |
| `population.py` | Population initialization and management | Implemented (unverified end-to-end) |
| `fitness.py` | Fitness evaluation | Implemented (unverified end-to-end) |
| `selection.py` | Parent selection | Implemented (unverified end-to-end) |
| `crossover.py` | Parameter recombination | Implemented (unverified end-to-end) |
| `mutation.py` | Parameter mutation | Implemented (unverified end-to-end) |
| `evolution_manager.py` | Evolutionary workflow coordination | Implemented (unverified end-to-end) |

The Genetic Algorithm handles evolutionary operations.

The Evolution Repository handles evolutionary persistence.

These responsibilities must remain separate.

Genetic operations should primarily manipulate structured parameter configurations rather than narrative text.

Fitness evaluation should use explicitly defined and reproducible criteria.

Implementation structure is present in `genetic_algorithm/` (`tests/test_genetic_algorithm.py`, `tests/test_genetic_execution.py`, and `tests/test_genetic_pipeline.py`).

Integration, experiment orchestration, and test verification status must be confirmed in `docs/OASIOS_IMPLEMENTATION_STATUS.md`.

### 3.8. `interface/`

Contains the service-backed Streamlit user interface (`streamlit run interface/dashboard.py`).

#### Implemented modules

| Module | Responsibility |
| --- | --- |
| `__init__.py` | `ServiceContext` and `open_services()` repository/manager wiring |
| `dashboard.py` | System overview and multi-view sidebar router |
| `experiment_view.py` | Experiment filtering, creation, and Ollama-backed execution |
| `scenario_view.py` | Scenario browsing, detail inspection, and 3 scenario visualizations |
| `governance_view.py` | Human Source Governance & Terms-of-Service review UI |
| `signal_view.py` | Signal filtering, connector scraping, and 3 signal visualizations |
| `evolution_view.py` | Evolutionary generation trajectories and ranked individuals |
| `analysis_view.py` | Comparative cohort analysis and Signal -> Scenario Links (Sankey, Tornado, Influence Matrix) |

The interface should communicate with application services rather than directly executing SQL or implementing research logic.

### 3.9. `logs/`

Contains application execution logs.

#### Expected log channels

| File | Responsibility |
| --- | --- |
| `oasios.log` | General application events |
| `inference.log` | LLM inference activity |
| `validation.log` | Validation and correction events |
| `experiments.log` | Experiment execution events |

Logging is managed centrally through `LoggingManager`.

Individual modules should not create independent logging configurations.

### 3.10. `parameter_engine/`

Responsible for parameter generation, mapping, and validation.

| Module | Responsibility | Status |
| --- | --- | --- |
| `parameter_generator.py` | Common parameter-generation interface | Implemented (abstract/base interface) |
| `speculative_generator.py` | Randomized parameter generation | Implemented |
| `evidence_generator.py` | Evidence-informed parameter generation (`EvidenceParameterGenerator`) with signal weighting and `parameter_set_signals` provenance | Implemented |
| `genetic_generator.py` | Genetic parameter generation (`GeneticParameterGenerator`) | Implemented (unverified end-to-end) |
| `parameter_mapper.py` | Parameter mapping | Implemented |
| `parameter_validator.py` | Parameter validation | Implemented |

Specialized generators follow a common interface (`BaseParameterGenerator`).

Parameter generation remains separate from parameter persistence (`ParameterRepository`).

`generate_and_persist` and `ExecutionManager` persist validated parameter sets and link influencing signals through `parameter_set_signals`.

`ExecutionManager` then propagates this provenance to `scenario_signals` via `ScenarioRepository`.

The Parameter Engine produces validated structured configurations that can be consumed by the common scenario-generation pipeline.

### 3.11. `prompts/`

Contains reusable LLM prompt templates.

Prompt templates remain separate from Python implementation to support:

* Prompt experimentation.
* Version management.
* Reproducibility.
* Prompt refinement.
* Model-independent organization.

Prompt versions should be retained as part of experiment and scenario provenance.

Prompts should be accessed through the appropriate application components rather than duplicated across modules.

### 3.12. `scenario_engine/`

Responsible for scenario generation, narrative construction, information extraction, assembly, and scenario-level workflow coordination.

| Module | Responsibility | Status |
| --- | --- | --- |
| `scenario_generator.py` | Coordinates scenario-generation workflows and invokes ValidationManager | Implemented |
| `narrative_generator.py` | Generates scenario narratives from the `prompts/speculative_narrative.txt` template | Implemented |
| `information_extractor.py` | Extracts structured information | Implemented |
| `scenario_assembler.py` | Combines narrative and structured information | Implemented |
| `scenario_corrector.py` | Performs targeted scenario corrections | Implemented |
| `scenario_manager.py` | Manages scenario-level application operations | Implemented |
| `provenance_manager.py` | Coordinates scenario provenance | Implemented |

Scenario generation, assembly, validation, and persistence must remain distinct operations.

* The Scenario Engine is responsible for generating and constructing scenarios.
* The Validation subsystem is responsible for evaluating their structural, semantic, and consistency validity.
* The Scenario Repository provides persistence for scenarios, signal provenance (`scenario_signals`), validation results, and correction history.

#### Scenario correction boundary

`ScenarioCorrector` performs targeted corrections using validation feedback.

`ValidationManager` coordinates validation workflows and determines when correction is required.

Correction attempts must be limited, and every validation and correction operation must be recorded.

A corrected scenario must undergo validation again before admission into the validated scenario collection.

`ScenarioCorrector` must not independently implement validation orchestration or database persistence.

`ValidationManager` receives `ScenarioCorrector` through dependency injection.

`validation/` does not import `scenario_engine/`, which avoids a circular dependency.

Deterministic repair of parameter-derived fields (horizon, emergence profile, regime tags) is performed by `ValidationManager` before any LLM correction and never modifies narrative text.

### 3.13. `signal_intelligence/`

Responsible for weak signal collection, processing, and analysis.

| Module | Responsibility | Status |
| --- | --- | --- |
| `scraper.py` | External information collection and connector orchestration | Implemented |
| `signal_extractor.py` | Signal extraction | Implemented |
| `signal_normalizer.py` | Signal normalization | Implemented |
| `duplicate_detector.py` | Near-duplicate detection | Implemented |
| `signal_classifier.py` | Signal classification | Implemented |
| `relevance_scorer.py` | Relevance assessment | Implemented |
| `signal_analyzer.py` | Signal analysis | Implemented |
| `trend_detector.py` | Trend identification | Implemented |
| `signal_manager.py` | Processing workflow coordination and repository linking | Implemented |
| `connectors/` | External source adapters (`base.py`, `arxiv.py`, `github.py`, `huggingface.py`, `feeds.py`) | Implemented (`base.py` defines abstract interface) |

The Signal Manager coordinates signal-processing operations.

The Signal Repository handles persistence, while `ParameterRepository` and `ScenarioRepository` manage `parameter_set_signals` and `scenario_signals` associations across the full provenance chain:

```text
signals
   |
   v
parameter_set_signals
   |
   v
scenario_signals

```

Repository-level SHA-256 duplicate detection and intelligence-level near-duplicate detection serve different purposes and should remain separate.

External connectors fetch from external APIs/feeds or pre-supplied payloads/XML with bounded limits and explicit timeouts, normalizing into `RawCollectedItem` without coupling network I/O to scoring or persistence.

Signal provenance must be preserved when signals influence parameter generation or scenario construction.

External information collection should retain source references and collection metadata to support research traceability.

### 3.14. `tests/`

Contains automated tests.

Testing is organized around infrastructure, repositories, application functionality, and integration.

#### Infrastructure and repository tests

* `test_config_manager.py`
* `test_logging_manager.py`
* `test_ollama_client.py`
* `test_database.py`
* `test_experiment_repository.py`
* `test_parameter_repository.py`
* `test_scenario_repository.py`
* `test_signal_repository.py`
* `test_evolution_repository.py`

#### Application tests

| Test | Status |
| --- | --- |
| `test_analysis_manager.py` | Implemented |
| `test_cli_orchestrator.py` | Implemented |
| `test_connectors.py` | Implemented (offline unit tests + opt-in live arXiv smoke test) |
| `test_diversity_and_novelty.py` | Implemented |
| `test_evidence_analysis.py` | Implemented |
| `test_evolutionary_analysis.py` | Implemented |
| `test_experiments.py` | Implemented |
| `test_experiment_execution.py` | Implemented (speculative and evidence-based execution workflows) |
| `test_seed_propagation.py` | Implemented |
| `test_select_model.py` | Implemented (aligned with `Gemma3:4b` default model constants and menu indexing) |
| `test_streaming.py` | Implemented |
| `test_narrative_generator.py` | Implemented |
| `test_parameter_analysis.py` | Implemented |
| `test_parameters.py` | Implemented (validator, speculative, mapper, and evidence-based parameter tests) |
| `test_scenarios.py` | Implemented |
| `test_scenario_repository.py` | Implemented |
| `test_signal_provenance.py` | Implemented |
| `test_signals.py` | Implemented |
| `test_genetic_algorithm.py` | Implemented (unverified end-to-end) |
| `test_genetic_execution.py` | Implemented (unverified end-to-end) |
| `test_genetic_pipeline.py` | Implemented (unverified end-to-end) |
| `test_interface.py` | Implemented |
| `test_validation.py` | Implemented |

#### Integration tests

`tests/integration/` contains:

* `test_experiment_parameter_integration.py`
* `test_full_repository_integration.py`

These verify interactions between multiple repositories and application components.

Orchestration tests (`test_experiment_execution.py`) sit directly in `tests/`.

Integration testing progressively covers complete application workflows, including:

1. Speculative and evidence-based parameter generation.
2. Scenario generation.
3. Validation.
4. Correction.
5. Persistence.
6. End-to-end signal provenance:

```text
signals
   |
   v
parameter_set_signals
   |
   v
scenario_signals

```

#### Testing conventions

Distinguish between:

* Unit tests.
* Repository tests.
* Integration tests.
* External service tests.
* End-to-end tests.

Individual repository test results establish component-level correctness, not complete application integration.

The Evolution Repository test suite contains 43 automated tests and currently passes completely.

Testing status must be updated in `docs/OASIOS_IMPLEMENTATION_STATUS.md`.

### 3.15. `validation/`

Responsible for scenario validation and validation workflow coordination.

| Module | Responsibility | Status |
| --- | --- | --- |
| `results.py` | Shared validation result types | Implemented |
| `structural_validator.py` | Schema and structural validation | Implemented |
| `semantic_validator.py` | Semantic validation | Implemented |
| `consistency_validator.py` | Internal consistency validation | Implemented |
| `validation_manager.py` | Validation workflow coordination | Implemented |

#### Structural validation

Evaluates whether scenario data conforms to the expected schema and structural requirements.

#### Semantic validation

Evaluates whether generated scenario content satisfies defined semantic requirements.

Semantic validation may use deterministic checks and LLM-assisted assessment where appropriate.

The current implementation is deterministic only, including detection of prompt echo (parameter assignments and snake_case identifiers pasted into prose).

LLM-assisted assessment is not implemented.

#### Consistency validation

Evaluates relationships and compatibility between scenario elements, including contradictions and incompatible assumptions.

#### Validation Manager

Coordinates the validation process.

Its responsibilities include:

* Invoking the appropriate validators.
* Aggregating validation results.
* Identifying validation failures.
* Determining whether targeted correction is appropriate.
* Enforcing correction-attempt limits.
* Triggering revalidation after correction.
* Applying deterministic repair to parameter-derived fields before LLM correction.
* Recording validation workflow outcomes through `ScenarioRepository`, which persists results and the final status atomically.

Validation results and correction history should be retained through `ScenarioRepository`.

The Validation subsystem must not implement independent database persistence.

Only scenarios passing the required final validation criteria should enter the validated scenario collection.

Scenarios that fail final validation are retained with status `rejected`, together with their validation and correction history.

#### Dependency direction

`validation/` depends on:

* `core/`
* `parameter_engine/` (`ParameterMapper`)

It receives `ScenarioCorrector` and `ScenarioRepository` by injection.

`scenario_engine/` depends on `validation/`.

#### Development utilities (project root and `tools/`)

* `tools/cli_orchestrator.py` provides an interactive menu and subcommand CLI wired to `data/oasios.db` by default (with `--use-temp` support) for scenario generation, signal ingestion, read-only scenario inspection, and analysis suites.
* `calibrate_validation.py` runs reproducible seeds through the generation and validation workflow and writes a report to `reports/`.
* Its `--mock` mode uses a synthetic model and writes to `data/calibration_mock.db`.
* Its `--cold` mode unloads the model after every request, which makes seeded runs reproducible at an estimated cost of about 9 seconds per scenario (and prevents OOM issues on 16 GB RAM CPU-only machines).
* `run_experiment.py` has the same `--cold` option.


* `ablation_suite.py` provides an interactive menu and CLI runner to execute compact `--cold` signal sensitivity ablations (`--min-relevance`, `--max-signals`, `--signal-classification`) via `run_experiment.py` and print read-only SQLite provenance/depth commentary.
* `select_model.py` provides interactive CLI selection of Ollama models (with `Gemma3:4b` as primary default).
* `audit_scenarios.py` re-validates stored scenarios with the current validation rules.
* It is read-only.
* It writes nothing and calls no LLM.


* `tools/evaluate_scenario_depth.py` performs read-only evaluation of stored scenario depth and parameter fidelity (defaults to `data/calibration.db` unless passed `data/oasios.db`).
* `tools/inspect_evidence_provenance.py` inspects `parameter_set_signals` (`influence_weight`) and links `scenario_signals` for evidence runs.
* `tools/create_oasios.py`, `tools/project_inspector.py`, and `tools/project_structure_verifier.py` provide project scaffolding, inspection, and structure verification utilities.

Calibration databases under `data/` are development data and should not be committed.

### 3.16. `reports/`

Contains generated research and development reports.

The proposed `test_results.json` provides machine-readable automated test results.

This directory may also contain:

* Test reports.
* Experiment summaries.
* Performance measurements.
* Research exports.
* Comparative analysis reports.

Generated reports should remain distinguishable from manually maintained documentation.

---

## 4. Architecture Conventions

### 4.1. Separation of Responsibilities

| Subsystem | Primary Responsibility |
| --- | --- |
| `core/` | Infrastructure and application orchestration |
| `database/` | Persistence |
| `parameter_engine/` | Parameter generation, mapping, and validation |
| `scenario_engine/` | Scenario generation and construction |
| `validation/` | Scenario validation and validation workflow coordination |
| `signal_intelligence/` | Weak signal processing |
| `genetic_algorithm/` | Evolutionary operations |
| `analysis/` | Research analysis |
| `interface/` | User interaction |

Each subsystem must have clearly defined responsibilities.

Application orchestration must not duplicate infrastructure, research logic, or persistence functionality.

### 4.2. Database Access

* Application modules access persistent data through repositories.
* SQL statements remain inside the database layer.
* Database Manager provides connection and transaction management.
* Repositories implement domain-specific persistence operations.
* Multi-step persistence operations use appropriate transactions.
* Repository methods return consistent data structures.
* Database connections are managed externally through dependency injection.
* Repositories must not independently create or close shared connections.

### 4.3. LLM Access

All local LLM communication must use the centralized `OllamaClient`.

Application modules must not implement independent HTTP communication with Ollama.

LLM inference should remain separate from deterministic operations such as:

* Parameter manipulation.
* Database persistence.
* Structural validation.

### 4.4. Configuration

Application configuration must be managed through `ConfigManager`.

**Configuration precedence:**

1. Application defaults.
2. JSON configuration.
3. Environment variable overrides.
4. Explicit runtime overrides.

Individual modules should not independently load or interpret configuration files.

### 4.5. Logging

Application logging must use `LoggingManager`.

Logging configuration and handlers should be centralized.

### 4.6. Data Validation

Pydantic and JSON Schema should be used for structured data validation where appropriate.

Database constraints provide an additional layer of integrity enforcement.

Application validation and database integrity are complementary rather than interchangeable.

Structural, semantic, and consistency validation must remain distinguishable.

### 4.7. Error Handling

Infrastructure and repository errors should follow clearly defined exception conventions.

Errors should be handled at appropriate application boundaries without silently discarding failures.

Repository methods should distinguish between:

* Missing records.
* Invalid inputs.
* Database failures.

### 4.8. Testing

Each implemented module should have corresponding automated tests.

Integration tests should verify actual interactions between dependent modules.

Testing status must be recorded separately from implementation status.

A component should not be considered complete merely because its individual unit tests pass.

---

## 5. Architectural Maintenance Guidelines

When maintaining the OASIOS architecture:

1. Preserve the established directory structure unless implementation demonstrates a genuine need for change.
2. Inspect existing source code before creating replacement modules.
3. Avoid duplicated functionality and unnecessary dependencies.
4. Keep infrastructure independent of research-specific application logic.
5. Maintain consistent naming conventions.
6. Keep SQL operations inside repositories.
7. Use centralized configuration, logging, and LLM communication.
8. Preserve experiment and scenario provenance.
9. Maintain evolutionary parent-child relationships.
10. Use transactions for multi-step database operations.
11. Add automated tests for major functionality.
12. Update this document when files or directories are added, removed, or renamed.
13. Update implementation status when milestones change.
14. Preserve database relationships and referential integrity.
15. Distinguish architectural plans from implemented functionality.
16. Avoid introducing abstractions without a demonstrated requirement.
17. Maintain Python 3.10+ compatibility.
18. Keep the three primary project documents synchronized according to their defined responsibilities.

---

## 6. Current Architectural Priorities

Development priorities are aligned with the current project milestone.

### 6.1. Immediate Priority

End-to-end speculative scenario generation (`Gemma3:4b`) and signal scraping (`seed_records` and `GitHubConnector`) into SQLite have been exercised via `tools/cli_orchestrator.py` against `data/oasios.db`, alongside the Scenario Validation System (`validation/`), Signal Intelligence (`signal_intelligence/`), `EvidenceParameterGenerator` / `evidence_based` orchestration with end-to-end provenance (`parameter_engine/evidence_generator.py`, `core/execution_manager.py`, `database/repositories/scenario_repository.py`, `run_experiment.py`), and the cold-start signal ablation runner (`ablation_suite.py`).

Additionally, `genetic_algorithm/`, `parameter_engine/genetic_generator.py`, and genetic test files (`tests/test_genetic_algorithm.py`, `tests/test_genetic_execution.py`, `tests/test_genetic_pipeline.py`) have been implemented structurally.

The immediate priority is exercising `evidence_based` runs against populated signals in `data/oasios.db` to verify full `parameter_set_signals` and `scenario_signals` provenance, analyzing parameter-level sensitivity across the `seed=200` cold ablation runs, closing test coverage on scenario-level signal provenance and genetic/orchestration workflows, and expanding signal-filtering ablations across broader connector sources.

**Priority activities:**

* Running `evidence_based` experiments against ingested signals in `data/oasios.db` and verifying end-to-end provenance links.
* Comparing parameter configurations (`parameters_json`) across the four `seed=200` cold ablation cells in `data/oasios.db`.
* Adding automated unit/integration tests for:
* `ScenarioRepository.link_signals_from_parameter_set`.
* `ExecutionManager._propagate_scenario_signals`.
* Genetic algorithm and orchestrator integration.


* Aligning schema/default target arguments in `tools/evaluate_scenario_depth.py` and `tools/inspect_evidence_provenance.py`.
* Running signal-filtering ablations across expanded connector sources.

### 6.2. Next Functional Milestone

Verify end-to-end `evidence_based` scenario generation sensitivity, depth/fidelity evaluation, broader multi-source ingestion, and genetic algorithm integration.

Key activities:

1. Weak signal collection, deduplication, and persistence across connectors (`SignalIntelligenceManager` / `SignalRepository`).
2. Evidence-based parameter generation (`EvidenceParameterGenerator`) with `parameter_set_signals` provenance and filtering ablations (`--min-relevance`, `--classification`, `--max-signals`).
3. Parameter validation and mapping.
4. Local Ollama inference and scenario generation across models and seed sets.
5. Structured information extraction (`InformationExtractor` integration where needed) and scenario assembly.
6. Structural, semantic, and consistency validation, deterministic repair, and targeted correction.
7. Persistence of validated scenarios, complete provenance (`signals -> parameter_set_signals -> scenario_signals`), and experiment summaries.

### 6.3. Subsequent Development Priorities

With `EvidenceParameterGenerator`, `evidence_based` execution, end-to-end signal provenance, `ablation_suite.py`, `tools/cli_orchestrator.py`, and initial `genetic_algorithm/` + `parameter_engine/genetic_generator.py` modules implemented, remaining architectural priorities are:

1. Re-run `seed=200` cold signal ablations with aligned `SignalClassifier` parameter deltas and expand live connector verification (`HuggingFaceConnector`, `FeedConnector`).
2. Verify multi-generation Genetic Algorithm operations (`genetic_algorithm/`) and `parameter_engine/genetic_generator.py` end-to-end.
3. Implement resource monitoring (`core/resource_manager.py`).
4. Complete system integration, performance optimization, and reproducibility testing.

---

## Project Identity

**OASIOS — Exploring the possibility space of Artificial Superintelligence.**

**Architecture principle:** Maintain clear subsystem boundaries and prevent duplicated responsibilities between application services, repositories, and infrastructure.