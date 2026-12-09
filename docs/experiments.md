---
document: experiments
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# Designing and Running Experiments

This page explains how to set up an OASIOS experiment so that its results can be interpreted. For the steps in the interface, see `docs/USER_GUIDE.md`. For the reasoning behind the methods, see `docs/methodology.md`. For terms, see `docs/GLOSSARY.md`.

An **experiment** is a recorded run with a name, method, seed, settings and the scenarios it produced. A **study** is a planned set of experiments that answers a question. The difference matters: single runs show what the system can produce, and only a planned study with enough samples can say whether two methods or settings really differ.

---

## 1. Quick start

```bash
python main.py run --method speculative --count 5 --seed 42 --name first-run --cold
python main.py dashboard
```
Open **Scenarios** to read the results, and **Experiments** to see the run record.

Add `--dry-run` to any `run` command to see the plan without generating anything.

---

## 2. The three methods

| Method | What it does | Use it to |
|---|---|---|
| `speculative` | Random sampling of parameters across the allowed space | Map the possibility space without evidence |
| `evidence_based` | Samples parameters, then shifts them using linked signals through the influence model | See the effect of the evidence **under the influence model's rules** |
| `genetic` | Evolves a population of parameter sets using fitness (novelty, diversity, consistency, plausibility, strategic significance) | Find varied, coherent configurations |

**Important.** Evidence-based scenarios differ from speculative ones partly because of the authored influence rules. A difference is not proof that evidence matters in the real world.

---

## 3. Settings that matter

| Setting | Where | What it does | Advice |
|---|---|---|---|
| **Seed** (`--seed`) | CLI, **Base random seed** | Fixes the random choices. Each scenario uses `seed + index` | Always record it. Use fixed seed lists in a study |
| **Count** (`--count`) | **Scenario count** (1–20 in the UI) | Scenarios per run | Use the CLI for larger runs |
| **Model** | **Ollama model** | The language model that writes the narrative | Use a pinned digest for any study. Do not mix models |
| **Cold start** (`--cold`) | **Cold start (keep_alive=0)** | Unloads the model after each call | Use it for comparable timing and memory |
| **Min relevance** (`--min-relevance`) | **Min signal relevance** | Only signals above this relevance are used | Evidence-based runs only |
| **Max signals** (`--max-signals`) | **Max signals** | How many signals shape one parameter set | Evidence-based runs only |
| **Classification** (`--classification`) | Signal classification filter | Restrict to one signal category | Useful for ablations |
| **Population size**, **Generations** | Genetic runs | Search size | Larger values take longer |
| **Snapshot** (`--snapshot`) | CLI | Load signals from a frozen corpus | Use it so a study can be repeated |
| **Consistency matrix** (`--consistency-matrix`) | CLI | Sample only matrix-compatible parameter combinations | Record the version |
| **Multi-ASI** (`--multi-asi`, `--strata`) | CLI | Turn on the multi-ASI parameters and sampling quotas | Results use a different schema version and are excluded from default analyses |

---

## 4. Planning a study

Write the plan **before** you run anything, and save it (for example in `docs/` or alongside your results).

### Step 1: Question and comparison
State one question. Examples:
- Do evidence-based scenarios differ from speculative ones in horizon distribution?
- Does turning the influence model off change the parameters?
- Does the consistency matrix reduce diversity?

### Step 2: Conditions
List each condition, for example: *speculative*, *evidence-based (influence on)*, *evidence-based (influence off)*.

### Step 3: Fixed settings
Record, for every condition: seeds, model name and **digest**, prompt version, influence-model version and settings, consistency-matrix version, schema version, signal filters, and the **snapshot ID**.

### Step 4: Sample size
- At least **30 scenarios per condition**. Fewer means *exploratory*.
- At least **20 seeds** for effect-size comparisons of the influence model.
- Use the **same seeds** across conditions you want to compare.

### Step 5: Metrics
Decide in advance what you will measure. Examples: normalized parameter distributions, diversity, coherence under the matrix, contradiction rate, archetype shares. Use normalized parameters so units do not dominate.

### Step 6: What counts as no effect
State what you will report if there is no difference. A result of "no measurable effect" is a result.

### Step 7: Do not tune on the result
Do not adjust thresholds, weights, methods or filters after you have seen the results you plan to report.

---

## 5. Running a study

1. Create (or choose) a **snapshot** so the signal set is fixed: `python main.py snapshot create --label study-1`.
2. Run each condition with the same seed list and model digest:
   ```bash
   python main.py run --method speculative --count 30 --seed 1000 --name study1-spec --cold --snapshot <ID>
   python main.py run --method evidence_based --count 30 --seed 1000 --name study1-evid --cold --snapshot <ID> --min-relevance 0.5 --max-signals 5
   ```
3. Check the run records on **Experiments**: status, seed, counts of well-formed and rejected scenarios.
4. Analyze: **Analysis** page, or
   ```bash
   python main.py analyze --snapshot <ID>
   python main.py stats --baseline speculative
   ```
5. Generate a report: `python main.py report --section full --snapshot <ID>`. Keep the provenance header with the results.

Runs take time. A 4B model on a CPU may need minutes per scenario. Genetic runs repeat generation many times. Start small, check, then scale.

---

## 6. Reading the results

### Check these first
- **How many scenarios are well-formed?** Rejected or failed runs can hide a problem. Zero rejections across many checks can mean the validators are too lenient, so read some scenarios.
- **Which models and digests?** Pinned or `latest`. Different models are reported separately.
- **Reviewed-only or full corpus?** Unreviewed signals are excluded by default.
- **Is anything labeled exploratory or insufficient?**

### Methods comparison
- Compare **distributions of normalized parameters**, with confidence intervals, and give n.
- The **possibility-space coverage** and **archetype** counts describe the generator's output. They do not say how likely any archetype is.
- A speculative scenario set is not "neutral". Its distribution reflects the parameter ranges and sampling rules.

### The evidence sensitivity study
- It compares each signal category against an influence-off baseline.
- A deterministic shift shows up as an effect with no variance. Effect size and intervals appear as *n/a*. Do not rank by effect size in that case.
- Large effects usually mean the influence model's constants are large, not that the evidence is strong.
- Always say whether the result is reviewed-only or full corpus, and how many scenarios and seeds it used.

### Genetic runs
- **Fitness** includes novelty and diversity that depend on the current population and an archive, so best fitness can fall across generations. Use the **fixed-objective score** to judge progress.
- Steering toward empty regions changes the search. Do not compare steered and unsteered runs.
- Plausibility and strategic significance are authored heuristics.

### Narratives
- Narratives can repeat names, themes and wild cards, and can contradict their parameters. Read a sample.
- A narrative that disagrees with its parameter set (for example, `verified_corrigible` described as unverified) is a validation gap, not an insight.

---

## 7. Common designs

### A. Speculative versus evidence-based
Same seeds, same model, same snapshot. Report the difference in normalized parameter distributions with intervals. Say that the evidence effect follows the influence model.

### B. Influence ablation
Run evidence-based with: influence off, deltas only, overrides on, and a strength sweep (0, 0.25, 0.5, 1.0). Use 20 or more seeds per condition. This shows which part of the model produces the effect.

### C. Source effect
Compare reviewed-only against the full corpus. Same seeds and snapshot. Differences show how much unreviewed sources matter.

### D. Consistency matrix
Same seeds with and without `--consistency-matrix`. Compare coherence and diversity, and report the cost in diversity.

### E. Multi-ASI configurations
Use `--multi-asi` with the sampling quotas, a pinned model and fixed seeds. Compare configuration cells. Quotas determine how many scenarios fall in each cell, so shares do not show likelihood.

### F. Releases
For scheduled refreshes, use `python main.py refresh` from a named snapshot and compare releases with `release-compare`. If settings changed between releases, differences are not attributed to the world.

---

## 8. Reproducing an experiment

Every scenario records: seed, method, model name and digest, prompt version and hash, sampling parameters, influence-model version, matrix and schema versions, snapshot, code revision (or "unavailable") and validation history. To repeat a run:
1. Use the same snapshot, seed, model digest and settings.
2. Compare **parameter sets** exactly. Compare narratives loosely, because model output can differ across hardware.
3. For a full export, use `python main.py export` and follow `docs/REPRODUCING.md`.

---

## 9. Experiment hygiene

- Give runs meaningful names (for example `study1-evid-influence-off`). Avoid default names.
- Keep exploratory runs and study runs apart (separate databases, or clear names).
- Do not delete failed runs. Mark and explain them.
- Do not edit stored scenarios or parameters.
- Record the plan, the snapshot ID and the model digest in your notes.
- Report every condition you ran, including the ones that showed nothing.
- Do not describe scenario counts as probabilities.

---

## 10. Reporting checklist

State in any write-up:
1. The question and the planned comparison.
2. Conditions, seeds, and sample sizes per condition.
3. Model name and digest, prompt, influence-model, matrix and schema versions.
4. The snapshot and the signal filter (reviewed-only or full corpus).
5. Metrics, intervals, and the status (exploratory or confirmatory).
6. The assumptions the result depends on.
7. What the study cannot show.
---

## 11. Snapshots, Multi-ASI, Composition, Refresh, and Report Types

- **Snapshots (`--snapshot SNAPSHOT_ID`):** Pin `run`, `analyze`, and `report` to an immutable corpus snapshot created via `python main.py snapshot create`.
- **Multi-ASI (`--multi-asi`, `--strata`):** Opt in to schema `2.0` multi-system stratified parameter sampling during `python main.py run --multi-asi --strata config/multi_asi_strata.yaml --dry-run`.
- **Composition (`python main.py compose`):** Preview parent-scenario composition with `python main.py compose --dry-run --arity 2 --limit 5 --seed 42`, or execute with `--apply --model-digest <digest>` once `config/composition.yaml` is approved.
- **Scheduled Refresh (`python main.py refresh`):** Defaults to `--dry-run`; pass `--snapshot SNAPSHOT_ID --execute` to run a digest-pinned, snapshot-frozen refresh.
- **Report Types (`python main.py report --type`):** Choose `monitoring`, `study`, or `full` (and `--include-multi-asi` to include schema `2.0` multi-ASI scenarios in comparative sections).
