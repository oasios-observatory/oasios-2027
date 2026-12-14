# OASIOS Observatory

## Open Artificial Superintelligence Ontologies and Scenarios Observatory

**A modular, experiment-driven research platform for exploring possible futures of Artificial Superintelligence (ASI).**

OASIOS explores alternative ASI futures through speculative generation, evidence-informed scenario construction, and evolutionary computation. It combines locally hosted Large Language Models (LLMs), structured parameter generation, weak signal intelligence, scenario validation, and reproducible experimentation.

The platform is designed to investigate the possibility space of ASI development rather than predict future events.

**Exploration, not forecasting:** OASIOS is an exploratory research instrument for mapping ASI possibility spaces, tracking evidence provenance, and evaluating short-horizon empirical indicators. It does not predict when or whether ASI will arrive, and scenario counts are never probabilities.

## Quick Start (Install & Run)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
python main.py health --check-ollama
python main.py dashboard
```

For full setup details (Ollama, `Gemma3:4b`, and CLI options), see [`docs/installation.md`](docs/installation.md) and [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md).

## Current Features & Status (v0.3.0)

| Component | Status | Notes |
| --- | --- | --- |
| Speculative, Evidence-Based & Genetic Generation | **Built** | Local Ollama (`Gemma3:4b`), 3-layer validation, provenance tracking |
| Signal Intelligence & Source Governance | **Built** | 15-category taxonomy, corroboration clustering, 32-source registry (`29` need `terms_url`) |
| 23-Page Streamlit UI & 28 CLI Commands | **Built** | Setup Checklist, Multi-ASI, Time-Series Workbench, Help & Docs, safeguards |
| Monitoring, Snapshots, Indicators, Trends & Signposts | **Built** | Statistical adequacy/MDC, coverage-adjusted trends, alignment counts |
| Claims, Backtesting, Elicitation, Simulation, Stress Test | **Built** | Pre-registered plans, Brier scoring, dry-run/persisted runs |
| PDF Reports & Rule-Based Findings Engine | **Built** | `monitoring`, `study`, and `full` types; `24` metrics defined in `config/metrics.yaml` (`0` TODOs; rendered in Appendix A) |
| Consistency Matrix v2 & Multi-ASI Composition | **In progress** | Schema `2.0` + `compose` CLI built; `499 / 607` unique matrix pairs remain `unrated` |
| Scheduled Live Collection & Claim Scoring on Local DB | **Planned / Pending data** | `0` scheduled collection runs, `0` claims, and `0` evaluated signposts on `data/oasios.db` |

---

# 1\. Project Overview

OASIOS is an experimental research platform designed to generate, investigate, and compare alternative future scenarios involving Artificial Superintelligence.

The system uses locally hosted LLMs to construct structured scenario narratives from parameter configurations produced through three complementary approaches:

1. **Speculative Generation** — explores possible futures through randomized parameter sampling.
2. **Evidence-Based Generation** — incorporates weak signals, emerging trends, and information collected from external sources.
3. **Genetic Generation** — applies evolutionary algorithms to explore and evolve structured parameter configurations.

All generation approaches are designed to use a common downstream scenario-generation and validation architecture.

Generated scenarios undergo structural, semantic, and consistency validation. Validation results, correction history, experiment configurations, and relevant evidence provenance are retained for subsequent investigation.

OASIOS integrates:

- Local LLM inference through Ollama.
- Structured parameter generation and validation.
- Automated scenario generation and assembly.
- Weak signal collection and processing.
- Evidence-to-scenario provenance tracking.
- Evolutionary computation and population persistence.
- Experiment management and reproducibility.
- SQLite-based research data storage.

OASIOS is intended as an exploratory research environment rather than a forecasting system. Generated scenarios represent investigated possibilities, not predictions or verified descriptions of future developments.

---

# 2\. Research Objectives

The primary research objectives are:

- Explore alternative trajectories of Artificial Superintelligence development.
- Investigate how different initial conditions influence possible futures.
- Compare speculative and evidence-informed scenario generation.
- Apply evolutionary computation to the exploration of future parameter configurations.
- Investigate scenario diversity, novelty, and convergence.
- Identify recurring patterns and critical uncertainties.
- Examine relationships between weak signals and generated scenarios.
- Investigate technological, economic, political, and societal transformations.
- Support reproducible scenario-generation experiments.
- Explore alternative pathways toward artificial superintelligence.

## Core Research Questions

OASIOS supports investigations into questions such as:

- How do randomized and evidence-informed parameters influence generated scenarios?
- Do evidence-based scenarios differ systematically from speculative scenarios?
- How do weak signals influence generated parameter configurations?
- Can evolutionary algorithms discover interesting combinations of future-development parameters?
- How does evolutionary selection influence population diversity?
- Which parameter combinations produce substantially different outcomes?
- Which technological, economic, and geopolitical factors recur across generated futures?
- How do different local language models influence scenario depth and parameter fidelity?

The research methodology distinguishes between model-generated speculation, evidence-supported interpretations, statistical observations, and researcher-defined assumptions.

---

# 3\. Generation Methodology

OASIOS supports three complementary parameter-generation approaches.

## 3.1. Speculative Generation

Speculative generation explores possible futures through randomized parameter sampling.

Parameters describe relevant dimensions of ASI development, including:

- AI capability progression.
- Technological development.
- AI architecture.
- Economic transformation.
- Governance structures.
- Alignment and control.
- Geopolitical competition.
- Human-AI relationships.
- Technological concentration.
- ASI emergence.

Parameter values are generated using predefined distributions, constraints, and validation rules.

Random seeds and generated configurations are retained to support reproducibility.

The objective is to explore a broad possibility space without requiring every scenario to be directly supported by current evidence.

**Implementation status:** Implemented and tested. The initial speculative generation milestone was completed on 25 November 2026.

## 3.2. Evidence-Based Generation

Evidence-based generation incorporates external information into parameter generation.

The Signal Intelligence subsystem collects and processes weak signals associated with technological, economic, political, and societal developments.

The processing pipeline includes:

1. External information collection.
2. Signal extraction.
3. Signal normalization.
4. Duplicate detection.
5. Signal classification.
6. Relevance scoring.
7. Signal analysis.
8. Trend identification.
9. Evidence-informed parameter generation.

External information connectors currently include:

- arXiv.
- GitHub.
- Hugging Face.
- RSS, Atom, and HTML feeds.

The evidence-based generation process preserves references to the signals influencing parameter configurations and generated scenarios.

### Evidence Provenance

OASIOS maintains two explicit relationships:

- `parameter_set_signals` — connects parameter configurations to influencing signals.
- `scenario_signals` — connects generated scenarios to their originating evidence.

The provenance chain is:

text

```text
EXTERNAL SOURCES
       |
       v
    SIGNALS
       |
       v
SIGNAL PROCESSING
       |
       v
EVIDENCE-BASED PARAMETER GENERATION
       |
       v
PARAMETER SETS
       |
       v
parameter_set_signals
       |
       v
SCENARIO GENERATION
       |
       v
    SCENARIOS
       |
       v
scenario_signals
```

This allows researchers to investigate relationships between observed developments, generated parameter configurations, and resulting future scenarios.

**Implementation status:** Signal Intelligence, external connectors, evidence-based parameter generation, and provenance propagation have been implemented and exercised through automated tests and local LLM experiments.

Further provenance test coverage and signal-filtering sensitivity investigations remain active development priorities.

## 3.3. Genetic Generation

Genetic generation applies evolutionary computation to structured parameter configurations.

The intended evolutionary process consists of:

1. Population initialization.
2. Fitness evaluation.
3. Parent selection.
4. Crossover.
5. Mutation.
6. Parameter validation.
7. Formation of the next generation.

Potential fitness dimensions include:

- Novelty.
- Diversity.
- Internal consistency.
- Plausibility.
- Strategic significance.
- Exploration of underrepresented parameter combinations.

Genetic operations primarily manipulate structured parameter configurations rather than narrative text.

This separates evolutionary computation from computationally expensive LLM inference.

### Genetic Architecture

The Genetic Algorithm subsystem contains:

| Module                 | Responsibility                           |
|------------------------|------------------------------------------|
| `population.py`        | Population initialization and management |
| `fitness.py`           | Fitness evaluation                       |
| `selection.py`         | Parent selection                         |
| `crossover.py`         | Parameter recombination                  |
| `mutation.py`          | Parameter mutation                       |
| `evolution_manager.py` | Evolutionary workflow coordination       |

The `GeneticParameterGenerator` integrates genetic parameter generation into the common parameter-generation architecture.

Evolutionary persistence is managed separately through `EvolutionRepository`.

This repository stores generations, individuals, fitness evaluations, rankings, and parent-child relationships.

**Implementation status:** Genetic Algorithm modules, `GeneticParameterGenerator`, EvolutionRepository, and associated tests are present. End-to-end integration into experiment execution and runtime verification remain development priorities.

---

# 4\. Scenario Generation Architecture

All three parameter-generation approaches are designed to share a common downstream scenario-generation pipeline.

## 4.1. Generation Workflow

text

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
              +-------+-------+
              |               |
             PASS            FAIL
              |               |
              v               v
        FINAL STORAGE    SCENARIO CORRECTOR
                              |
                              v
                         REVALIDATION
                              |
                              v
                       FINAL VALIDATION
                              |
                              v
                       ACCEPT / REJECT
```

## 4.2. Pipeline Components

| Component             | Responsibility                                   |
|-----------------------|--------------------------------------------------|
| ExperimentManager     | Experiment lifecycle management                  |
| ExecutionManager      | Generation workflow orchestration                |
| Parameter Generator   | Produces structured parameter configurations     |
| Parameter Validator   | Validates parameter configurations               |
| Parameter Mapper      | Converts parameters into scenario specifications |
| Scenario Generator    | Coordinates scenario-generation operations       |
| Narrative Generator   | Generates narrative content through Ollama       |
| Information Extractor | Extracts structured information                  |
| Scenario Assembler    | Combines narrative and structured information    |
| Validation Manager    | Coordinates scenario validation                  |
| Structural Validator  | Checks structural requirements                   |
| Semantic Validator    | Evaluates semantic requirements                  |
| Consistency Validator | Evaluates internal consistency                   |
| Scenario Corrector    | Performs targeted corrections                    |
| Scenario Repository   | Persists scenarios and associated metadata       |

## 4.3. Scenario Validation

OASIOS implements a dedicated validation subsystem.

Validation is divided into three complementary areas.

**Structural validation**

Evaluates whether scenario data conforms to the expected schema and structural requirements.

**Semantic validation**

Evaluates semantic requirements using deterministic validation rules.

The current implementation includes detection of prompt echo and parameter assignments appearing incorrectly in narrative content.

LLM-assisted semantic assessment is not currently implemented as a separate validation capability.

**Consistency validation**

Evaluates relationships and compatibility between scenario elements, including contradictions and incompatible assumptions.

### Correction and Revalidation

When validation identifies problems, the system can initiate targeted correction.

The correction workflow includes:

1. Validation failure identification.
2. Deterministic repair of parameter-derived fields.
3. Targeted LLM correction when appropriate.
4. Revalidation.
5. Final acceptance or rejection.
6. Persistence of validation and correction history.

Correction attempts are limited.

Corrected scenarios must undergo validation again before acceptance.

Scenarios failing final validation are retained with rejected status and their associated validation history.

**Implementation status:** The Scenario Validation System, deterministic repair, targeted correction, revalidation, and validation history persistence have been implemented and exercised through automated testing and local model runs.

---

# 5\. Signal Intelligence

Signal Intelligence operates as an independent subsystem.

Its purpose is to collect, normalize, classify, and analyze external information that may influence evidence-based parameter generation.

## Signal Processing Pipeline

text

```text
          EXTERNAL SOURCES
                 |
                 v
        SOURCE CONNECTORS
                 |
                 v
         SIGNAL EXTRACTION
                 |
                 v
        SIGNAL NORMALIZATION
                 |
                 v
        DUPLICATE DETECTION
                 |
                 v
        SIGNAL CLASSIFICATION
                 |
                 v
         RELEVANCE SCORING
                 |
                 v
          SIGNAL ANALYSIS
                 |
                 v
        TREND IDENTIFICATION
                 |
                 v
          SIGNAL STORAGE
                 |
                 v
        PARAMETER GENERATION
```

## Signal Intelligence Components

| Component          | Responsibility                                              |
|--------------------|-------------------------------------------------------------|
| Scraper            | External information collection and connector orchestration |
| Signal Extractor   | Signal extraction                                           |
| Signal Normalizer  | Signal normalization                                        |
| Duplicate Detector | Duplicate and near-duplicate detection                      |
| Signal Classifier  | Signal classification                                       |
| Relevance Scorer   | Relevance assessment                                        |
| Signal Analyzer    | Signal analysis                                             |
| Trend Detector     | Trend identification                                        |
| Signal Manager     | Processing workflow coordination                            |
| Connectors         | External source integration                                 |

External connectors include arXiv, GitHub, Hugging Face, and feed-based sources.

Connectors support bounded collection, explicit timeouts, and source-specific request handling.

Repository-level SHA-256 duplicate detection and intelligence-level near-duplicate detection serve different purposes.

## Analytical Concepts

OASIOS distinguishes between:

- **Signal:** An individual observation or development.
- **Trend:** A recurring pattern identified across multiple signals.
- **Driver:** A broader force influencing future developments.
- **Uncertainty:** An unresolved variable that may significantly influence future outcomes.

Collected signals are stored independently of generated scenarios, allowing them to be reused across experiments.

---

# 6\. Experiment Management and Reproducibility

Experiment management is a central architectural component of OASIOS.

The platform separates experiment lifecycle management from the execution of individual generation workflows.

### ExperimentManager

Responsible for:

- Experiment lifecycle.
- Experiment state and transitions.
- Workflow coordination.
- Execution management integration.

### ExecutionManager

Responsible for the execution sequence of individual scenarios, including:

- Parameter generation.
- Parameter validation.
- Parameter persistence.
- Scenario generation.
- Scenario validation.
- Scenario persistence.
- Evidence provenance propagation.

The command-line interface is provided through `run_experiment.py`.

Supported generation methods:

bash

```bash
python run_experiment.py --method speculative
```

bash

```bash
python run_experiment.py --method evidence_based
```

Evidence-based execution also supports signal filtering options.

The implementation includes:

- `--min-relevance`
- `--classification`
- `--max-signals`

Additional execution options include seeded runs and cold model execution.

Consult the command-line help for available arguments:

bash

```bash
python run_experiment.py --help
```

## Reproducibility Metadata

Experiments and generated scenarios retain relevant information, including:

- Experiment ID.
- Parameter Set ID.
- Generation Method.
- Random Seed.
- Model Name and Version.
- Model Runtime Configuration.
- Prompt Version.
- Schema Version.
- Parent Scenario IDs, where applicable.
- Influencing Signals, where applicable.
- Validation Results.
- Correction History.
- Execution Metadata.

This supports investigation and comparison across experiments, generation methods, and model configurations.

---

# 7\. Database and Data Management

OASIOS uses SQLite for persistent storage and JSON for structured data interchange.

The database currently defines nine principal tables:

| Table                      | Purpose                                       |
|----------------------------|-----------------------------------------------|
| `experiments`              | Experiment definitions and execution metadata |
| `parameter_sets`           | Generated parameter configurations            |
| `signals`                  | Collected weak signals                        |
| `parameter_set_signals`    | Parameter-to-signal relationships             |
| `scenarios`                | Generated scenario records                    |
| `scenario_signals`         | Scenario-to-signal relationships              |
| `validation_results`       | Validation and correction history             |
| `evolutionary_generations` | Evolutionary generation records               |
| `evolutionary_individuals` | Evolutionary population members               |

## Database Architecture

Database operations are organized around five repositories.

| Repository           | Responsibility                                     |
|----------------------|----------------------------------------------------|
| ExperimentRepository | Experiment persistence                             |
| ParameterRepository  | Parameter configuration persistence                |
| ScenarioRepository   | Scenario and validation persistence                |
| SignalRepository     | Signal persistence                                 |
| EvolutionRepository  | Evolutionary generation and individual persistence |

The Database Manager provides:

- Connection management.
- Transaction management.
- Database initialization.
- Foreign key enforcement.
- Query execution.
- Database integrity checks.
- Error handling.

Repositories encapsulate domain-specific SQL operations.

Application modules access persistent data through repositories rather than implementing independent database queries.

Detailed table definitions, relationships, constraints, and indexes are documented in:

`docs/data_model.md`

---

# 8\. Analysis and Visualization

The Analysis subsystem is intended to provide tools for investigating generated scenarios and experimental results.

Planned analytical capabilities include:

### Comparative Analysis

Compares scenarios generated through different methods, parameter combinations, models, and experimental configurations.

### Evolutionary Analysis

Investigates population development, fitness distributions, parameter changes, and evolutionary lineage.

### Evidence Analysis

Examines relationships between collected signals, identified trends, parameter configurations, and generated scenarios.

### Diversity Analysis

Investigates population diversity, parameter distributions, and scenario similarity.

### Novelty Analysis

Evaluates how generated scenarios differ from previously stored scenarios.

### Parameter Analysis

Investigates parameter distributions, correlations, and combinations.

## Visualization

The planned Streamlit interface will support:

- Experiment exploration.
- Scenario inspection.
- Parameter distribution visualization.
- Scenario comparison.
- Signal and trend exploration.
- Evidence provenance inspection.
- Evolutionary population exploration.
- Analytical result visualization.

**Implementation status:** Analysis functionality and the Streamlit interface remain development priorities.

---

# 9\. Technical Stack

| Component              | Technology                  |
|------------------------|-----------------------------|
| Programming Language   | Python 3.10+                |
| Local LLM Runtime      | Ollama                      |
| Language Models        | Lightweight local models    |
| Database               | SQLite                      |
| Data Interchange       | JSON                        |
| Data Validation        | Pydantic / JSON Schema      |
| Genetic Algorithms     | Custom Python / DEAP        |
| HTTP Requests          | Requests / Python urllib    |
| Web Scraping and Feeds | BeautifulSoup / ElementTree |
| Data Processing        | Pandas / NumPy              |
| Visualization          | Plotly                      |
| User Interface         | Streamlit                   |
| Testing                | Pytest                      |

## Hardware Requirements

Target development environment:

- CPU: Intel Core i7 or equivalent.
- RAM: 16 GB.
- GPU: Not required.
- Operating System: Windows or Linux.
- Python: 3.10 or newer.
- Local LLM Runtime: Ollama.

## Performance Considerations

OASIOS is designed to operate on consumer-grade hardware.

To accommodate CPU-only execution and limited memory:

- Use lightweight quantized models.
- Execute LLM requests sequentially.
- Avoid loading multiple large models simultaneously.
- Limit unnecessary narrative generation.
- Use deterministic Python operations whenever possible.
- Cache intermediate results.
- Use seeded experiments.
- Implement experiment recovery.
- Monitor inference latency and memory consumption.

Ollama operates as an independent local service accessed through HTTP.

Actual performance depends on CPU generation, model size, quantization, and context length.

---

# 10\. Project Architecture

OASIOS follows a modular architecture that separates infrastructure, research logic, persistence, validation, analysis, and user interaction.

## Main Subsystems

text

```text
OASIOS/
│
├── analysis/
│
├── config/
│   └── schemas/
│
├── core/
│
├── data/
│   ├── backups/
│   ├── exports/
│   ├── processed/
│   └── raw/
│
├── database/
│   ├── migrations/
│   └── repositories/
│
├── docs/
│
├── genetic_algorithm/
│
├── interface/
│
├── logs/
│
├── parameter_engine/
│
├── prompts/
│
├── reports/
│
├── scenario_engine/
│
├── signal_intelligence/
│   └── connectors/
│
├── tests/
│   └── integration/
│
├── tools/
│
├── validation/
│
├── main.py
├── run_experiment.py
├── select_model.py
├── pyproject.toml
├── requirements.txt
├── README.md
├── .env.example
└── .gitignore
```

This represents the agreed architectural organization, not a verified inventory of every file currently present.

Some directories and components are planned or partially implemented.

For detailed directory organization and module responsibilities, consult:

`OASIOS_PROJECT_STRUCTURE.md`

---

# 11\. Installation and Setup

## Prerequisites

Install:

1. Python 3.10 or newer.
2. Ollama.
3. Git (optional).

### Step 1: Clone the Repository

bash

```bash
git clone <repository-url>
cd OASIOS
```

### Step 2: Create a Virtual Environment

**Windows**

bash

```bash
python -m venv .venv
.venv\Scripts\activate
```

**Linux**

bash

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### Step 3: Install Dependencies

bash

```bash
pip install -r requirements.txt
```

### Step 4: Configure Environment

Copy `.env.example` to `.env` and adjust settings if necessary.

Example configuration:

env

```env
OLLAMA_HOST=http://localhost:11434
DATABASE_PATH=data/oasios.db
LOG_LEVEL=INFO
```

### Step 5: Install a Local Language Model

For example:

bash

```bash
ollama pull Gemma3:4b
```

Other compatible local models can be configured through the model configuration files.

### Step 6: Verify Ollama

Check available models:

bash

```bash
ollama list
```

Ensure the Ollama service is running.

### Step 7: Initialize OASIOS

bash

```bash
python main.py
```

### Step 8: Execute an Experiment

Speculative generation:

bash

```bash
python run_experiment.py --method speculative
```

Evidence-based generation:

bash

```bash
python run_experiment.py --method evidence_based
```

Consult the command-line help for additional experiment options.

bash

```bash
python run_experiment.py --help
```

---

# 12\. Testing

OASIOS uses Pytest for automated testing.

Testing is organized around infrastructure, repositories, application components, and integration workflows.

## Testing Areas

| Area | Coverage |
| --- | --- |
| Configuration | Configuration loading and overrides |
| Logging | Centralized logging |
| Ollama | Local model communication |
| Database | Connections, transactions, and integrity |
| Repositories | Domain-specific persistence operations |
| Parameters | Generation, mapping, and validation |
| Scenarios | Narrative generation and assembly |
| Validation | Structural, semantic, and consistency checks |
| Signal Intelligence | Signal processing and connectors |
| Experiments | Experiment lifecycle and execution |
| Genetic Algorithm | Evolutionary operations |
| Integration | Cross-component and repository interactions |

Run the automated test suite:

bash

```bash
pytest
```

For more detailed output:

bash

```bash
pytest -v
```

For coverage reporting, if pytest-cov is installed:

bash

```bash
pytest --cov=.
```

## Verification History

The initial speculative generation milestone was closed on 25 November 2026, with 600 automated tests passing at that milestone.

As reported by the maintainer on 2026-12-14, `pytest -q -n 4 -p no:cacheprovider tests` passed with `1034 passed, 1 skipped in 1389.86s` (the 1 skip is the opt-in live-network test).

Subsequent verification included:

- Signal Intelligence and evidence-based parameter generation.
- All five database repositories.
- Cross-repository integration.
- Experiment execution.
- Local Ollama inference.
- Evidence provenance propagation.
- Initial comparative experiments.

Real-model experimentation has included:

- `qwen2.5:3b` — 48 generated scenarios.
- `Gemma3:4b` — 7 scenarios across provenance and comparative experiments.

These results represent historical development experiments, not a guarantee of current test-suite status or model performance.

The authoritative implementation and verification status is maintained in:

`docs/OASIOS_IMPLEMENTATION_STATUS.md`

---

# 13\. Development Roadmap

OASIOS follows incremental development, with emphasis on reproducibility and verified integration.

| Phase | Development Objective | Status |
| --- | --- | --- |
| 1 | Core infrastructure and configuration | Implemented |
| 2 | Database schema and repositories | Implemented |
| 3 | Experiment management | Implemented |
| 4 | Speculative parameter generation | Implemented |
| 5 | Scenario generation and assembly | Implemented |
| 6 | Scenario validation and correction | Implemented |
| 7 | Signal Intelligence and external connectors | Implemented |
| 8 | Evidence-based parameter generation | Implemented |
| 9 | End-to-end evidence provenance | Implemented; additional test coverage needed |
| 10 | Genetic Algorithm implementation | Structurally implemented |
| 11 | Genetic experiment integration | In progress |
| 12 | Comparative and statistical analysis | Planned |
| 13 | Streamlit interface | Planned |
| 14 | Resource monitoring | Planned |
| 15 | System integration and optimization | Ongoing |

## Current Development Priorities

The immediate priorities are:

1. Expand automated tests for `scenario_signals` provenance propagation.
2. Investigate scenario depth and parameter fidelity.
3. Evaluate evidence-based generation sensitivity.
4. Conduct signal-filtering ablation experiments.
5. Expand multi-source signal ingestion investigations.
6. Integrate and verify Genetic Algorithm execution within experiment orchestration.
7. Expand comparative and statistical analysis.

The next functional milestone is to establish verified end-to-end evidence-based experimentation, comprehensive provenance testing, and integrated genetic generation.

---

# 14\. Design Principles

## Modularity

Each subsystem has a clearly defined responsibility and communicates through standardized interfaces.

## Reproducibility

Experiments, parameter configurations, prompts, models, and generated scenarios retain sufficient metadata to support repeatable investigations.

## Traceability

Generated scenarios can be traced to their originating parameters, evidence, experiments, and evolutionary history.

## Resource Efficiency

The system prioritizes local execution, lightweight models, deterministic computation, and controlled LLM usage.

## Extensibility

New generation methods, analytical techniques, models, and data sources can be incorporated without redesigning the entire system.

## Separation of Concerns

Parameter generation, scenario construction, validation, persistence, and analysis remain distinct operations.

## Validation First

Invalid scenarios must not enter the validated scenario collection.

## Persistence Abstraction

Application modules access persistent data through repositories rather than implementing independent database operations.

## Incremental Verification

Implementation, testing, integration, and external verification are treated as distinct development milestones.

---

# 15\. Project Documentation

All project documentation lives in `docs/`:

- [`docs/API.md`](docs/API.md)
- [`docs/AUDIT_REPORT.md`](docs/AUDIT_REPORT.md)
- [`docs/CALIBRATION_METHOD.md`](docs/CALIBRATION_METHOD.md)
- [`docs/CLAIMS_PROTOCOL.md`](docs/CLAIMS_PROTOCOL.md)
- [`docs/COMPOSITION.md`](docs/COMPOSITION.md)
- [`docs/COMPOSITION_RULES.md`](docs/COMPOSITION_RULES.md)
- [`docs/CONNECTOR_TERMS_CHECKLIST.md`](docs/CONNECTOR_TERMS_CHECKLIST.md)
- [`docs/ELICITATION_PROTOCOL.md`](docs/ELICITATION_PROTOCOL.md)
- [`docs/GLOSSARY.md`](docs/GLOSSARY.md)
- [`docs/HYPOTHESES.md`](docs/HYPOTHESES.md)
- [`docs/INDICATORS.md`](docs/INDICATORS.md)
- [`docs/MULTI_ASI_PROTOCOL.md`](docs/MULTI_ASI_PROTOCOL.md)
- [`docs/OASIOS_CODING_GUIDELINES.md`](docs/OASIOS_CODING_GUIDELINES.md)
- [`docs/OASIOS_IMPLEMENTATION_STATUS.md`](docs/OASIOS_IMPLEMENTATION_STATUS.md)
- [`docs/OASIOS_PROJECT_CONTEXT.md`](docs/OASIOS_PROJECT_CONTEXT.md)
- [`docs/OASIOS_PROJECT_STRUCTURE.md`](docs/OASIOS_PROJECT_STRUCTURE.md)
- [`docs/REPRODUCING.md`](docs/REPRODUCING.md)
- [`docs/SIMULATION_ASSUMPTIONS.md`](docs/SIMULATION_ASSUMPTIONS.md)
- [`docs/STEP19_PROTOCOL.md`](docs/STEP19_PROTOCOL.md)
- [`docs/TIMESERIES_GUIDE.md`](docs/TIMESERIES_GUIDE.md)
- [`docs/TRENDS_METHOD.md`](docs/TRENDS_METHOD.md)
- [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md)
- [`docs/experiments.md`](docs/experiments.md)
- [`docs/installation.md`](docs/installation.md)
- [`docs/methodology.md`](docs/methodology.md)
- [`docs/scheduling.md`](docs/scheduling.md)

---

# 16\. Project Status

**Project Version:** `0.3.0` | **Applies To:** `0.3.x` | **Last Reviewed:** `2026-12-14`  
**Project Type:** Experimental Research Platform (Exploration, Not Forecasting)  
**Database Migrations:** `25` (`database/migrations/001`–`025`) | **UI Pages:** `23` | **CLI Commands:** `28`

See [`docs/OASIOS_IMPLEMENTATION_STATUS.md`](docs/OASIOS_IMPLEMENTATION_STATUS.md) and [`docs/AUDIT_REPORT.md`](docs/AUDIT_REPORT.md) for current inventory, known gaps, and verification status.

---

# 17\. License

**License note:** No `LICENSE` file currently exists in the repository root. Contact the repository author before redistributing or reusing code outside local research.

---

**OASIOS — Exploring the possibility space of Artificial Superintelligence (exploration, not forecasting).**
