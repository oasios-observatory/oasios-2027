---
document: OASIOS Trend Detection Methodology & Safeguards
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# OASIOS Trend Detection Methodology & Safeguards

This document specifies the trend detection methods, default parameters, statistical safeguards, and known limits used in `analysis/trend_detection.py`.

## 1. Series Builders

1. **World Indicator Series:** Built from `indicator_observations` by taking the latest revision (ordered by `fetched_at`) for each distinct `(period_start, period_end)`.
2. **Coverage-Adjusted Signal Series:** Built by dividing category item counts per `(source_id, iso_week)` by total collected items for that `source_id` in that `iso_week`. **Raw signal counts are never used as a trend series.** Any `source_events` (query changes, connector updates, registry changes) occurring in those weeks are attached and marked on charts.
3. **Tool Health Series (Separate):** Operational series tracking generator fitness, well-formed yield, and narrative theme concentration, kept strictly separate from World Signals.

## 2. Adequacy Gating & MDC

Before any trend method runs on a world indicator, its latest `indicator_adequacy` record is checked:
- **`insufficient`:** Returns `"insufficient data"` and runs **no** trend method.
- **`marginal`:** Runs the methods and attaches the label **`"marginal data"`** to every output row, database record, dashboard row, and report entry.
- **MDC Comparison:** Every detected slope is compared against the indicator's Minimum Detectable Change (`mdc_value` per year). Any change smaller than `mdc_value` is labeled **`"below detectable change"`** and is never reported as a trend.

## 3. Methods & Defaults

- **Minimum Series Length:** `min_length = 20` points. Shorter series return `"insufficient data"`.
- **Slope Test (Reference Method):** Theil-Sen median slope (units per year) with the two-sided Mann-Kendall rank test (`alpha = 0.05`) and bootstrap 95% confidence intervals (`n_bootstrap = 200`, `seed = 42`).
- **Change-Point Detection:** Binary segmentation over mean-shift variance reduction with penalty `2.0 * log(n) * sigma^2` and minimum segment size `5`.
- **Burst Detection:** Compares a recent sliding window (`recent_window = 4`) against an explicit preceding baseline window (`baseline_window = 12`) using robust MAD z-scores (`z_threshold = 2.5`).

## 4. Safeguards & Uncertainty

- **Null Model:** Each tested series is evaluated against `n_null = 200` shuffled permutation copies to report the empirical false-positive rate (`null_false_positive_rate`).
- **Multiple-Comparison Correction:** Benjamini-Hochberg FDR adjustment (`p_value_adjusted`) is applied across all series tested in a single run.
- **Coverage Resampling:** For coverage-adjusted signal series, items are resampled within each `(source_id, iso_week)` (`n_cov_boot = 200`) to capture sampling uncertainty from source coverage.
- **Model Conditionality:** All uncertainty intervals are labeled **`conditional on the model structure`**.

## 5. Limits

- Theil-Sen + Mann-Kendall assumes roughly monotonic change; non-monotonic reversals can cancel out in global slope tests (which is why binary segmentation and burst windows are reported alongside it).
- Permutation nulls assume exchangeability under the null and do not model autocorrelation.
- Thresholds are fixed a priori and must not be tuned on live corpus outcomes.

## CLI and UI Entry Points

- **CLI:** `python main.py trends run` executes safeguarded trend detection across world indicators and coverage-adjusted signal series; `python main.py trends list` displays stored runs.
- **UI:** Open the **Trends** page to inspect World Signals separately from Tool Health & Collection Diagnostics, and run trend detection with acting-person confirmation.
- **Safeguard:** Every trend output keeps world signals and collection diagnostics in separate tables and charts.
