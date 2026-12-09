---
document: Multi-ASI Exploration Experiment Protocol (Draft for Human Approval)
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# Multi-ASI Exploration Experiment Protocol (Draft for Human Approval)

**Status:** Draft — for human approval before running any experiments.  
**Epistemic scope:** Outputs from this protocol are exploratory descriptions of a sampled scenario set, conditional on the consistency matrix, prompt template, and language model. They do **not** represent likelihoods or probabilities of any configuration.

## 1. Purpose
Compare single-system (`one`), multipolar (`two_to_three`), and fragmented (`many`) ASI configurations under matched conditions:
- Identical corpus `snapshot_id`
- Identical pinned `model_name` and `model_digest` (no `latest` tag)
- Identical `random_seed` schedule across cells
- Fixed consistency matrix version (`config/consistency_matrix_v2.yaml`, only after human rating of all `unrated` pairs)
- Versioned prompt template (`prompts/multi_asi_narrative_v1.txt`, `multi_asi_v1.0`)

## 2. Configuration Cells and Minimum Sample Size
Cells are defined in `config/multi_asi_strata.yaml`. Each cell requires **`n >= 30`** scenarios generated under the same seed list:
1. `single_system_baseline`: `number_of_asis=one`, all companion fields `not_applicable`.
2. `multipolar_competitive`: `number_of_asis=two_to_three`, `capability_distribution=roughly_equal`, `inter_asi_alignment=partial`, `inter_asi_interaction=competitive`, `control_structure=independent`.
3. `many_mixed_ecosystem`: `number_of_asis=many`, `capability_distribution=power_law`, `inter_asi_alignment=misaligned`, `inter_asi_interaction=mixed`, `control_structure=independent`.

## 3. Matched Controls
Comparison refuses to run unless:
- Every cell shares the exact same `snapshot_id`.
- Every cell shares the exact same `model_digest`.
- Every cell shares the exact same `seeds` set.
- Every cell contains at least `30` scenarios (`--min-per-cell 30`).

## 4. Metrics Reported per Cell and Pairwise
1. **Parameter-space diversity:** Mean pairwise Gower distance and effective archetypes (`analysis/diversity.py`).
2. **Matrix coherence:** Share of scenarios passing `ConsistencyMatrix.evaluate_parameters` under the pinned matrix version.
3. **Narrative contradiction rate:** Share of scenarios flagged by `ConsistencyValidator` (`MULTI_ASI_CARDINALITY_MISMATCH` or `MULTI_ASI_CONTRADICTION`).
4. **Normalized parameter distributions:** Mean and standard deviation of `[0, 1]`-normalized continuous parameters (`embed_parameters`).
5. **Pairwise effect sizes:** Mean differences and Cohen's $d$ with fixed-seed bootstrap 95% confidence intervals and sample size $n$.

## 5. Null-Difference Reporting Rule
If no statistically or substantively distinguishable difference is observed across cells (i.e., all pairwise bootstrap 95% CIs for diversity, coherence, contradiction rate, and normalized parameter means span `0`, and $|d| < 0.20$):
- Explicitly report **"No detectable difference across sampled configuration cells under current assumptions (95% bootstrap CIs include zero)"**.
- Do **not** post-hoc subset parameters, change seeds, or re-interpret noise as a regime difference.
- Report exact sample sizes $n$, CIs, and matrix/prompt/model identifiers alongside the null result.
