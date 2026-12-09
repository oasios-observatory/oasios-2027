---
document: OASIOS Time-Series Workbench Guide
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# OASIOS Time-Series Workbench Guide

The **Time-Series Workbench** (`interface/workbench_view.py`) provides a structured, pre-registered workflow for auditing historical or real-time series and running statistical recipes without silent model tuning or post-hoc rationalization.

## 1. Workflow: Question to Record

1. **Question**: Formulate a concrete empirical or structural question before inspecting recipe outputs (e.g., whether a series shows a level shift after a given date or whether two series exhibit a lagged association).
2. **Series Definition (`series_definitions`)**:
   - Select an existing series or define a new one. Every series definition is **immutable**; changing its source, query, frequency, transformation, or time basis creates a new version (`version + 1`).
   - Specify `mode` (`retrospective` or `real_time`) and `time_basis` (`publication_date`, `event_date`, or `collected_at`).
3. **Audit**:
   - Inspect observation count (`n`), missing periods and cadence gaps, outliers, revisions, adequacy status (`adequate`, `marginal`, or `insufficient`), Minimum Detectable Change (MDC), retrospective vs. real-time share, and structural caution flags (`very_short`, `few_distinct_values`, `sudden_level_jump`).
4. **Recipe**:
   - Choose one of the implemented statistical recipes (see Section 3) matched to the series cadence and adequacy gate.
5. **Plan (`analysis_plans`)**:
   - Record the research question, series, recipe, parameters, cut-off date, and explicit no-effect criterion. The plan is hashed (`plan_hash`) before execution.
   - Runs executed without a saved plan are labeled **`exploratory, unplanned`**.
6. **Run**:
   - Execute the recipe against the series and inspect the output alongside its permutation or baseline null comparison.
7. **Record**:
   - Persist planned or exploratory runs as audit-trailed analysis records (requires acting person's name and confirmation), or export results as CSV or PDF sections.

## 2. Retrospective vs. Real-Time Observations

- **`retrospective` (`backfilled = 1`)**: Observations backfilled from historical archives using publication or event dates. They reflect historical availability rather than what was observable in real time at that date.
- **`real_time` (`backfilled = 0`)**: Observations collected and time-stamped as they occurred in live collection runs.
- Mixing retrospective and real-time observations without tracking their share can introduce look-ahead artifacts; every Workbench output displays the series mode and retrospective share explicitly.

## 3. Implemented Recipes

- **Growth & Doubling Time**: Log-linear fit with 95% confidence interval, doubling time (`ln(2) / slope`), and residual autocorrelation and R² checks.
- **Change Points**: Binary segmentation mean-shift detector with permutation null comparison.
- **Growth-Curve Comparison**: Fits linear, exponential, and logistic curves strictly before the cut-off date and scores held-out error (RMSE, MAE, AIC, BIC).
- **Lagged Association**: Lagged Spearman rank correlation with shuffled permutation null and Benjamini-Hochberg FDR correction.
- **Forecast Baselines**: Evaluation of `naive`, `drift`, and `seasonal_naive` baselines, stored for claims scoring.
- **Decomposition**: Additive trend + seasonal + residual decomposition gated on at least two full cycles.
- **Practice Mode**: Runs recipes on clearly labeled synthetic data (never stored with real results) to illustrate how each recipe behaves on planted structure versus pure noise.

## 4. Interpreting Results

Every Workbench output carries mandatory provenance and epistemic labels: `retrospective` or `real_time`, `adequacy`, sample size `n`, `"conditional on the model structure"`, and `"association, not causation"`.

- Treat `insufficient` adequacy or high MDC as a boundary on what the series can resolve rather than evidence of stability.
- Do not compare `exploratory, unplanned` runs against pre-registered `plan_hash` runs as confirmatory tests.
- Do not interpret lagged associations as causal direction; confounders, reporting lags, and simultaneous drivers remain uneliminated.

## 5. Worked Examples

*(Reserved for user-supplied worked examples.)*
