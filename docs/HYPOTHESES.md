# OASIOS Causal Hypothesis Registry

The OASIOS causal hypothesis registry makes every assumed relationship in the system—influence-model deltas, categorical overrides, signposts, claims, and simulation parameters—explicit, versioned, and attributable to a named human author.

## 1. Writing a Hypothesis

Each hypothesis has a stable `hypothesis_key` and append-only `version` rows in `causal_hypotheses`:
- **Cause & Effect:** Typed as `indicator`, `signal_category`, `parameter`, or `event`, with a concrete `cause_ref` and `effect_ref`.
- **Direction & Expected Lag:** `increases`, `decreases`, `shifts`, or `unclear`, plus an optional numeric lag and unit (e.g., `2 months`).
- **Mechanism & Rationale:** A concrete explanation of *how* the cause influences the effect and *why* the assumed sign or magnitude is plausible.
- **Activation Rule:** A hypothesis cannot become `active` unless it has a **named human author** (not `unreviewed_import`), a non-empty `mechanism`, and a non-empty `rationale`.

## 2. Evidence Basis Levels

- **`assumption`:** A modeling prior or unverified heuristic (including all imported influence-model deltas from `parameter_engine/evidence_generator.py`).
- **`literature`:** Supported by published peer-reviewed or technical literature cited in `source_citation`.
- **`empirical_association`:** Supported by observed statistical association in OASIOS indicator data.

## 3. Why Association Tests Do Not Establish Causation

`analysis/hypothesis_tests.py` runs lagged Spearman rank correlations with permutation null distributions and Benjamini-Hochberg multiple-comparison correction across lags and hypotheses, gated by Session 5 indicator adequacy (`adequate` or `marginal` required).

Even when an association test returns `consistent`:
- **Confounding:** Shared external drivers (e.g., general capital investment or compute availability) can move both series together without a direct causal link.
- **Reverse or Simultaneous Causation:** Lagged correlations cannot rule out anticipation effects, feedback loops, or reporting lags.
- **Model Dependence:** All intervals and p-values are conditional on the chosen lag range and permutation null model.

Therefore, every test result is explicitly labeled **`association, not causation`** and informs hypothesis review rather than proving causal structure.
