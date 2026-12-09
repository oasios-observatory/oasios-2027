---
document: OASIOS World Indicators Reference
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# OASIOS World Indicators Reference

World indicators track structured, time-stamped empirical quantities about AI compute, capabilities, adoption, energy, and governance—distinct from article counts or internal tool diagnostics.

Every observation is **append-only** in `indicator_observations`: revised figures are appended as new rows with a new `content_hash`, never overwriting earlier observations.

## Governance Rule

An indicator may be collected **only** when its `source_id` is marked `reviewed: true` and `access_class: OPEN` in `config/source_registry.json` and `source_registry`. Indicators pointing to unreviewed sources remain `blocked_until_reviewed` with no active connector.

## Indicator Catalogue

1. **`training_compute_notable_models`** (`log10_FLOPs`, monthly, source: `epoch_ai`)
   - **Definition:** Frontier/median training compute of newly released notable AI models.
   - **Licence:** Epoch AI Notable Models dataset (CC-BY; `blocked_until_reviewed`).
   - **Limits & Revisions:** Compute estimates for proprietary models carry ~0.3–0.5 order-of-magnitude uncertainty and are restated retroactively as Epoch AI updates hardware utilization or parameter disclosures (typically 1–2 revisions per quarter).

2. **`notable_models_per_quarter`** (`models/quarter`, quarterly, source: `epoch_ai`)
   - **Definition:** Count of newly released notable AI systems per calendar quarter.
   - **Licence:** Epoch AI Notable Models dataset (CC-BY; `blocked_until_reviewed`).
   - **Limits & Revisions:** Recent quarters suffer inclusion lag (models added 1–3 months after release), causing upward restatements in subsequent quarters.

3. **`benchmark_scores`** (`percent`, quarterly, source: `stanford_ai_index`)
   - **Definition:** Top reported scores on fixed public evaluation suites (e.g., SWE-bench Verified, GPQA).
   - **Licence:** Stanford AI Index / public benchmark reports (`blocked_until_reviewed`).
   - **Limits & Revisions:** Contamination, harness changes, and evaluation-subset updates can shift comparability across versions; restated when benchmark maintainers issue errata.

4. **`inference_price_per_million_tokens`** (`USD_per_1M_tokens`, monthly, source: `epoch_ai`)
   - **Definition:** Lowest published API price per million output tokens at a reference capability tier.
   - **Licence:** Public provider pricing / Epoch AI (`blocked_until_reviewed`).
   - **Limits & Revisions:** List prices exclude enterprise volume discounts and cached-input tiers; restated rarely unless historical reference tiers are recalibrated.

5. **`binding_ai_regulatory_acts_per_month`** (`acts/month`, monthly, source: `eur_lex`)
   - **Definition:** Count of binding AI-related legislative or implementing acts published in the EU Official Journal per month.
   - **Licence:** EUR-Lex public domain (`blocked_until_reviewed`).
   - **Limits & Revisions:** Keyword/subject-code filtering can miss cross-sector acts (e.g., medical devices, finance); Official Journal publication dates are stable once issued.

6. **`data_centre_electricity_demand`** (`TWh/year`, quarterly, source: `eia`)
   - **Definition:** Reported regional electricity demand attributed to data centres.
   - **Licence:** U.S. EIA public domain (`blocked_until_reviewed`).
   - **Limits & Revisions:** Utilities often aggregate data-centre load with commercial/industrial classes; preliminary monthly/quarterly estimates are routinely restated 1–2 quarters later.

7. **`ai_patent_filings_per_month`** (`filings/month`, monthly, source: `uspto`)
   - **Definition:** Monthly patent applications or grants in AI/ML CPC classes.
   - **Licence:** USPTO Open Data public domain (`blocked_until_reviewed`).
   - **Limits & Revisions:** Patent applications have an 18-month publication lag from filing date, so recent monthly counts are systematically revised upward over 18+ months.

8. **`publicly_announced_compute_cluster_sizes`** (`H100_equivalents`, quarterly, source: `epoch_ai`)
   - **Definition:** Accelerator capacity (H100-equivalents) of newly announced AI compute clusters.
   - **Licence:** Epoch AI Compute Clusters dataset (CC-BY; `blocked_until_reviewed`).
   - **Limits & Revisions:** Announced capacity often differs from delivered/operational capacity and deployment timelines slip; restated as facility details become public.


## Adequacy & Minimum Detectable Change (MDC)

Before running trend detection on any world indicator, `analysis/adequacy.py` evaluates whether the available series in `indicator_observations` can support reliable trend inference.

### How MDC Is Computed
1. **Detrend & Resample:** Using distinct period observations (ordered by `fetched_at` so later revisions replace earlier values), the evaluator fits a Theil-Sen median slope and computes residual noise (`noise_level`).
2. **Power Simulation:** With a fixed, recorded random seed (`mdc_seed`), it runs `mdc_runs` (default `2000`) bootstrap simulations of the residual noise plus candidate linear trends (`unit per year`) and applies the two-sided Mann-Kendall test at significance `mdc_alpha` (default `0.05`).
3. **Smallest Detectable Slope:** Binary search finds the smallest linear trend (`mdc_value`) detected at `mdc_power` (default `0.80`). Backfilled rows (`backfilled=1`) are counted separately from real-time observations (`backfilled=0`). Seasonality is tested only when at least two full cycles are present; otherwise it is recorded as `not testable`.

### Limits of MDC
- Assumes the reference method (Theil-Sen slope with Mann-Kendall test) and roughly linear change over the observed horizon.
- Does not account for structural breaks, regime shifts, or correlated autocorrelation beyond residual resampling.

### Reading Adequacy Statuses
- **`adequate`:** Meets all minimum observation, history-length, missing-rate, revision-rate, and MDC power thresholds.
- **`marginal`:** Close to a threshold (within 10%) or the total MDC over the observed history exceeds 50% of the series' observed range—treat any trend signal with caution.
- **`insufficient`:** Below minimum observations or history, above maximum missing or revision rates, or no MDC could be found within the simulation range.
