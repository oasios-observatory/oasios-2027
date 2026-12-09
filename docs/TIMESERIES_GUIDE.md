# OASIOS Time-Series Workbench Guide

The **Time-Series Workbench** provides a structured, pre-registered workflow for auditing historical or real-time series and running statistical recipes without silent model tuning or post-hoc rationalization.

## Workflow
1. **Define or Select a Series (`series_definitions`)**:
   - Every series definition is **immutable**; changing its query, frequency, transformation, or time basis creates a new version (`version + 1`).
   - Specify `mode` (`retrospective` for historical backfills vs. `real_time` for live-collected observations) and `time_basis` (`publication_date`, `event_date`, or `collected_at`).
2. **Audit the Data**:
   - Inspect length (`n`), missing periods/gaps, outliers, revisions, adequacy status and Minimum Detectable Change (MDC), retrospective vs. real-time share, and structural caution flags (`very_short`, `few_distinct_values`, `sudden_level_jump`).
3. **Create an Analysis Plan (Recommended)**:
   - Record your research question, series, recipe, parameters, cut-off date, and explicit no-effect criterion. The plan is hashed (`plan_hash`) before execution.
   - Runs executed without a saved plan are labeled **`exploratory, unplanned`**.
4. **Run a Recipe & Inspect Null Comparison**:
   - Every output carries: `retrospective` or `real_time`, `adequacy`, `n`, `"conditional on the model structure"`, and `"association, not causation"`.
5. **Save, Export & Practice**:
   - Save planned or exploratory runs as audit-trailed analysis records, export CSV or PDF sections, or use **Practice Mode** (clearly labeled synthetic data, never stored with real results) to see how each recipe behaves on planted structure vs. pure noise.

## Recipes
- **Growth & Doubling Time**: Log-linear fit with 95% confidence interval and residual autocorrelation/R² checks.
- **Change Points**: Binary segmentation mean-shift detector with permutation null comparison.
- **Growth-Curve Comparison**: Fits linear, exponential, and logistic curves strictly before the cut-off date and scores held-out error (RMSE, MAE, AIC, BIC).
- **Lagged Association**: Lagged Spearman rank correlation with shuffled permutation null and Benjamini-Hochberg FDR correction.
- **Forecast Baselines**: Rolling-origin evaluation of `naive`, `drift`, and `seasonal_naive` baselines, stored for claims scoring.
- **Decomposition**: Additive trend + seasonal + residual decomposition gated on at least two full cycles.

## Worked Examples
*(Reserved for user-supplied worked examples.)*
