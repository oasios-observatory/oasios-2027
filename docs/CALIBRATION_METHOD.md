---
document: OASIOS Claims Calibration and Scoring Method
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# OASIOS Claims Calibration and Scoring Method

**Pre-registration notice:** This methodology document was written before inspecting any empirical claim scores on the OASIOS database. Scoring definitions, baselines, bin widths, and minimum-sample gates are fixed here and must not be altered after viewing results.

---

## 1. Scope & Exclusion Rules

Only claims in `forecast_claims` with a binary resolution in `claim_resolutions` are eligible for probabilistic scoring:

1. **Unresolved claims (`open`, `due`)** are excluded. The scoring report states the exact count of excluded unresolved claims.
2. **Non-binary resolutions (`ambiguous`, `unresolvable`)** are excluded from Brier and log scores. Their counts are reported separately.
3. **Append-only corrections:** `claim_resolutions` is append-only. Scoring always uses the **latest** resolution row (`ORDER BY resolved_at ASC, rowid ASC`, last entry), while retaining and listing the full correction history (`supersedes_id` chain) in the report.
4. **Claims without probabilities (`predicted_probability IS NULL`):** Excluded from Brier and log scores; evaluated separately using **hit or miss** only (comparing `predicted_outcome` direction against `latest_resolution.outcome`), with `n` reported.

---

## 2. Proper Scoring Rules (Binary Outcomes)

For each resolved probabilistic claim $i \in \{1, \dots, N\}$ with stated probability $p_i \in [0, 1]$ and binary outcome $y_i \in \{0, 1\}$ (`occurred` $= 1$, `did_not_occur` $= 0$):

- **Brier Score** (lower is better; $0.0$ is perfect, $0.25$ corresponds to $p_i = 0.5$):
  $$\text{BS} = \frac{1}{N} \sum_{i=1}^{N} (p_i - y_i)^2$$

- **Log Score** (negative log-likelihood; lower is better):
  $$\text{LS} = -\frac{1}{N} \sum_{i=1}^{N} \left[ y_i \ln(\tilde{p}_i) + (1 - y_i) \ln(1 - \tilde{p}_i) \right], \quad \tilde{p}_i = \operatorname{clip}(p_i, 10^{-6}, 1 - 10^{-6})$$

---

## 3. Baselines and Skill Scores

Every scored set is compared against four reference baselines on the exact same $N$ resolved probabilistic claims:

1. **`50_percent` ($p_{\text{ref}} = 0.5$):** Uniform $0.5$ baseline ($\text{BS}_{0.5} = 0.25$, $\text{LS}_{0.5} = \ln 2 \approx 0.6931$).
2. **`base_rate`:** Empirical outcome frequency $\bar{y} = \frac{1}{N}\sum_{i=1}^N y_i$ across the scored set (or per-claim `baseline_value` when `baseline_method == 'base_rate'` and $0 \le \text{baseline\_value} \le 1$).
3. **`naive_extrapolation`:** Per-claim `baseline_value` when `baseline_method == 'naive_extrapolation'` and $0 \le \text{baseline\_value} \le 1$; otherwise defaults to $0.5$ with fallback coverage reported.
4. **`last_value`:** Per-claim `baseline_value` when `baseline_method == 'last_value'` and $0 \le \text{baseline\_value} \le 1$; otherwise defaults to $0.5$ with fallback coverage reported.

For each baseline $b$ with score $S_b > 0$, the **Skill Score** is:
$$\text{SS}_b = 1 - \frac{S_{\text{model}}}{S_b}$$
where $\text{SS}_b > 0$ indicates improvement over baseline $b$, $\text{SS}_b = 0$ indicates parity, and $\text{SS}_b < 0$ indicates worse performance than the baseline.

---

## 4. Reliability Table, Plot & Minimum-Sample Gate

- **Binning:** Stated probabilities are partitioned into $K$ equal-width bins on $[0, 1]$ (default $K = 10$: $[0.0, 0.1), \dots, [0.9, 1.0]$).
- **Per-bin statistics:** Each non-empty bin reports count $n_k$, mean stated probability $\bar{p}_k$, observed frequency $\bar{y}_k$, and 95% **Wilson score confidence intervals** $(\text{ci\_low}, \text{ci\_high})$.
- **Uncertainty label:** All confidence intervals are labeled *"conditional on the model structure, which is assumed"*.
- **Minimum-sample gate:** A reliability curve and calibration plot are **refused** when $N < \text{min\_resolved\_for\_curve}$ (default `20`, configurable). In that case the API and report return `"insufficient data"` and omit the curve, while still reporting $N$, exclusion counts, and a small-$n$ warning.

---

## 5. Slicing and Provenance Separation

Scores and sample sizes (`n`) are reported separately for:

- **`assessed_by`:** `llm` claims are always scored separately from `human_expert` and `external_forecast` claims.
- **Claim type (`baseline_method` / `epistemic_status`):** e.g., `base_rate`, `naive_extrapolation`, `last_value`.
- **Time horizon:** Days between `created_at` and `resolution_date` bucketed into `<30d`, `30-90d`, and `>90d`.
- **Linked archetype:** Grouped by `archetype` (or `unlinked`).
