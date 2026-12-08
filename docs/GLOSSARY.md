---
document: glossary
version: 1.0
last_reviewed: 2026-12-08
applies_to: OASIOS 0.2.x
---

# OASIOS Glossary

Terms used in the OASIOS interface, reports and documentation. Entries are grouped by topic. Where a term has a specific meaning in OASIOS that differs from everyday use, the OASIOS meaning is given first.

**Reading tip.** Many terms exist to keep four kinds of statements apart: what the system *imagines*, what the evidence *suggests*, what it *claims will happen*, and what *actually happens*. See **Epistemic status**.

---

## 1. Core concepts

**ASI (artificial superintelligence).** A hypothetical AI system whose general cognitive performance greatly exceeds that of people across most domains. OASIOS explores possible futures involving ASI. It does not assert that ASI will or will not arrive.

**Observatory.** The OASIOS application as a whole: collection, scenario generation, analysis, monitoring and (in time) scoring.

**Scenario.** A structured description of one possible future: a parameter set, a narrative written from it, validation results and a provenance record. A scenario is a possibility, not a prediction, and it has no probability.

**Possibility space.** The set of futures that can be described by combining the parameters. OASIOS studies its shape (what is covered, what is empty), not which point in it is most likely.

**Exploration versus forecasting.** *Exploration* asks what could happen. *Forecasting* states what will probably happen and can be scored against outcomes. OASIOS explores. Only registered **claims** are scored.

**Epistemic status.** A label for what kind of statement a record is: **imagined** (a generated scenario), **evidence-supported** (linked to signals or indicators through the influence model), **predicted** (a registered claim) or **resolved** (a claim compared with an outcome).

**Well-formed.** The meaning of "valid" in OASIOS: a scenario passes the structural, semantic and consistency checks. It does **not** mean accurate, likely or true.

**World signals versus tool diagnostics.** *World signals* are trends in indicators and coverage-adjusted signal series. They describe the world. *Tool diagnostics* are trends in generator output, fitness, diversity or narrative themes. They describe the tool. They are shown in separate sections and must not be mixed.

**Assessed by.** A field recording who made a judgment: `llm`, `human_expert`, `external_forecast` or `observed_outcome`. Language-model judgments are never counted as independent evidence.

**Conditional on the model structure.** A label on intervals and results meaning: the uncertainty shown is computed inside a model whose own structure (influence rules, matrix, prompts) is an assumption, so the real uncertainty is larger.

---

## 2. Scenario parameters

**Parameter set.** The structured configuration from which a scenario is built. It follows a versioned schema.

**Schema version.** The version of the parameter schema. Scenarios made with a different schema version (for example, those with the multi-ASI block) are excluded from default analyses unless you ask for them.

**Takeoff speed.** How quickly capabilities grow around the point of ASI emergence. An ordered category. Values seen in OASIOS include `acute_days`, `hard_months`, `moderate_years` and `soft_multi_decade`.

**Horizon (years).** The number of years from now to the scenario's main events.

**Productivity multiplier.** The factor by which economic productivity increases in the scenario. A value of 3 means three times the baseline.

**Automation displacement.** The share of work that is automated away in the scenario.

**Governance regime.** How AI is governed in the scenario, for example `national_licensing`, `international_treaty` or `laissez_faire`.

**Market structure.** How development is organized, for example `monopoly`, `oligopoly` or `competitive_ecosystem`. It describes developers, not how many ASI systems exist.

**Alignment maturity.** A number from 0 to 1 for how developed alignment techniques are in the scenario.

**Corrigibility.** Whether the system accepts correction and shutdown. Values include `unaligned`, `conditionally_stable` and `verified_corrigible`.

**Interpretability level.** How well humans can inspect the system's reasoning, from 0 to 1.

**Deception risk.** The scenario's risk that the system hides or misrepresents its behavior.

**Consistency invariants.** Rules applied after generation that repair or reject impossible parameter combinations.

**Seed.** The number that fixes a run's random choices. OASIOS uses `base_seed + index`, so a run can be repeated.

---

## 3. Generation methods

**Speculative generation.** Parameters chosen by random sampling across the allowed space. No evidence is used.

**Evidence-based generation.** Parameters sampled and then shifted by linked signals through the **influence model**. The result is evidence-informed under stated assumptions, not evidence-proven.

**Genetic generation.** An evolutionary search that selects, recombines and mutates a population of parameter sets.

**Influence model.** The authored set of rules that turns signal categories into parameter shifts: continuous deltas (for example a horizon shift) and optional categorical overrides, scaled by a **strength** setting. It is versioned and can be switched off. It encodes assumptions and is not learned from data.

**Delta.** One numeric shift the influence model applies to a parameter for a signal category.

**Categorical override.** A rule that replaces a categorical parameter value when one signal domain dominates. It can be switched off separately.

**Strength.** A multiplier on the size of influence-model shifts. Sensitivity checks sweep it (for example 0, 0.25, 0.5, 1.0).

**Cold start.** A run option that unloads the model after each call (`keep_alive=0`). It makes timing and memory use comparable across runs.

**Pinned model.** A model identified by its exact **digest**, not by a name like `latest`. Studies use pinned models only.

**Model digest.** The identifier Ollama reports for the exact model version. Stored with every scenario.

**Prompt hash.** A SHA-256 hash of the fully rendered prompt, used to detect prompt changes.

**Narrative.** The story a language model writes from a parameter set: executive summary, narrative arcs (catalyst, acceleration, inflection point, stabilization), implications and wild cards.

**Wild card (in a narrative).** A low-probability, high-impact event listed in a scenario's text. Not to be confused with a stress-test perturbation.

---

## 4. Genetic algorithm

**Individual.** One candidate parameter set in a population.

**Population.** The set of individuals in one generation.

**Generation.** One cycle of evaluation, selection, crossover and mutation.

**Fitness.** The score used to choose individuals. It combines novelty, diversity, consistency, plausibility and strategic significance.

**Fixed-objective score.** A fitness score that does not depend on the current population, so progress across generations can be judged.

**Novelty.** How different an individual is from the current population and from an archive of earlier generations.

**Diversity.** How spread out the population is, measured as the mean pairwise distance between individuals.

**Gower distance.** A distance for mixed numeric and categorical fields. Numeric fields are scaled to 0–1. Categorical fields count as a match or mismatch.

**Plausibility.** A hand-written heuristic for internal coherence. It is not an empirical likelihood.

**Strategic significance.** A hand-written heuristic for how consequential a parameter set is.

**Selection, crossover, mutation.** The three genetic operators: choose parents (tournament selection), combine two parents, and randomly change values.

**Elitism.** Copying the best individuals unchanged into the next generation.

**Lineage.** The record of which individuals were parents of which, kept by individual ID.

**Archive.** A store of earlier individuals used for novelty comparisons.

---

## 5. Signals, sources and evidence

**Signal.** A normalized record from an external source (for example a paper, report, repository or feed item), with a classification, relevance score and metadata.

**Connector.** A module that collects signals from one source and converts them to the common format.

**Source registry.** The table (and config files) recording each source's access class, licence, terms URL, rate limit, attribution text and review status.

**Access class.** `OPEN` (public data with suitable reuse permissions), `CONDITIONAL` (public access with a licence, key or usage limit) or `EXCLUDED` (not allowed for this use).

**Reviewed source.** A source whose terms a named person has read and recorded in the registry. Only reviewed sources run on schedule.

**Unreviewed signal.** A signal collected from a source that was not reviewed at the time. It is excluded from default analyses.

**Terms URL.** The exact page the reviewer read, recorded as the audit trail for a review.

**Metadata versus full text.** Separate permissions. A source may allow storing titles and abstracts but not full text.

**Taxonomy category.** The ASI-relevant topic a signal is tagged with (for example capability scaling, alignment and safety, governance and policy, compute and hardware). There are 15 categories plus an explicit `unclassified` value.

**Unclassified.** A signal the classifier could not place. It has no influence on parameters. Its share is reported.

**Classification confidence.** The classifier's confidence in the category it chose. It is **not** evidence confidence.

**Relevance score.** A number estimating how relevant a signal is to OASIOS topics.

**Evidence type.** What kind of item a signal is: primary data, official evaluation, official announcement, commentary, speculation or repost.

**Evidence direction.** Whether a signal supports rapid ASI development (`supports`), argues against it (`against`), or is `unclear`. Signals marked *against* reduce the shifts that other signals would apply.

**Source credibility.** A score for how reliable a source is as a type of source.

**Independence group.** A label for signals that come from the same origin, so they are not counted as separate confirmation.

**Story fingerprint.** A key used to detect repeats of the same story.

**Corroboration.** The number of distinct independence groups reporting the same story, excluding reposts. Many copies from one source count as one.

**Repost.** A signal that repeats another.

**Attention metric.** Counts such as stars, downloads, pageviews or social attention. They are stored but never used as evidence strength.

**Influence weight.** How strongly a signal affected a parameter set. Stored in provenance links.

**Dead signal / dead category.** A signal or category with no measurable effect on any parameter.

**Sanitization.** Cleaning external text (normalizing Unicode, removing control and zero-width characters, escaping closing tags, limiting length) before any model sees it.

**Prompt injection.** An attack where text in the input tries to override a model's instructions. External text is wrapped as passive data to prevent it.

---

## 6. Monitoring, snapshots and indicators

**Collection run.** One execution of the collector for a source, with counts of items fetched, kept and rejected, and any errors.

**Coverage.** Items collected per source per week. Used to separate real trends from changes in the collector.

**Coverage anomaly.** A source whose weekly count differs from its trailing 4-week median by more than a set factor.

**Collection alert.** A record created when a source returns nothing, errors, or shows a coverage anomaly.

**Source event.** A logged change (query change, connector change, registry change) so charts can mark when the collector changed.

**Corpus snapshot.** A frozen, hashed copy of the corpus at a point in time. Analyses, scenarios and reports can cite a snapshot, and a report can be regenerated from it.

**Indicator.** A structured, time-stamped quantity of the world with a definition, unit, source and update frequency (for example a compute figure, benchmark score or regulatory count). Indicators are the basis for trends, signposts and claim resolution.

**Indicator observation.** One recorded value of an indicator. Append-only. A revised value is a new row.

**Freshness.** Whether an indicator has been updated when expected.

**Backfilled.** A historical observation added later from a source's published history. It is flagged and never treated as "known at the time" in backtests.

**Adequacy.** A judgment on whether an indicator's data can support trend detection: `adequate`, `marginal` or `insufficient`. It considers the number of observations, history length, missing data, revisions, seasonality and noise.

**Minimum detectable change (MDC).** The smallest trend the data and method could detect with stated confidence and power, found by simulation. A change below the MDC is not reported as a trend.

**Seasonality.** A regular repeating pattern in a series.

**Revision rate.** How often a source restates earlier values.

---

## 7. Trends and statistics

**Trend.** A statistically supported change in a series over time, reported with its method, sample size and uncertainty.

**Change point.** A moment when a series shifts to a new level or slope.

**Slope test.** A test of whether a series trends up or down. OASIOS uses a Theil-Sen slope with a Mann-Kendall test as its reference method.

**Burst.** A short-lived spike relative to a baseline window.

**Null model.** A shuffled or randomized version of a series, used to measure how often the method finds a "trend" in pure noise.

**False-positive rate.** The share of null-model series in which a trend is wrongly reported.

**Multiple-comparison correction.** An adjustment (Benjamini-Hochberg) for the fact that testing many series produces some chance findings.

**Confidence interval (CI).** A range showing the uncertainty of an estimate. Bootstrap intervals come from resampling.

**Effect size (Cohen's d).** The size of a difference between conditions, independent of sample size. It is shown as "n/a" when there is no variance (a deterministic effect).

**Tornado chart.** A bar chart that ranks inputs by how strongly they shift an output compared with a baseline.

**Insufficient data.** The label used when a series is too short or inadequate for a method to run. It is a result, not an error.

**Exploratory.** The label for results with fewer than 30 scenarios per condition or other limits. They suggest hypotheses and do not confirm them.

---

## 8. Hypotheses, signposts and archetypes

**Causal hypothesis.** A named, versioned statement of an assumed relationship (cause, effect, direction, lag, mechanism, rationale), written by a named person. Influence deltas, signposts and claims link to hypotheses so assumptions are visible.

**Hypothesis status.** `proposed`, `active`, `retired` or `refuted`. Only a person can activate one.

**Evidence basis.** How well a hypothesis is supported: `assumption`, `literature` or `empirical_association`.

**Association test.** A lagged correlation check between two indicators with a null model and correction. It shows association, not causation.

**Archetype.** A cluster of similar scenarios, labeled by its typical parameter values. Found by k-means on normalized parameters.

**k-means / silhouette.** The clustering method and the score used to choose the number of clusters.

**Possibility-space coverage.** The share of cells in a stated grid that contain at least one scenario. The grid is part of the result.

**Empty region.** A part of the grid with no scenarios.

**Signpost.** An observable indicator, defined by a person, whose movement would count as evidence for or against an archetype.

**Signpost status.** `triggered` (the interval around the value lies beyond the threshold), `not_triggered`, `uncertain` (the interval spans the threshold) or `insufficient_data`.

**Indicator alignment.** The evidence status of each archetype, based on its signposts. It is computed separately per archetype, is not normalized across archetypes, and is **not a probability**. Several archetypes can be aligned at once.

**Discriminating power.** How well a signpost tells archetypes apart. A signpost that fits every archetype is non-discriminating and is shown separately.

---

## 9. Consistency, stress tests and multi-ASI

**Consistency matrix.** A versioned, human-rated table of which parameter values can coexist (`consistent`, `conditional`, `inconsistent`), with a reason and a named rater.

**Stress test.** A documented change (a perturbation) applied to a scenario's parameters to see whether it stays coherent.

**Wild-card perturbation.** A stress-test entry such as a benchmark leap or a treaty collapse, written by a person.

**Robustness profile.** For each archetype, the share of perturbations under which its scenarios stay coherent.

**Independent ASI system.** A system with its own goals that is controlled by a distinct actor. Instances or components of one system, and a collective acting as one agent, count as one system.

**Multi-ASI scenario.** A scenario with more than one independent ASI system, described by the multi-ASI parameters (number of systems, capability distribution, alignment between them, interaction, control structure).

**Not applicable / not specified.** Values in the multi-ASI block. *Not applicable* means the field has no meaning (for example, interaction when there is one system). *Not specified* means the scenario predates the block and is never guessed.

**Stratified quota.** A minimum number of scenarios per configuration cell. Quotas control coverage and do not reflect likelihood.

**Composition.** Building a multi-ASI scenario from the per-system profiles of several parent scenarios, with a shared world and an explicit interaction. Composed scenarios share parents and are not independent samples.

**Per-system and world-level parameters.** Per-system parameters describe one system (architecture, alignment, corrigibility). World-level parameters describe the shared world (governance, race intensity, productivity).

**Peers / leader and follower.** Whether composed systems emerge at about the same time or at different times.

---

## 10. Claims and evaluation

**Claim.** A registered, resolvable statement with an indicator, numeric threshold, unit, direction, resolution date and source, a stated prediction, an optional probability and a baseline. A claim is fixed before its outcome is known.

**Immutable.** Cannot be edited after creation. A claim's content hash lets anyone check that it was not changed.

**Resolution.** The recorded outcome of a claim: `occurred`, `did_not_occur`, `ambiguous` or `unresolvable`, with a source. Resolutions are append-only. A correction is a new row.

**Baseline.** A simple comparison forecast: `base_rate`, `naive_extrapolation` or `last_value`. A score means little without one.

**Brier score.** A score for probability forecasts of yes/no events. Lower is better.

**Log score.** A score that penalizes confident wrong forecasts heavily. Lower loss is better.

**Skill score.** How much better a forecast is than a baseline.

**Calibration.** Whether stated probabilities match observed frequencies: among claims given 70%, about 70% should occur.

**Reliability curve.** A plot of stated probability against observed frequency. OASIOS draws it only when enough claims have resolved.

**Backtest.** Replaying stored snapshots as of a past date, using only what was known then, and comparing the output with what happened later.

**Leakage.** Using information from after the as-of date in a backtest. A guard fails the run if it happens.

**Pre-registration.** Fixing hypotheses, methods and claims before seeing outcomes.

**Elicitation / Delphi.** Structured rounds in which experts give probabilities or ranges anonymously, then see the group's spread and revise.

**Panel member independence.** Language-model panelists from the same model family share training and are not independent of each other.

**External forecast.** A probability from an outside source, used as a baseline or prior when its licence allows.

---

## 11. Releases, reproducibility and simulation

**Release.** A scheduled refresh of scenarios from a named snapshot with fixed settings, so releases can be compared.

**Review trigger.** A proposal for human review created when a trend survives correction or a signpost changes status. A trigger never starts generation.

**Release comparison.** A report comparing two releases, separating changes in the corpus from changes in settings.

**Provenance.** The recorded chain from signals to parameters to scenario, with model, prompt, seed, versions and validation history.

**Provenance bundle.** An export (PROV or RO-Crate) containing the manifest, data and attribution needed to reproduce a release.

**Reproducibility manifest.** The list of model digest, prompt hash, seeds, versions, snapshot and code revision for a run.

**Dry run.** A run that prints what it would do and changes nothing.

**Simulation.** A simple system-dynamics or agent-based model that gives scenarios numeric trajectories. Its output is "model output under assumptions".

**Uncalibrated / calibrated.** Whether simulation parameters were fitted to observed data. Uncalibrated runs are labeled as such.

**Knowledge graph.** Links between entities (labs, models, chips, laws, benchmarks) and the signals and scenarios that mention them. Matches made by a model are tagged and need review.

**Entity mention.** One occurrence of an entity in a signal or scenario.

---

## 12. Interface terms

**Source Governance.** The page where a person reviews a source and records the result.

**Review & Releases.** The page for review triggers, snapshots and release export.

**Page guide.** The explanation at the top of each page of its purpose and controls.

**Banner.** A notice that appears when a condition applies, for example "Exploratory: fewer than 30 per condition".