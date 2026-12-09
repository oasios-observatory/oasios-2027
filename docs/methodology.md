---
document: OASIOS Methodology
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# OASIOS Methodology
 
**Open Artificial Superintelligence Ontologies and Scenarios Observatory**
 
This document explains how OASIOS produces its results, what each method assumes, how results should be read, and where the methods are weak. It is written for researchers who want to use, extend or criticize the project. For setup and commands, see `README.md`. For terms, see `docs/GLOSSARY.md`.
 
**Status note.** Components are marked **[built]**, **[in progress]** or **[planned]** as of December 2026, according to the project's own records. Check `OASIOS_IMPLEMENTATION_STATUS.md` for the current state before relying on any part.
 
---
 
## 1. Purpose and scope
 
OASIOS is a research instrument for **exploring** possible futures involving artificial superintelligence (ASI), keeping track of the evidence behind each future, and, over time, checking short-term claims against what actually happens.
 
It is **not** a forecasting system. It does not say when ASI will arrive, whether it will arrive, or how probable any scenario is. Scenarios are structured descriptions of what could happen under stated assumptions. The share of scenarios in any group reflects how the generator was set up, not how likely that group is in the world.
 
### Research questions the system is designed to support
1. What futures are possible, and which regions of the possibility space are unexplored?
2. Which assumptions drive the generated scenarios?
3. Which observable indicators would point toward or away from each type of future?
4. Are the system's short-term expectations calibrated against outcomes?
 
### Questions it cannot answer
- How soon ASI will emerge, or how likely any scenario is.
- Whether the language-model narratives are accurate. "Well-formed" means passes structural, semantic and consistency checks, nothing more.
- What any source "really" shows, beyond what the source contains.
 
---
 
## 2. Epistemic framework
 
OASIOS keeps four kinds of statements apart. Every record that carries a claim stores an `epistemic_status` and an `assessed_by` field.
 
| Status | Meaning | Example |
|---|---|---|
| **Imagined** | A generated scenario or parameter set | "A 15-year path with national licensing and a hybrid collective system" |
| **Evidence-supported** | An imagined item linked to signals or indicators, through a stated influence model | A scenario whose parameters were shifted by linked signals |
| **Predicted** | A registered, resolvable claim with a threshold and date | "Indicator X exceeds Y by date Z" |
| **Resolved** | A claim compared with an observed outcome | A hit or a miss, with the source |
 
`assessed_by` is one of `llm`, `human_expert`, `external_forecast` or `observed_outcome`. Judgments made by a language model are never counted as independent evidence or as confirmation.
 
### Principles
1. **Separate world signals from tool diagnostics.** Trends in indicators describe the world. Trends in generator output, fitness or narrative themes describe the tool. They are reported in different sections.
2. **Assumptions are explicit.** The influence of signals on parameters is an authored model, not learned from data. It is versioned, and each of its relationships is registered as a hypothesis with a named author.
3. **Pre-registration.** Hypotheses, analysis plans, backtest plans and claims are fixed before outcomes are known.
4. **Uncertainty is carried forward** where it can be measured, and labeled "conditional on the model structure, which is assumed".
5. **Humans make the judgments that define the instrument:** which sources are reviewed, the consistency ratings, hypotheses, signposts, wild cards and claims. Software builds the machinery.
6. **Honest labels.** The words "forecast", "predict" and "validated" are reserved for the claims and scoring modules, or avoided.
 
---
 
## 3. Data sources and access policy
 
### 3.1 Source registry [built]
Every source has a registry entry with: access class, licence, terms URL, rate limit, attribution text, whether metadata and full text may be stored, review status, reviewer and review date.
 
| Access class | Meaning |
|---|---|
| `OPEN` | Public data with suitable reuse permissions |
| `CONDITIONAL` | Public access with a licence, key or usage restriction |
| `EXCLUDED` | Paywalled, private, restricted or incompatible with reuse |
 
A source runs only if its entry is `reviewed` and not `EXCLUDED`. Review is done by a person. Sources used without review need an explicit flag, and signals collected that way are tagged `unreviewed` and left out of default analyses.
 
### 3.2 Rules
- No subscription-only sources, no login-wall scraping, no bypassing of access controls.
- Respect `robots.txt`, API terms and rate limits.
- Prefer official APIs and bulk datasets to HTML scraping.
- Metadata and full-text permissions are kept separate, and full text is not stored or redistributed without permission.
- A public API is not treated as proof that its content is openly licensed.
- Sources whose terms forbid the intended use (for example, some forecasting platforms that restrict machine-learning use) are excluded.
 
### 3.3 Source types
- **Signals:** research publications and preprints, institute and lab reports, project repositories, model hubs, policy notices, feeds.
- **Indicators:** structured quantities with a definition, unit and update schedule, for example compute figures, benchmark results, inference cost, regulatory events, energy demand, patent counts. Indicators are the basis for trends and for resolving claims.
 
---
 
## 4. Signal processing
 
### 4.1 Collection and normalization [built]
Each signal is normalized into a common record: source, URL, title, description, publication and collection dates, source credibility, independence group, story fingerprint, evidence type and attribution.
 
### 4.2 Classification [built]
Signals are tagged against a 15-category ASI taxonomy plus an explicit `unclassified` value (algorithmic breakthroughs, agents and autonomy, recursive improvement, AI-driven science, compute and hardware, efficiency, robotics, alignment and control, misuse risk, concentration, geopolitics and investment, governance, labour and economy, unexpected capabilities, and evidence against rapid development). Classification is rule-based with a stored confidence. Its precision is measured against a hand-labeled sample, and the unclassified share is reported.
 
**Relevance gate.** Signals that are not about ASI-relevant developments are marked off-topic and cannot influence parameters.
 
### 4.3 Evidence type
Each signal is assigned an evidence type: primary data, official evaluation, official announcement, commentary, speculation or repost. This separates what a source shows from what others say about it.
 
### 4.4 Deduplication and corroboration [built]
Signals sharing a story fingerprint are grouped. **Corroboration** is the number of distinct independence groups reporting the same story, excluding reposts. Several copies from one source count as one. Publication volume, stars, downloads and pageviews are stored as attention metrics and are never used as evidence strength.
 
### 4.5 Model-made assessments
Fields such as "why it might matter", novelty, potential impact and time horizon are judgments. They are stored apart from source facts, with the model digest and prompt hash. Novelty is computed against the corpus, not asked of the model alone.
 
### 4.6 Sanitization
All external text is cleaned (Unicode normalization, removal of zero-width and control characters, closing-tag escaping, length limits) and wrapped as passive data before any model sees it. Model output never sets parameters, so injected text can at most change wording.
 
---
 
## 5. Scenario model
 
### 5.1 Parameter set [built]
A scenario starts as a structured parameter set under a versioned schema. Parameters cover: capability progression and takeoff speed, architecture, economic transformation (including productivity and displacement), governance regime, alignment and control (alignment maturity, corrigibility, interpretability, deception risk), geopolitical competition, human-AI relationship, technological concentration and ASI emergence. Consistency invariants repair or reject impossible combinations.
 
### 5.2 Generation methods [built]
 
| Method | How parameters are chosen | What it is for |
|---|---|---|
| **Speculative** | Random sampling over the allowed space | Broad coverage without evidence |
| **Evidence-based** | Sampling shifted by linked signals through the influence model | Examining the effect of evidence under stated assumptions |
| **Genetic** | An evolutionary search over a population of parameter sets | Finding varied, coherent, strategically relevant combinations |
 
All runs are seeded (`base_seed + index`), and the seed, method, model and settings are stored.
 
### 5.3 Evidence influence model [built]
Signals shift parameters by hand-authored rules: continuous deltas (for example, a horizon shift) and optional categorical overrides, scaled by a strength setting and signal weights. The model is versioned, has an on/off switch, a separate switch for overrides, and a strength sweep for sensitivity checks. Signals about evidence against rapid development reduce the shifts that other categories would apply.
 
**This model encodes assumptions.** A difference between evidence-based and speculative scenarios is partly a consequence of those assumptions, so the project reports it as such. Each relationship is registered as a causal hypothesis [built] with an author, mechanism and rationale. Imported relationships stay `proposed` until a person reviews and activates them.
 
### 5.4 Genetic algorithm [built]
- **Fitness** combines novelty, diversity, consistency, plausibility and strategic significance. All distances use parameters scaled to [0, 1] and Gower distance for mixed numeric and categorical fields (categorical fields count as match or mismatch, apart from ordered ones where an ordinal distance is used).
- **Diversity** is measured across the population, not within an individual.
- **Novelty** is measured against the population and an archive of earlier generations. Because both change over time, a **fixed-objective score** is tracked separately to judge progress.
- **Operators:** tournament selection, elitism, crossover and mutation. Individuals carry IDs so lineage is exact.
- **Plausibility and strategic significance are heuristics** written by the authors. They are not empirical likelihoods.
- Exploration steering toward empty regions is optional and recorded. Runs with steering are not compared with runs without it.
 
### 5.5 Narrative generation [built]
A locally hosted language model (default Gemma3:4b through Ollama) writes the story from the parameter set and, for evidence-based runs, the linked signal summaries. The model is pinned by digest. Prompts are versioned and hashed. Narratives are assembled with an executive summary, narrative arcs, implications and wild cards.
 
### 5.6 Validation [built]
Three layers: structural (schema, ranges), semantic (does the text match the parameters) and consistency (contradictions). Failures go through deterministic repair first, then limited model correction, and each attempt is stored. Validation checks well-formedness only. Because earlier versions rejected nothing, the validators are tested against deliberately invalid scenarios, including narratives that contradict their parameters.
 
### 5.7 Provenance [built]
Each scenario records: the experiment and seed, the model name and digest, the prompt version and hash, sampling parameters, the code revision, the influence-model version, the consistency-matrix version, the corpus snapshot, the linked signals with weights, and the full validation and correction history.
 
---
 
## 6. Monitoring and time series
 
### 6.1 Scheduled collection [built]
Reviewed sources are collected on a schedule through the registry gate, with rate limits, caching and run records. Per-source coverage is tracked, and an alert is raised when a source returns nothing or its volume changes sharply. Source and query changes are logged as events so trends are not mistaken for changes in the collector.
 
### 6.2 Snapshots [built]
Each period the corpus is frozen into a hashed, immutable snapshot (signals, registry state, taxonomy and classifier versions). Analyses, scenarios and reports cite a snapshot, and a past report can be regenerated from it.
 
### 6.3 Indicators [built]
Indicators are append-only series with a definition, unit, source and update frequency. A revised value is a new row. Freshness checks flag stale series.
 
### 6.4 Statistical adequacy [built]
For each indicator the system records the number of observations, history depth, missing and revision rates, seasonality and noise, and estimates the **minimum detectable change (MDC)** by simulation against a reference method (Theil-Sen slope with a Mann-Kendall test). Each indicator is `adequate`, `marginal` or `insufficient`. Insufficient series are not used for trends, signposts or backtests, and results from marginal series are labeled. Backfilled history is flagged and never treated as "known at the time".
 
### 6.5 Trend detection [built]
- Series are indicators and coverage-adjusted signal series (items per source per week divided by that source's volume). Raw signal counts are never trended.
- Methods: change-point detection, slope tests and burst detection with an explicit baseline window.
- Safeguards: a minimum series length, null models (shuffled or phase-randomized series), Benjamini-Hochberg correction across all series tested, and intervals on every result. Changes below the MDC are labeled "below detectable change".
- Results are reported in two sections, "world signals" and "tool health".
 
### 6.6 Review triggers and scheduled refresh [built]
A trend that survives correction, or a signpost that changes status, creates a proposal for human review. It never starts generation. Scenarios are refreshed on a fixed schedule from a named snapshot with fixed settings, so releases can be compared. If settings differ between releases, differences are not attributed to the world.

### 6.7 Time-Series Workbench [built]
An interactive workbench (`interface/workbench_view.py`, `docs/TIMESERIES_GUIDE.md`) supports immutable versioned `series_definitions`, pre-audit adequacy and structural-caution checks, SHA-256-hashed `analysis_plans`, and six statistical recipes (growth/doubling time, change points, growth-curve comparison, lagged association, forecast baselines, and seasonal decomposition). Runs without a saved plan are labeled `exploratory, unplanned`, and `retrospective` (`backfilled = 1`) observations are tracked separately from `real_time` (`backfilled = 0`) observations.
 
---
 
## 7. Foresight methods
 
### 7.1 Archetypes [built]
Scenarios are clustered (k-means on normalized parameters, with k chosen by silhouette and reported). Clusters are labeled by their dominant parameter values. Coverage of the possibility space and empty regions are reported for a stated grid, and the grid is part of the result.
 
### 7.2 Consistency matrix [built]
A versioned, human-rated table of which parameter values can coexist (`consistent`, `conditional`, `inconsistent`), with a reason for each non-consistent pair and a named rater. Generation can sample only compatible combinations. Diversity before and after sampling is reported, so the cost of coherence is visible.
 
### 7.3 Signposts and indicator alignment [built]
Observable indicators are defined for each archetype by a person, each tied to an active hypothesis. A signpost is `triggered` only if the interval around the indicator or trend lies beyond its threshold, `uncertain` if the interval spans it, and `insufficient_data` if the indicator is inadequate. Results are called **indicator alignment**: evidence status for each archetype separately. Values are not normalized across archetypes and are not probabilities. Signposts that fit every archetype are flagged as non-discriminating.
 
### 7.4 Stress tests [built]
Documented perturbations (for example, a benchmark leap or a treaty collapse) are applied to parameter sets and the result is checked against the matrix. This produces a robustness profile per archetype. Perturbations are authored by people, not invented by a model.
 
### 7.5 Multi-ASI configurations [built]
Most generated scenarios describe one dominant or unified system. The project therefore measures this with a rule-based audit, adds an optional block of parameters (number of independent systems, capability distribution, alignment and interaction between systems, control structure) in a new schema version, and samples configurations by stratified quotas, with no fitness reward. An independent ASI system is defined as a system with its own goals controlled by a distinct actor. Scenarios may also be composed from parts of existing scenarios, with per-system and world-level parameters separated, a pre-approved rule for world-level values, a compatibility check and an explicit interaction setting. Composed scenarios share parents and are not independent samples. Comparing direct generation, composition and perturbation is exploratory, and quotas do not reflect likelihood.
 
### 7.6 Simulation [built]
Simple system-dynamics and agent-based models give scenarios numeric trajectories that indicators can test. Every model parameter has a source or an "assumption" note, and outputs are described as "model output under assumptions". Parameters are not fitted silently.
 
---
 
## 8. Evaluation
 
### 8.1 Evidence evaluation [built]
- **Evidence sensitivity study.** Each signal category is compared with an influence-off baseline across multiple seeds, reporting effect sizes with bootstrap intervals, dead signals and dead categories. Where the effect is deterministic (no variance), the report shows "n/a" for intervals and statistics and does not rank by effect size.
- Results are reported for reviewed-only and full-corpus conditions, and only pinned-model scenarios are used. With fewer than 30 per condition the result is labeled exploratory.
- A finding that a signal category shifts a parameter reproduces the influence model's rule. It says nothing about whether the rule is correct.
 
### 8.2 Claims [built]
A claim has an indicator, a numeric threshold with unit and direction, a resolution date, a resolution source, a stated prediction, an optional probability and a baseline method. Claims are derived from observable indicators or signposts, never from narrative text, and are fixed (hashed) before the outcome is known. Resolutions are append-only, and a correction is a new row.
 
### 8.3 Calibration and scoring [built]
Brier and log scores for claims with probabilities, hit rates for the others, skill relative to baselines (base rate, naive extrapolation, last value, a 50% forecast, and external forecasts where licences allow). Calibration curves are drawn only when enough claims have resolved and are shown with intervals and counts. Claims made by different assessors are scored separately.
 
### 8.4 Backtesting [built]
Stored snapshots are replayed as of past dates using only data known then (by retrieval time, excluding backfilled values), and results are compared with later observations over a stated horizon. The plan (dates, methods, horizon, metrics) is hashed before the run. A leakage guard fails the run if any later record is read.
 
### 8.5 Expert elicitation [built]
Anonymous, structured rounds with probabilities or ranges. Aggregation reports the median, interquartile range and full spread. Language-model panelists are tagged by model family and are not treated as independent of each other.
 
---
 
## 9. Uncertainty
 
| Source | How it is handled |
|---|---|
| Indicator noise and revisions | Adequacy status, minimum detectable change, intervals on trends |
| Classification error | Stored confidence, resampling of categories in downstream steps, accuracy measured on a labeled sample |
| Influence-model strength | Sweep over strength values (0, 0.25, 0.5, 1.0) |
| Model sampling variation | Multiple seeds per condition, intervals |
| Small samples | Minimum counts, "insufficient data", exploratory labels |
| Structure of the influence model, matrix and prompts | Not measurable. Stated as an assumption on every interval |
 
Intervals computed inside a fixed model are narrower than the real uncertainty, and every one is labeled accordingly.
 
---
 
## 10. Reproducibility
 
Every experiment records: code revision, model digest, prompt hash, seeds, parameter configuration, influence-model version, consistency-matrix version, schema version, corpus snapshot and its hash, and validation results. Reports state the snapshot, commit and filters used, and fail if the working tree has uncommitted changes. The database is migrated through numbered, additive migrations. Data-changing scripts default to dry-run and make a backup. Provenance bundles (W3C PROV or RO-Crate) include metadata and attribution, and omit full text where licences do not allow it [built].
 
Language-model output may differ across hardware and threading even with a fixed seed and model digest, so replay tests compare parameters exactly and narratives approximately.

### 10.1 Report findings engine, canonical counts, and metric registry [built]
`analysis/canonical_counts.py` provides a single source of truth for scenario status counts (excluding `excluded = 1` rows), deduplicated registry counts, unique Consistency Matrix v2 pair counts, `schema_version == "2.0"` Multi-ASI strata counts, signal/corroboration counts, and silhouette-selected archetype clustering (`k`). `analysis/report_findings.py` runs deterministic, rule-based checks across repositories (without LLM calls) to surface data-quality findings and next actions. `config/metrics.yaml` registers 24 report metrics; their `definition` and `how_to_read` fields remain `"Definition pending"` (`TODO`) until authored by a human researcher.
 
---
 
## 11. Designing a study with OASIOS
 
1. **State the question and the comparison** before running anything (for example, "evidence-based versus speculative, with influence on versus off").
2. **Fix the plan:** conditions, seeds, snapshot, model digest, matrix and prompt versions, metrics, and what you will report if there is no effect. Commit it.
3. **Use enough samples:** at least 30 scenarios per condition, and at least 20 seeds for effect-size comparisons. Otherwise label the study exploratory.
4. **Use pinned models only,** and report other models separately.
5. **Use reviewed sources by default,** and report the full-corpus comparison as a robustness check.
6. **Report intervals, n and the assumptions** the result depends on.
7. **Do not tune** thresholds, weights or methods on the results you are about to report.
 
---
 
## 12. Limitations and threats to validity
 
1. **Assumed influence.** The effect of signals on scenarios follows authored rules. Results that depend on it are conditional on it.
2. **Small, uneven corpus.** Source mix and category coverage are skewed. A source that is missing or reviewed late changes the picture.
3. **Classifier errors.** Keyword-style classification mislabels off-topic items. Its precision is estimated, not guaranteed.
4. **Language-model limits.** Narratives from a small local model show repeated names, themes and wild cards, and can contradict their parameters. Validators catch some of this, not all.
5. **Heuristic fitness.** Plausibility and strategic significance are authored. Search results depend on them.
6. **Generator bias.** Sampling quotas, steering and prompts shape which configurations appear, so frequencies are not likelihoods. Single-system narratives dominate unless the multi-ASI extension is used.
7. **Indicator coverage.** Some relevant developments have no usable public indicator, and slow indicators may stay inadequate for years.
8. **Short validation horizon.** ASI emergence will not resolve within a useful window. Scoring uses short-term indicators, and whether they bear on ASI timing is itself an assumption.
9. **Circularity risk.** If indicators feed both the influence model and the claims, outcomes can confirm assumptions. Claims are derived from indicators independently of scenario generation, and baselines are required.
10. **Multiple comparisons.** Many series and categories invite chance findings. Correction and null models reduce this, and do not remove it.
11. **Model-family correlation.** Language-model assessors and panelists share training and are not independent evidence.
12. **Licence drift.** Source terms change, so reviews expire and are repeated.
13. **Current audit gaps (2026-12-09).** On the current database, 29 of 32 reviewed sources lack a `terms_url`, 499 of 607 unique pairs in `config/consistency_matrix_v2.yaml` remain `unrated`, scheduled collection runs, claims, and signposts have zero persisted evaluations, and all 24 metric definitions in `config/metrics.yaml` remain pending human authorship.
 
---
 
## 13. Ethics and responsible use
 
- Scenario text about powerful AI can be quoted out of context. Present it with its parameters, status and limitations.
- Do not describe outputs as forecasts, and do not publish counts of scenarios as probabilities.
- Respect source licences and attribution. Do not redistribute restricted content.
- Do not run unreviewed sources on a schedule.
- Keep human review in the loop for triggers, hypotheses, signposts and claims.
- Record who made each judgment.
 
---
 
## 14. How to cite results
 
Report: the OASIOS version and commit, the snapshot ID and hash, the model name and digest, the influence-model, matrix, schema and prompt versions, the signal filter (reviewed-only or full corpus), the seeds and sample sizes, and the status of the result (exploratory or confirmatory). State which assumptions the result depends on.
 
---
 
## 15. Document history
 
| Version | Date | Change |
|---|---|---|
| 1.0 | December 2026 | First version, covering Levels 1 to 7 and the multi-ASI extension |
| 1.1 (0.2.0) | 2026-12-09 | Synced status markers (`[built]`), added Time-Series Workbench, canonical counts, report findings engine, metric registry, and audit limitations |
 
Update this file whenever a method, default, threshold or label changes, and note which results the change could affect.
 
