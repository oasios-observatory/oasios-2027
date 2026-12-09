---
document: OASIOS Simulation Assumptions
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# OASIOS Simulation Assumptions

**Important:** Simulated trajectories are exploratory quantitative scenarios conditional on explicit structural assumptions, **not** statements about guaranteed future outcomes. All model parameters are versioned in `config/simulation_models.yaml` with a named author and either a literature/dataset citation or an explicit `"assumption"` tag.

---

## 1. System-Dynamics Model (`sd_v1.0`)

Integrates quarterly (`dt_years = 0.25`) over `horizon_years` (default `10.0` years):

1. **Compute (`compute_log10_flops`, `log10_FLOPs`):** Logistic-damped growth toward `compute_saturation_log10_flops`, scaled by `compute_growth_rate_per_year` and investment multiplier.
2. **Algorithmic Efficiency (`algorithmic_efficiency_log10`, `log10_multiplier`):** Linear cumulative log10 progress at `algo_efficiency_gain_per_year`.
3. **Investment (`investment_usd_billions`, `USD_billions/year`):** Compounded growth at `investment_growth_rate` (capped at `2000.0` USD billions/year).
4. **Capability (`capability_index`, `0..100`):** Monotonic logistic mapping of effective compute (`compute_log10_flops + algorithmic_efficiency_log10`) bounded to `[0.0, 100.0]`.
5. **Electricity Demand (`electricity_demand_twh`, `TWh/year`):** Derived from compute scale via `kwh_per_1e25_flops` (linked to `data_centre_electricity_demand` when adequate).

### Parameter Table (`sd_v1.0`)

| Parameter | Default | Range | Unit | Basis / Author |
| --- | --- | --- | --- | --- |
| `horizon_years` | `10.0` | `1.0..30.0` | `years` | assumption (OASIOS Research Team) |
| `dt_years` | `0.25` | `0.1..1.0` | `years` | assumption (OASIOS Research Team) |
| `initial_compute_log10_flops` | `25.5` | `22.0..28.0` | `log10_FLOPs` | Epoch AI notable models (OASIOS Research Team) |
| `compute_growth_rate_per_year` | `0.45` | `0.0..1.0` | `log10_FLOPs/year` | Epoch AI historical doubling (OASIOS Research Team) |
| `initial_algo_efficiency_log10` | `0.0` | `-1.0..2.0` | `log10_multiplier` | assumption (OASIOS Research Team) |
| `algo_efficiency_gain_per_year` | `0.30` | `0.0..1.0` | `log10_multiplier/year` | Epoch AI algo efficiency (OASIOS Research Team) |
| `initial_investment_usd_billions` | `50.0` | `1.0..500.0` | `USD_billions/year` | assumption (OASIOS Research Team) |
| `investment_growth_rate` | `0.25` | `-0.2..0.8` | `1/year` | assumption (OASIOS Research Team) |
| `compute_saturation_log10_flops` | `29.5` | `26.0..33.0` | `log10_FLOPs` | assumption (OASIOS Research Team) |
| `kwh_per_1e25_flops` | `5.0` | `0.5..50.0` | `TWh/year` | assumption (OASIOS Research Team) |

---

## 2. Agent-Based Race Model (`abm_v1.0`)

Simulates `n_actors` competing actors (`2..12`, default `4`) over quarterly steps:

- Each actor starts near `initial_compute_log10_flops` with small deterministic seed-derived heterogeneity and advances compute/efficiency proportional to `competition_intensity * (1 - safety_investment_share)`.
- Tracks `frontier_capability_index` (`0..100`), `mean_capability_index` (`0..100`), `frontier_compute_log10_flops` (`log10_FLOPs`), and `safety_ratio` (`0..1`).

---

## 3. Calibration & Indicator Comparison Policy

- Default runs are labeled **`uncalibrated`**.
- Any run whose parameters are adjusted against observed data must be explicitly labeled **`calibrated`** and report fit statistics (`n`, `rmse`, `mae`, `bias`).
- Only indicators with `adequacy_status` in `('adequate', 'marginal')` are used for empirical comparison.
