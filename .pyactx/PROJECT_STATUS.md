# Project Status

Generated: 2026-12-03T12:46:30.806332+01:00

## Overview

- Python modules: 140
- Implemented: 123
- Partial: 3
- Scaffold: 1
- Documented only: 11
- Empty: 2
- Invalid: 0
- Unknown: 0
- Implementation ratio: 90.0%

> These classifications are based on static structure. They do not establish correctness or test coverage.

## Implementation Status by Module

### PARTIAL (3)

- `parameter_engine/parameter_generator.py`
  - Reason: Module contains both implemented and stub functions.
  - Confidence: MEDIUM
- `pyactx/reports/project_status.py`
  - Reason: Detected 2 TODO/FIXME or placeholder markers.
  - Confidence: MEDIUM
- `signal_intelligence/connectors/base.py`
  - Reason: Module contains both implemented and stub functions.
  - Confidence: MEDIUM

### SCAFFOLD (1)

- `pyactx/models.py`
  - Reason: Only structural declarations detected.
  - Confidence: MEDIUM

### DOCUMENTED (11)

- `core/__init__.py`
  - Reason: Documentation without implementation.
  - Confidence: HIGH
- `core/resource_manager.py`
  - Reason: Documentation without implementation.
  - Confidence: HIGH
- `interface/__init__.py`
  - Reason: Documentation without implementation.
  - Confidence: HIGH
- `interface/analysis_view.py`
  - Reason: Documentation without implementation.
  - Confidence: HIGH
- `interface/dashboard.py`
  - Reason: Documentation without implementation.
  - Confidence: HIGH
- `interface/evolution_view.py`
  - Reason: Documentation without implementation.
  - Confidence: HIGH
- `interface/experiment_view.py`
  - Reason: Documentation without implementation.
  - Confidence: HIGH
- `interface/scenario_view.py`
  - Reason: Documentation without implementation.
  - Confidence: HIGH
- `interface/signal_view.py`
  - Reason: Documentation without implementation.
  - Confidence: HIGH
- `tests/conftest.py`
  - Reason: Documentation without implementation.
  - Confidence: HIGH
- `tests/integration/__init__.py`
  - Reason: Documentation without implementation.
  - Confidence: HIGH

### EMPTY (2)

- `tests/__init__.py`
  - Reason: File contains zero bytes.
  - Confidence: HIGH
- `tools/__init__.py`
  - Reason: File contains zero bytes.
  - Confidence: HIGH

### IMPLEMENTED (123)

- `ablation_suite.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `analysis/__init__.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `analysis/analysis_manager.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `analysis/comparative_analysis.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `analysis/diversity_analysis.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `analysis/evidence_analysis.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `analysis/evolutionary_analysis.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `analysis/novelty_analysis.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `analysis/parameter_analysis.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `audit_scenarios.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `calibrate_validation.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `core/config_manager.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `core/execution_manager.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `core/experiment_manager.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `core/logging_manager.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `core/ollama_client.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `database/__init__.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `database/database.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `database/repositories/__init__.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `database/repositories/evolution_repository.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `database/repositories/experiment_repository.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `database/repositories/parameter_repository.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `database/repositories/scenario_repository.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `database/repositories/signal_repository.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `genetic_algorithm/__init__.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `genetic_algorithm/crossover.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `genetic_algorithm/evolution_manager.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `genetic_algorithm/fitness.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `genetic_algorithm/mutation.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `genetic_algorithm/population.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `genetic_algorithm/selection.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `main.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `parameter_engine/__init__.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `parameter_engine/evidence_generator.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `parameter_engine/genetic_generator.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `parameter_engine/parameter_mapper.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `parameter_engine/parameter_validator.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `parameter_engine/speculative_generator.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `pyactx/__init__.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `pyactx/__main__.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `pyactx/analysis/__init__.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `pyactx/analysis/classification.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `pyactx/analysis/complexity.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `pyactx/analysis/module.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `pyactx/analysis/stubs.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `pyactx/analysis/visitors.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `pyactx/cli.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `pyactx/constants.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `pyactx/deps.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `pyactx/inspector.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `pyactx/reports/__init__.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `pyactx/reports/ai_context.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `pyactx/reports/base.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `pyactx/reports/inventory.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `pyactx/scan.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `run_experiment.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `scenario_engine/__init__.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `scenario_engine/information_extractor.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `scenario_engine/narrative_generator.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `scenario_engine/provenance_manager.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `scenario_engine/scenario_assembler.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `scenario_engine/scenario_corrector.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `scenario_engine/scenario_generator.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `scenario_engine/scenario_manager.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `select_model.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `signal_intelligence/__init__.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `signal_intelligence/connectors/__init__.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `signal_intelligence/connectors/arxiv.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `signal_intelligence/connectors/feeds.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `signal_intelligence/connectors/github.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `signal_intelligence/connectors/huggingface.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `signal_intelligence/duplicate_detector.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `signal_intelligence/relevance_scorer.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `signal_intelligence/scraper.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `signal_intelligence/signal_analyzer.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `signal_intelligence/signal_classifier.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `signal_intelligence/signal_extractor.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `signal_intelligence/signal_manager.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `signal_intelligence/signal_normalizer.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `signal_intelligence/trend_detector.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/integration/test_experiment_parameter_integration.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/integration/test_full_repository_integration.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_analysis_manager.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_config_manager.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_connectors.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_database.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_diversity_and_novelty.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_evidence_analysis.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_evolution_repository.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_evolutionary_analysis.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_experiment_execution.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_experiment_repository.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_experiments.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_genetic_algorithm.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_genetic_execution.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_genetic_pipeline.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_logging_manager.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_narrative_generator.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_ollama_client.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_parameter_analysis.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_parameter_repository.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_parameters.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_scenario_repository.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_scenarios.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_seed_propagation.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_select_model.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_signal_provenance.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_signal_repository.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_signals.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_streaming.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tests/test_validation.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tools/cli_orchestrator.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tools/create_oasios.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tools/evaluate_scenario_depth.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tools/inspect_evidence_provenance.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tools/project_inspector.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `tools/project_structure_verifier.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `validation/__init__.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `validation/consistency_validator.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `validation/results.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `validation/semantic_validator.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `validation/structural_validator.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM
- `validation/validation_manager.py`
  - Reason: Executable implementation structures detected.
  - Confidence: MEDIUM

## Incomplete Classes and Methods

### `ablation_suite.py`

- **AblationCell** — SCAFFOLD

### `core/config_manager.py`

- **ConfigurationError** — SCAFFOLD

### `core/execution_manager.py`

- **ExecutionManagerError** — SCAFFOLD
- **ScenarioRunResult** — SCAFFOLD

### `core/experiment_manager.py`

- **ExperimentManagerError** — SCAFFOLD
- **ExperimentNotFoundError** — SCAFFOLD
- **InvalidExperimentStateError** — SCAFFOLD

### `core/ollama_client.py`

- **OllamaClientError** — SCAFFOLD
- **OllamaConnectionError** — SCAFFOLD
- **OllamaModelError** — SCAFFOLD
- **OllamaGenerationError** — SCAFFOLD
- **OllamaResponseError** — SCAFFOLD
- **OllamaResponse** — SCAFFOLD
- **OllamaModel** — SCAFFOLD

### `database/database.py`

- **DatabaseError** — SCAFFOLD
- **DatabaseConnectionError** — SCAFFOLD
- **DatabaseTransactionError** — SCAFFOLD

### `genetic_algorithm/crossover.py`

- **CrossoverError** — SCAFFOLD

### `genetic_algorithm/evolution_manager.py`

- **EvolutionError** — SCAFFOLD
- **GenerationSummary** — SCAFFOLD
- **EvolutionRunResult** — SCAFFOLD

### `genetic_algorithm/mutation.py`

- **MutationError** — SCAFFOLD

### `genetic_algorithm/population.py`

- **PopulationError** — SCAFFOLD

### `genetic_algorithm/selection.py`

- **SelectionError** — SCAFFOLD

### `parameter_engine/parameter_generator.py`

- **ParameterGenerationError** — SCAFFOLD
- **BaseParameterGenerator** — PARTIAL
  - `generate_parameters(self, random_seed: Optional[int]=None, **kwargs: Any -> dict[str, Any])` — PLACEHOLDER

### `parameter_engine/parameter_validator.py`

- **ParameterValidationResult** — SCAFFOLD
- **StrictModel** — SCAFFOLD
- **AICapabilityProgression** — SCAFFOLD
- **TechnologicalDevelopment** — SCAFFOLD
- **AIArchitecture** — SCAFFOLD
- **EconomicTransformation** — SCAFFOLD
- **GovernanceRegime** — SCAFFOLD
- **AlignmentAndControl** — SCAFFOLD
- **GeopoliticalCompetition** — SCAFFOLD
- **HumanAIRelationship** — SCAFFOLD
- **TechnologicalConcentration** — SCAFFOLD
- **ASIEmergence** — SCAFFOLD
- **ASIParameterConfiguration** — SCAFFOLD

### `pyactx/models.py`

- **ImportRecord** — SCAFFOLD
- **IssueRecord** — SCAFFOLD
- **FunctionInfo** — SCAFFOLD
- **ClassInfo** — SCAFFOLD

### `scenario_engine/narrative_generator.py`

- **NarrativeGenerationError** — SCAFFOLD

### `scenario_engine/scenario_corrector.py`

- **ScenarioCorrectionError** — SCAFFOLD

### `signal_intelligence/connectors/base.py`

- **ConnectorError** — SCAFFOLD
- **BaseConnector** — PARTIAL
  - `fetch_items(self, query: Optional[str]=None, max_items: Optional[int]=None -> list[RawCollectedItem])` — PLACEHOLDER

### `signal_intelligence/duplicate_detector.py`

- **DuplicateMatch** — SCAFFOLD

### `signal_intelligence/relevance_scorer.py`

- **RelevanceAssessment** — SCAFFOLD

### `signal_intelligence/scraper.py`

- **ScraperError** — SCAFFOLD

### `signal_intelligence/signal_classifier.py`

- **ClassificationResult** — SCAFFOLD

### `signal_intelligence/signal_extractor.py`

- **SignalExtractionError** — SCAFFOLD

### `signal_intelligence/signal_normalizer.py`

- **SignalNormalizationError** — SCAFFOLD

### `tools/project_inspector.py`

- **ImportRecord** — SCAFFOLD
- **IssueRecord** — SCAFFOLD

### `validation/results.py`

- **ValidationConfigurationError** — SCAFFOLD

## TODO and Placeholder Markers

### `pyactx/reports/project_status.py`

- Line 143: # Placeholder and TODO markers.
- Line 143: # Placeholder and TODO markers.

## Dependency Overview

- Internal dependencies: 475
- Circular dependencies: 1

### Circular Dependencies

- pyactx/__init__.py → pyactx/__main__.py → pyactx/cli.py → pyactx/inspector.py

## Analysis Issues

Total issues: 0

No analysis issues detected.

## Recent Changes

- Added: 1
- Modified: 0
- Removed: 0
- Unverified: 2

### Added Files

- `tools/cli_orchestrator.py`

## Interpretation

- IMPLEMENTED means executable implementation structures were detected; it does not mean functionality is verified.
- PARTIAL indicates a mixture of implementation and placeholder structures.
- SCAFFOLD indicates structural declarations without substantial implementation.
- DOCUMENTED indicates documentation without detected implementation.
- EMPTY indicates an empty source file.
- INVALID indicates a syntax error.
- UNKNOWN indicates that classification was not possible.
