---
document: user_guide
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---
 
# OASIOS User Guide
 
This guide shows how to use OASIOS day to day, in the dashboard and on the command line. Terms in **bold** are defined in `docs/GLOSSARY.md`. For the reasoning behind the methods, see `docs/methodology.md`. For setup, see `docs/installation.md`.
 
**Button and page names** in this guide match the interface. If a label differs in your version, the page guide at the top of each page is the authority.
 
---
 
## 1. What OASIOS is, and how to read it
 
OASIOS builds structured scenarios about possible futures with artificial superintelligence, keeps track of the evidence behind them, monitors indicators over time, and lets you register short-term claims that can be checked against what happens.
 
Five rules for reading anything it shows you:
 
1. **A scenario is a possibility, not a prediction.** It has no probability.
2. **"Well-formed" means it passed the checks.** It does not mean accurate or likely.
3. **Evidence influence is an assumption.** Evidence-based scenarios are shaped by authored rules, so differences from speculative ones partly reflect those rules.
4. **Indicator alignment is not probability.** It is evidence status per archetype, and several can align at once.
5. **Look for the label.** Results marked *Exploratory*, *marginal data*, *insufficient data* or *conditional on the model structure* are weaker than they look.
 
---
 
## 2. The dashboard at a glance
 
Start it with `python main.py dashboard` (see section 12). Pages are in the left sidebar under **Navigation**. Every page begins with a short guide explaining its purpose and controls.
 
| Page | What it is for |
|---|---|
| **Dashboard** | Overview counts, integrity audit, recent experiments. **Refresh Overview** reloads it. |
| **Setup Checklist** | Guided 8-step readiness checklist with **Open** navigation buttons to each prerequisite page. |
| **Experiments** | Create and run an experiment (speculative, evidence-based or genetic) and browse results. |
| **Scenarios** | Browse generated scenarios, filter by method, model, horizon and takeoff speed, and read the narratives. |
| **Signals** | Collect and browse signals, see classification, sources, coverage and alerts. |
| **Evolution** | Run and inspect genetic experiments: fitness trajectories and lineage. |
| **Analysis** | Comparisons, archetypes, possibility-space coverage and the evidence sensitivity study. |
| **Claims** | Register, resolve and review short-horizon claims. |
| **World Indicators** | Indicators, their observations, freshness and adequacy. |
| **Hypotheses** | Causal hypotheses behind the influence model, signposts and claims. |
| **Consistency Matrix** | The human-rated table of which parameter values can coexist. |
| **Trends** | Trend detection on indicators and coverage-adjusted signal series. |
| **Time-Series Workbench** | Immutable series definitions, adequacy audit, pre-registered analysis plans, and six statistical recipes (`docs/TIMESERIES_GUIDE.md`). |
| **Signposts** | Indicators defined for each archetype, and indicator alignment. |
| **Review & Releases** | Review triggers, corpus snapshots and release export. |
| **Stress Test** | Wild-card perturbations and robustness profiles per archetype. |
| **Source Governance** | The source registry and human review of sources. |
| **Elicitation** | Expert panels and rounds. |
| **Knowledge Graph** | Entities mentioned in signals and scenarios. |
| **Backtesting** | Replays of past snapshots against later data. |
| **Simulation** | Simple numeric models of scenario trajectories. |
| **Multi-ASI** | Multi-ASI strata coverage, Consistency Matrix v2 status, dry-run stratified/composition plans, and narrative audits. |
| **Help & Docs** | Offline documentation viewer, section search, glossary, page guides, and version metadata. |
 
The sidebar also has a **PDF Report Export** panel for generating reports.
 
---
 
## 3. First-time setup checklist
 
Do these once, in this order.
 
1. **Install and start OASIOS** (`docs/installation.md`) and run `python main.py health --check-ollama`.
2. **Review your sources** on **Source Governance** (section 5). Nothing runs on schedule until a source is reviewed.
3. **Collect signals** from reviewed sources (section 4).
4. **Schedule weekly collection** (section 6). Time series cannot be recovered later, so start early.
5. **Check indicators:** on **World Indicators**, click **Collect Active Indicators**, then **Evaluate Adequacy & MDC** (section 7).
6. **Register your first claims** (section 9). Claims only count if registered before outcomes are known.
7. **Create a snapshot** on **Review & Releases** with **Create Corpus Snapshot**.
8. **Run a small experiment** to check that the model works (section 8).
 
---
 
## 4. Collect signals
 
**What it does.** Pulls records from external sources into the signal store, with classification, relevance, evidence type and credibility.
 
**In the dashboard (Signals page):**
1. Open **Signals**.
2. Choose the source and query, and set the maximum number of items.
3. Click **Scrape & Ingest Signals**.
4. Read the result and check coverage and open alerts on the same page.
5. To add a feed to the list of presets, use **Add Feed to Presets**.
 
**On the command line:**
```bash
python main.py scrape --source arxiv --query "AI alignment" --max-items 25
python main.py collect --all-reviewed          # reviewed sources only
python main.py coverage --weeks 8
python main.py alerts --status open
```
 
**Things to know**
- `scrape` can take `--allow-unreviewed` for a one-off look. Signals collected that way are tagged `unreviewed` and left out of default analyses.
- `collect` takes **only reviewed, non-excluded** sources and has no unreviewed option.
- Excluded sources can never be collected.
- Collected signals show their **taxonomy category**, **relevance score**, **classification confidence** and **evidence type**. A large `unclassified` share means the classifier is missing items, so check it before trusting category-level results.
 
**How to read the Signals page**
- **Source breakdown** shows where signals come from. One dominant source means a skewed picture.
- **Corroborated** counts stories reported by more than one independent source. Zero means no confirmation across sources.
- **Open alerts** mean a source returned nothing, failed, or changed volume sharply. Fix them before reading trends.
 
---
 
## 5. Review a source (Source Governance)
 
**What it does.** Records that a named person has read a source's terms and decided how it may be used. Only reviewed sources run on schedule.
 
**Steps**
1. Open **Source Governance**.
2. Select a source.
3. Open its terms page (use the terms URL in the registry or `docs/CONNECTOR_TERMS_CHECKLIST.md`) and read it. Check: licence, whether automated collection is allowed, rate limits, whether metadata and full text may be stored, whether use in machine-learning or analysis pipelines is restricted, and attribution requirements.
4. Enter your name as the reviewer and tick the confirmations that apply.
5. Set the **access class** (`OPEN`, `CONDITIONAL` or `EXCLUDED`) and whether metadata and full text are allowed.
6. Click **Save Human Review**.
7. To undo, click **Reset to Unreviewed**.
 
**Guidance**
- Choose `OPEN` only if reuse is clearly allowed. If a key, non-commercial limit or other condition applies, choose `CONDITIONAL`.
- Record the terms URL and licence in the registry notes so the review can be checked later. If the form does not offer a field for them, add them to the registry files.
- A source that is public is not necessarily open. A public API does not prove the content is openly licensed.
- Review dates expire. Re-review about every six months.
 
---
 
## 6. Schedule collection
 
The dashboard cannot schedule jobs by itself, because it only runs while it is open. Use your operating system.
 
1. Test by hand: `python main.py collect --all-reviewed`.
2. Check `python main.py coverage --weeks 4` and `python main.py alerts --status open`.
3. Set up a weekly job with cron, systemd or Windows Task Scheduler. Examples are in `docs/scheduling.md`. A typical cron line:
   ```
   0 3 * * 0 cd /path/to/OASIOS && .venv/bin/python main.py collect --all-reviewed >> logs/scheduled_collect.log 2>&1
   ```
4. Each week, check coverage and alerts (5 minutes).
5. Each month, create a snapshot (section 10).
 
The machine must be on at the scheduled time. On laptops, use a scheduler that runs missed jobs after wake-up.
 
---
 
## 7. Indicators and adequacy
 
**What it does.** Indicators are the structured quantities (compute, benchmark scores, regulatory counts and so on) that trends, signposts and claims are built on.
 
**Steps (World Indicators page)**
1. Click **Collect Active Indicators** to fetch new observations from reviewed sources.
2. Click **Evaluate Adequacy & MDC** to check whether each indicator has enough usable data.
3. Read the table: number of observations, history, missing and revision rates, **adequacy** (`adequate`, `marginal` or `insufficient`) and the **minimum detectable change**.
 
**On the command line**
```bash
python main.py indicators list
python main.py indicators collect
python main.py indicators freshness
python main.py indicators adequacy --all
python main.py indicators backfill --indicator <ID>     # reviewed sources with public history
```
 
**How to read adequacy**
- `insufficient`: trend detection and signposts will not run on it. Wait for more data, or backfill history if the source publishes it.
- `marginal`: usable, but every result is labeled.
- `adequate`: usable.
- A trend smaller than the **MDC** will never be reported. That is intentional.
- Quarterly or annual indicators may stay `insufficient` for a long time.
 
---
 
## 8. Run an experiment
 
**What it does.** Generates scenarios and stores them with full provenance.
 
**In the dashboard (Experiments page)**
1. Open **Experiments**.
2. Enter an **Experiment name** (use a meaningful one, not the default).
3. Choose a **Generation method**:
   - `speculative`: random sampling, no evidence.
   - `evidence_based`: shaped by linked signals through the influence model. Set **Min signal relevance**, **Max signals** and the signal classification filter.
   - `genetic`: set **Population size** and **Generations**.
4. Set the **Base random seed** and **Scenario count** (1 to 20).
5. Choose the **Ollama model** (use a pinned model for any study) and leave **Cold start (keep_alive=0)** on for comparable runs.
6. Add an optional description, then click **Run Experiment**. For genetic runs on the **Evolution** page, click **Run Genetic Experiment**.
 
**On the command line**
```bash
python main.py run --method speculative --count 5 --seed 42 --name baseline-spec --cold
python main.py run --method evidence_based --count 5 --seed 42 --min-relevance 0.5 --max-signals 5 --name evidence-run
python main.py run --method genetic --population-size 12 --generations 5 --seed 42 --name genetic-run
python main.py run --method speculative --count 5 --dry-run     # print the plan, change nothing
```
 
**Tips**
- Same seed and settings give the same parameter sets. Narratives can differ slightly across hardware.
- Use `--dry-run` to check what will happen.
- `--snapshot <ID>` loads signals from a frozen snapshot. `--consistency-matrix <VERSION>` samples only matrix-compatible combinations. `--multi-asi` turns on the multi-ASI block.
- See `docs/experiments.md` for designing a proper comparison.
 
---
 
## 9. Claims
 
**What it does.** A claim is a short-term, checkable statement you register before the outcome is known, so the system can later be scored.
 
### Writing a good claim
Every claim needs: a measurable **indicator**, a **numeric threshold with unit and direction**, a **resolution date** at least 7 days ahead (best 3 to 12 months), a **resolution source** you can read on that date, a **predicted outcome**, an optional **probability**, and a **baseline**. Claims are never taken from scenario narratives. Read `docs/CLAIMS_PROTOCOL.md` for the rules.
 
Good example: "The top reported score on benchmark X exceeds 80% by 2027-06-30, per the public leaderboard." Weak example: "AI will get much better soon."
 
### Register a claim in the dashboard (Claims page)
1. Open **Claims** and expand **Add or Resolve Claim (Interactive)**.
2. In the **Register New Claim** tab enter the **Claim text**, **Resolution date (YYYY-MM-DD)**, **Probability (0.0-1.0)** and **Author**.
3. Click **Register Claim**.
 
The form is a short version. For a fully structured claim (indicator, threshold, unit, direction, source, baseline), use the command line.
 
### Register on the command line
```bash
python main.py claims add \
  --title "Benchmark X top score exceeds 80%" \
  --indicator "Benchmark X best reported score" \
  --threshold-value 80 --threshold-unit "%" --threshold-direction ">=" \
  --resolution-date 2027-06-30 \
  --resolution-source "https://example.org/leaderboard" \
  --predicted-outcome occurred --predicted-probability 0.6 \
  --baseline-method last_value --baseline-value 72 \
  --assessed-by human_expert --created-by "your name"
python main.py claims list
python main.py claims due
```
 
### Resolve a claim
- **Dashboard:** open the **Resolve Due/Open Claim** tab, select the claim, choose the outcome, enter the **Evidence URL or dataset** and **Recorded by**, and click **Append Resolution**.
- **Command line:** `python main.py claims resolve <claim_id> --outcome occurred --source-url <URL> --recorded-by "your name"`.
- Outcomes: `occurred`, `did_not_occur`, `ambiguous`, `unresolvable`.
 
### Rules
- A claim cannot be edited after it is saved. A resolution cannot be overwritten. A correction is a new row.
- Spread your probabilities across the range. If every claim is at 90%, calibration cannot be measured.
- Fifteen claims is a start. Scoring needs about thirty resolved.
- Score resolved claims with `python main.py claims score`.
 
---
 
## 10. Snapshots and releases (Review & Releases)
 
**Corpus snapshot.** A frozen, hashed copy of the corpus. Create one each month.
- **Dashboard:** click **Create Corpus Snapshot**.
- **Command line:** `python main.py snapshot create --label 2026-12`, then `snapshot list` and `snapshot verify`.
 
**Review triggers.** Click **Evaluate Review Triggers** to list changes (a trend that survives correction, a signpost status change) that need a human decision. Accept or dismiss each with a note. A trigger never starts generation.
 
**Releases.** A scheduled refresh generates scenarios from a named snapshot with fixed settings, so releases can be compared:
```bash
python main.py refresh --snapshot <ID> --config config/refresh.yaml            # dry run (default)
python main.py refresh --snapshot <ID> --config config/refresh.yaml --execute
python main.py release-compare <old_release> <new_release>
```
Click **Export Latest Release (PROV)** to export a provenance bundle. The comparison report says when settings changed between releases and does not attribute those differences to the world.
 
---
 
## 11. Analysis pages
 
### Analysis (comparisons, archetypes, sensitivity)
- **Archetypes** group similar scenarios. Read the method, the number of clusters and how it was chosen, and any note about small clusters.
- **Possibility-space coverage** counts occupied cells in a stated grid. It is coverage of the generator's output, not of reality.
- **Evidence sensitivity study** compares each signal category against an influence-off baseline.
  - A bar means "this category shifts that parameter under the influence model's rules". It does not mean evidence matters in the real world.
  - If the effect has no variance, the report shows *n/a* for intervals and effect size.
  - Check the label *Exploratory* and the number of scenarios and seeds.
  - Look at **dead signals** and **dead categories**.
 
### Trends
1. Open **Trends** and click **Run Trend Detection**.
2. Read results in two separate sections: **world signals** (indicators and coverage-adjusted signals) and **tool diagnostics** (generator and fitness).
3. Each trend shows its method, sample size, interval, adequacy label and whether it survives correction. *Insufficient data* and *below detectable change* are normal results.
 
### Hypotheses
- Add a proposed hypothesis with **Add Proposed Hypothesis**. A person must supply a mechanism and rationale before **Activate Hypothesis**. Use **Retire Hypothesis** when it no longer applies.
- **Run Association Test** checks a lagged correlation between two indicators. It shows association, not causation.
- The page lists influence deltas with no active hypothesis, meaning assumptions that have not been reviewed.
 
### Consistency Matrix
- Rate whether pairs of parameter values can coexist and click **Save Matrix Rating**. Give a reason for every pair that is not `consistent`, and record who rated it.
 
### Signposts
- Click **Evaluate Active Signposts**. Each signpost shows `triggered`, `not_triggered`, `uncertain` or `insufficient_data`.
- **Indicator alignment** is shown per archetype. It is not a probability, it is not normalized across archetypes, and several archetypes can align at once.
- Signposts that fit every archetype appear separately as non-discriminating.
 
### Stress Test
- Click **Run Wild-Card Stress Test** to apply documented perturbations and see which archetypes stay coherent.
 
### Knowledge Graph
- **Preview KG Extraction (Dry-Run)** shows what would be extracted. **Extract & Save Mentions** saves them. **Approve Mention** or **Reject Mention** handles uncertain matches. Mentions made by a model are tagged and need review.
 
### Elicitation
- **Create Panel**, then add members and questions in the **Add Member** and **Add Question** tabs, open or close rounds in **Open / Close Round**, and use **Submit Response**. Language-model panelists are flagged as not independent of each other.
 
### Backtesting
- **Run Backtest (Dry-Run)** shows the plan. **Run & Save Backtest** stores it. Results appear only if snapshots and observations exist for the as-of dates. Zero evaluated outcomes means there was nothing to test yet.
 
### Simulation
- **Run Simulation (Dry-Run)** and **Run & Save Simulation**. Outputs are "model output under assumptions" and are labeled uncalibrated unless fitted. Parameters without a source note are flagged.
 
---
 
## 12. Reports
 
- **Dashboard:** open the **PDF Report Export** panel in the sidebar, choose the scope, and export.
- **Command line:**
  ```bash
  python main.py report --section full --output reports/full.pdf
  python main.py report --section scenarios_detail --limit 10 --method evidence_based
  python main.py report --section signals_detail --classification capability_scaling
  ```
- Reports default to **reviewed-only** signals. Use `--allow-unreviewed` for a full-corpus comparison.
- Reports refuse to run from a working tree with uncommitted changes unless you pass `--allow-dirty`, so results can be traced to a commit.
- Page 1 shows the **provenance header**: commit, database hash, model cohort, signal filter, snapshot and integrity audit. Always include it when sharing a report.
 
---
 
## 13. Checking your work
 
Before relying on a result, check:
 
1. **How many?** Fewer than 30 scenarios per condition means exploratory.
2. **Which sources?** Reviewed-only or full corpus. What share is `unclassified`?
3. **Which model?** Pinned digest or `latest`. Were different models mixed?
4. **What changed?** Compare the influence-model, matrix, prompt and schema versions between runs.
5. **What does it depend on?** An assumed influence rule, a human-rated matrix, a hypothesis you wrote.
6. **Is it a trend or a collector change?** Look at coverage and source events.
7. **Is a label missing?** If a chart looks too clean, check for *marginal*, *insufficient* or *conditional* notes.
 
---
 
## 14. Troubleshooting
 
| Symptom | Likely cause and fix |
|---|---|
| Dashboard does not start | Check `pip install`, run `python main.py dashboard --port 8502` for another port |
| "No models" in the Experiments page | Ollama is not running or no model is installed. Run `ollama serve` and `ollama pull Gemma3:4b`, then `python main.py health --check-ollama` |
| A source is refused | It is unreviewed or excluded. Review it on **Source Governance** |
| Collection returns nothing | Check `python main.py alerts --status open` and `coverage` |
| "Insufficient data" in Trends | The indicator has too few observations. This is a result, not an error |
| Empty pages for claims, hypotheses, signposts | Nothing has been registered yet. These need a human to write them |
| Report refuses to run | Uncommitted changes. Commit, or add `--allow-dirty` for a private draft |
| Different narratives with the same seed | Model output can differ across hardware. Compare parameter sets, not text |
| Schema error after an update | Back up the database, then check that migrations ran (see `docs/installation.md`) |
 
---
 
## 15. Command cheat sheet
 
```bash
python main.py health [--check-ollama]
python main.py dashboard [--port 8501]
python main.py scrape --source arxiv --query "..." --max-items 25
python main.py collect --all-reviewed
python main.py coverage --weeks 8
python main.py alerts --status open
python main.py snapshot create|list|verify|export
python main.py indicators list|show|collect|freshness|adequacy|backfill
python main.py run --method speculative|evidence_based|genetic --count N --seed S [--dry-run]
python main.py analyze
python main.py stats
python main.py trends run|list
python main.py signposts ...
python main.py hypotheses list|show|add|activate|retire|link|test
python main.py claims add|list|show|resolve|due|score
python main.py triggers ...
python main.py refresh --snapshot ID [--execute]
python main.py release-compare A B
python main.py wildcards ...
python main.py kg ...
python main.py backtest ...
python main.py elicit ...
python main.py external-forecasts ...
python main.py simulate ...
python main.py compose --dry-run
python main.py export ...
python main.py api
python main.py report --section full
```
Add `--help` to any command for its options.
 

---

## 16. Setup Checklist

Open **Setup Checklist** in the sidebar to see live completion checks across eight readiness steps (health check, source reviews, signal collection, weekly collection coverage, indicator collection & adequacy, claims registration, corpus snapshot, and first experiment). Each item displays its current status and an **Open** button to jump to the corresponding page.

---

## 17. Multi-ASI

Open **Multi-ASI** to work with schema `2.0` multi-system configurations (`docs/MULTI_ASI_PROTOCOL.md`, `docs/COMPOSITION.md`):

- **Strata Quota Coverage & Quota Editor:** Inspect observed counts (`schema_version == "2.0"`) vs. `min_count` targets in `config/multi_asi_strata.yaml`. Use **Save Strata Quotas** (requires editor's name and confirmation; warns when `min_count < 30`).
- **Consistency Matrix v2:** View deduplicated unique pair counts (`607` total) and export unrated `multi_asi` pairs via **Download Unrated Multi-ASI Pairs (CSV)**.
- **Stratified & Composition Dry-Run Planners:** Use **Preview Stratified Plan (Dry-Run)** and **Preview Composition Plan (Dry-Run)** without writing to the database.
- **Narrative Audits:** Run **Run Qualitative Narrative Audit** and **Run Multi-ASI Narrative Audit** to check for qualitative-word vs. numeric-parameter mismatches and entity-count consistency.

---

## 18. Time-Series Workbench

Open **Time-Series Workbench** for pre-registered time-series analysis (`docs/TIMESERIES_GUIDE.md`). The workflow follows seven steps:

1. Formulate a **question**.
2. Select or create an immutable **series definition** (`retrospective` vs. `real_time`).
3. **Audit** observation count, gaps, adequacy, MDC, and structural caution flags.
4. Select a **recipe** (Growth & Doubling Time, Change Points, Growth-Curve Comparison, Lagged Association, Forecast Baselines, or Decomposition).
5. Save a SHA-256-hashed **analysis plan** (runs without a plan are labeled `exploratory, unplanned`).
6. **Run** the recipe and inspect null/baseline comparisons.
7. **Record** the run with acting person's name and confirmation, or use **Practice Mode** on synthetic data.

---

## 19. Report Types and Findings

Generate PDF reports from the sidebar (**Generate PDF Report**) or CLI (`python main.py report`):

- `--type monitoring`: Operational monitoring report (dashboard, signals, indicators, trends, signposts, releases, workbench).
- `--type study`: Research study report (experiments, scenarios, evolution, analysis, claims, hypotheses, stress test, multi-ASI exploration).
- `--type full`: Complete observatory report across all sections.
- `--section`: Single-section or detail export (`full`, `dashboard`, `experiments`, `scenarios`, `signals`, `evolution`, `analysis`, `scenarios_detail`, `signals_detail`).

Every report begins with an **Executive Summary & Data-Quality Findings** section generated by the deterministic rule-based findings engine (`analysis/report_findings.py`, never an LLM). The same rule-based **Next Actions** panel appears on the **Dashboard** page.

---

## 20. Help & Docs

Open **Help & Docs** to browse all local `docs/*.md` files offline with section search (**Search documentation**). Tabs include:

- **Getting started** (`docs/USER_GUIDE.md`, `docs/installation.md`)
- **How-to guides** (`docs/USER_GUIDE.md`, `docs/experiments.md`, `docs/MULTI_ASI_PROTOCOL.md`)
- **Research workflows** (links to `docs/TIMESERIES_GUIDE.md` and `docs/USER_GUIDE.md` workflow sections)
- **Glossary** (`docs/GLOSSARY.md`)
- **Methodology** (`docs/methodology.md`)
- **All docs** (selector to read any file in `docs/`)
- **Page guides** (all 23 page guides with Purpose, How to Read, Limits, Workflow, Related Terms, and Controls)
- **About** (App version, Docs version, Schema version, DB path, and per-document `version` / `last_reviewed` staleness checks)
