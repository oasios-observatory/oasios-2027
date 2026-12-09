---
document: OASIOS Step 19 Experimental Protocol
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# OASIOS Step 19 Experimental Protocol

**Status: DRAFT FOR HUMAN APPROVAL**
**Model:** `Gemma3:4b` (digest-pinned via Ollama `/api/tags` or `/api/show`; `latest` forbidden)
**Runner:** `tools/run_pinned_step19.py` (CPU-only, `--cold` / `keep_alive=0`, resumable)

---

## 1. Hypotheses

- **H1 (Distribution Narrowing):** `evidence_based` generation narrows continuous parameter dispersion (smaller IQR / SD) relative to `speculative` generation under matched seeds.
- **H2 (Monotonic Strength Response):** Increasing `evidence_influence.strength` across `0.0 -> 0.25 -> 0.50 -> 1.0` produces a monotonic increase in normalized parameter shift `|delta / range|` relative to the `strength=0.0` baseline.
- **H3 (Overrides vs. Deltas Only):** Enabling `categorical_overrides=True` shifts categorical regime modes relative to `deltas_only` (`categorical_overrides=False`).
- **H4 (Genetic Exploration):** `genetic` search (`pop=6`, `gen=2`) achieves higher fitness or explores underexplored regions not reached by `speculative` or `evidence_based` runs.
- **H0 (Null Hypothesis):** No statistically distinguishable difference in normalized parameter shifts, dispersion, or regime distributions between conditions after controlling for seed and model digest.

---

## 2. Experimental Conditions (`n >= 30` Scenarios per Condition)

| Condition | Method | `influence_enabled` | `categorical_overrides` | `strength` | Target `n` |
| --- | --- | --- | --- | --- | --- |
| `speculative` | `speculative` | N/A | N/A | N/A | 30 |
| `evidence_influence_on_overrides_off` | `evidence_based` | `True` | `False` | `1.0` | 30 |
| `evidence_deltas_only` | `evidence_based` | `True` | `False` | `1.0` | 30 |
| `evidence_overrides_on` | `evidence_based` | `True` | `True` | `1.0` | 30 |
| `evidence_strength_0` | `evidence_based` | `True` | `False` | `0.0` | 30 |
| `evidence_strength_025` | `evidence_based` | `True` | `False` | `0.25` | 30 |
| `evidence_strength_050` | `evidence_based` | `True` | `False` | `0.5` | 30 |
| `evidence_strength_100` | `evidence_based` | `True` | `False` | `1.0` | 30 |
| `genetic` | `genetic` | N/A (`pop=6, gen=2`) | N/A | N/A | 30 |

---

## 3. Fixed Seeds & Execution Controls

- **Seeds:** `1000, 1001, ..., 1029` (30 fixed integer seeds, paired across all conditions).
- **Cold Execution:** `--cold` (`keep_alive=0`) is mandatory for deterministic seeded replay and 16 GB RAM stability.
- **Resumability:** `--resume` skips seeds already persisted and validated under the same `experiment_id` and pinned `model_version`.
- **Digest Pinning:** `tools/run_pinned_step19.py` queries Ollama at startup and **refuses to run** if the digest is missing, empty, or `latest`. Every persisted scenario records the exact `sha256:...` digest in `scenarios.model_version`.

---

## 4. Metrics

- **Primary Effect Size:** Cohen's *d* and normalized parameter shift `delta / parameter_range` (using `_DEFAULT_NUMERIC_BOUNDS` in `genetic_algorithm/fitness.py`) on all 16 numeric parameters.
- **Uncertainty & Significance:** 95% bootstrap confidence intervals (`bootstrap_ci`) and two-sided permutation *p*-values (`permutation_test`) on paired seed differences.
- **Categorical & Diversity Metrics:** Shannon entropy, modal regime shifts, silhouette-selected archetype coverage (`analysis/archetype_analysis.py`), and `evidence_direction` (`supports`, `against`, `unclear`) shares.
- **Operational & Validation Metrics:** Validation pass rate, deterministic repair count, LLM correction count, and inference latency per scenario.

---

## 5. Exploratory vs. Confirmatory Thresholds

- **Confirmatory:** Requires `n >= 30` validated scenarios per compared condition, all sharing the same pinned `model_version` digest, using only `reviewed` signals (or explicitly labeled `full_corpus` sensitivity with `reviewed_only` reported alongside).
- **Exploratory:** Any cohort with `n < 30` pinned scenarios, any run using `model_version='latest'`, or any subset analysis on unreviewed/conditional sources must be explicitly labeled **Exploratory** in reports and UI views.

---

## 6. Zero-Effect Reporting Rule

If observed effects are zero or indistinguishable from baseline:
1. Report the exact mean deltas, normalized deltas, 95% bootstrap CIs spanning zero, and permutation *p*-values without post-hoc filtering or outcome switching.
2. Do **not** tune `_CLASSIFICATION_DELTAS` or influence weights to manufacture an effect after observing Step 19 results.
3. Document zero-effect findings as evidence that the current rule-based signal-to-parameter mapping does not materially shift the tested parameters under the reviewed corpus.
