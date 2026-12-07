# OASIOS Glossary

Terms used across the OASIOS project, grouped by topic. Where a term has a specific meaning in this project that differs from everyday or academic usage, the project meaning is given.

---

## Core concepts

**ASI (Artificial Superintelligence)**
A hypothetical AI system whose general cognitive performance greatly exceeds that of humans across most domains. OASIOS explores possible futures involving ASI. It does not assert that ASI will or won't arrive.

**Scenario**
A structured description of one possible future, made of a parameter set and a narrative, plus validation results and provenance. A scenario is a possibility, not a prediction.

**Possibility space**
The set of futures that can be described by combining the project's parameters. OASIOS investigates its shape (coverage, clusters, gaps), not which point in it is most likely.

**Exploration vs forecasting**
OASIOS explores *what could happen*. A forecast states *what will probably happen* and can be scored against outcomes. OASIOS has no probabilities and no outcome scoring.

**Weak signal**
An early, small or ambiguous piece of evidence that may point to a significant future change, such as a new paper, repository, benchmark result or policy announcement. A single weak signal proves little. Patterns of them are what matter.

**Foresight**
The structured study of possible futures to inform decisions today. Related methods include scenario planning, horizon scanning and Delphi studies.

**Critical uncertainty**
A factor that would strongly shape outcomes but whose direction is unknown, for example how fast capabilities progress or how governance develops.

---

## Parameters and generation

**Parameter set**
The structured configuration from which a scenario is built. It follows the parameter schema and covers areas such as AI capability progression, architecture, economic transformation, governance regime, alignment and control, geopolitical competition, human-AI relationship, technological concentration and ASI emergence.

**Parameter schema**
The JSON schema (`config/schemas/parameter_schema.json`) that defines valid fields, types and bounds for a parameter set.

**Takeoff speed**
How quickly AI capabilities grow around the point of ASI emergence, for example slow, moderate or fast. It is an ordered categorical field.

**Speculative generation**
Generating parameter sets by randomized sampling across the allowed space, without external evidence. It maps the space broadly.

**Evidence-based generation**
Generating parameter sets whose values are shifted by collected weak signals, through the influence model.

**Genetic generation**
Generating parameter sets with an evolutionary algorithm that selects, recombines and mutates a population of candidates.

**Seed**
The number that fixes a run's random choices. In OASIOS each scenario uses `base_seed + index`, so a run can be repeated.

**Consistency invariants**
Rules applied after generation that reject or repair impossible combinations of parameter values.

---

## Evidence and signals

**Signal**
A normalized record from an external source (arXiv, GitHub, Hugging Face or an RSS/Atom feed), stored with a classification, a relevance score and metadata.

**Connector**
A module that collects signals from one source and converts them to the common signal format.

**Classification**
The category assigned to a signal, such as capability, alignment and safety, governance or infrastructure. Classification decides which parameters a signal can influence.

**Relevance score**
A number estimating how relevant a signal is to OASIOS topics. Experiments can filter on a minimum value (`--min-relevance`).

**Influence weight**
How strongly a signal affected a parameter set. Weights are stored in provenance links.

**Evidence influence model**
The declared, versioned mapping from signal classifications to parameter shifts, including optional categorical overrides. It encodes assumptions and is not learned from data. It is configured under `evidence_influence` in `config/settings.json`.

**Categorical override**
A rule in the influence model that replaces a categorical parameter value when one signal domain dominates, for example setting a governance regime. It can be switched off.

**Strength**
A setting that scales the size of the influence model's parameter shifts.

**Duplicate detection**
Finding repeated or near-identical signals (by hash and similarity) so one event is not counted several times.

**Trend detection**
Identifying topics whose signal volume is rising over time.

**Ablation**
An experiment that removes or disables one component, such as a signal filter or the influence model, to measure its effect. A run with the influence model off is a baseline ablation.

---

## Genetic algorithm

**Individual**
One candidate parameter set within a population.

**Population**
The set of individuals in one generation.

**Generation**
One cycle of evaluation, selection, crossover and mutation.

**Fitness**
The overall score used to select individuals. It combines novelty, diversity, consistency, plausibility and strategic significance.

**Novelty**
How different an individual is from others, measured against the current population and, where available, an archive of earlier generations.

**Diversity**
How spread out the population is, measured as the mean pairwise distance between individuals.

**Gower distance**
A distance measure that handles mixed numeric and categorical fields. Numeric fields are scaled to [0, 1] and categorical fields count as a match or mismatch.

**Plausibility**
A heuristic score for how internally coherent a parameter set is. It reflects hand-coded assumptions, not empirical likelihood.

**Strategic significance**
A heuristic score for how consequential a parameter set is for the questions OASIOS studies.

**Selection, crossover, mutation**
The three genetic operators. *Selection* chooses parents (tournament selection and elitism are used), *crossover* combines two parents, and *mutation* randomly changes values.

**Elitism**
Copying the best individuals unchanged into the next generation.

**Lineage**
The record of which individuals were parents of which, tracked by individual ID.

**Archive**
A store of past individuals used to measure novelty against history instead of only the current population.

---

## Scenario engine

**Information extraction**
An LLM step that pulls structured insights from signal text before narrative generation.

**Narrative generation**
The LLM step that writes the scenario's story from its parameter set (and linked evidence).

**Assembly**
Combining parameters, narrative, insights and metadata into the final scenario record.

**Correction**
Repairing a scenario that fails validation. It starts with deterministic fixes, then applies limited LLM correction.

**Prompt template**
A versioned text file in `prompts/` that defines the instructions sent to the model for one task.

**Untrusted signal data**
Scraped text from external sources. It is sanitized, wrapped in delimiters and treated by the model as passive data, never as instructions.

**Prompt injection**
An attack where text in the input tries to override the model's instructions. Signal text is a possible carrier, so it is sanitized.

---

## Validation

**Structural validation**
Checks that a scenario has the required fields, types and ranges according to the schema.

**Semantic validation**
Checks that a narrative matches its parameters and is meaningful. Part of this uses an LLM.

**Consistency validation**
Checks for contradictions within and across fields.

**Well-formed**
The sense in which OASIOS scenarios are "valid": they pass structural, semantic and consistency checks. This does **not** mean accurate or likely.

**Validation history**
The stored record of every check and correction attempt for a scenario.

---

## Provenance and reproducibility

**Provenance**
The recorded chain from source signals to parameter set to scenario, including weights, validation and corrections.

**Model digest**
The identifier Ollama reports for the exact model version used, stored with each scenario (`unpinned` if unavailable).

**Prompt hash**
A SHA-256 hash of the fully rendered prompt, used to detect prompt changes.

**Sampling parameters**
The generation settings (such as temperature and seed) recorded with each scenario.

**Cold run (`--cold`)**
A run where the model is unloaded after each call (`keep_alive=0`), so memory and timing are comparable across runs.

**Reproducibility**
The ability to repeat a run and get the same or comparable results. LLM output may still differ across hardware and thread settings even at a fixed seed.

**Experiment**
A recorded run with a name, method, configuration and the scenarios it produced.

---

## Analysis

**Comparative analysis**
Comparing results across generation methods, models or settings.

**Diversity analysis / Novelty analysis**
Measuring how varied and how new generated scenarios are.

**Evidence analysis**
Studying which signals influenced which parameters and how much.

**Provenance Sankey**
A flow chart from signals to parameter sets to scenarios, with link width equal to influence weight.

**Tornado chart**
A bar chart showing how much each input changes an output relative to a baseline, ordered by size.

**Dead signal**
A signal that has no measurable effect on any parameter.

**Attractor**
A parameter configuration that many runs converge on. Finding attractors can show strong biases in the generator.

**Effect size**
The size of a difference between conditions, independent of sample size. Report it alongside confidence intervals.

**Confidence interval (CI)**
A range that expresses the uncertainty of an estimate, such as a mean difference between methods.

---

## Infrastructure

**Ollama**
The local runtime that serves large language models for OASIOS. By default it runs at `http://localhost:11434`.

**Repository (database)**
A module in `database/repositories/` that holds all SQL for one kind of record. Other modules never write SQL directly.

**Migration**
A versioned change to the database schema that upgrades an existing database in place.

**Checkpoint**
A saved point in a long run from which it can resume after an interruption.

**CI (continuous integration)**
Automated checks (lint, formatting, tests, coverage) that run on every push.

**Streamlit**
The Python framework used for the Observatory dashboard.

---

## Foresight methods referenced in the roadmap

**Morphological analysis**
A method that breaks a problem into dimensions with possible values and keeps only consistent combinations.

**Cross-impact analysis**
A method that models how the state of one factor changes the likelihood or direction of others.

**Signpost / leading indicator**
An observable event that signals a particular scenario is becoming more or less likely.

**Delphi method**
A structured process of anonymous expert rounds that converge on aggregated judgments.

**Wild card**
A low-probability, high-impact event used to stress-test scenarios.

**Backtesting**
Running a method on historical data as of a past date to check whether it anticipated what happened.

**Calibration**
How closely stated probabilities match observed frequencies. A well-calibrated forecaster's 70% predictions come true about 70% of the time.

**Brier score**
A scoring rule for probabilistic forecasts of binary events. Lower is better.

**Horizon scanning**
Systematically searching for early signs of change across many sources.

**S-curve**
A growth pattern (slow start, rapid rise, plateau) commonly used to model technology adoption and capability trends.