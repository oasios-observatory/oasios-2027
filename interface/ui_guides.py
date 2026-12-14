"""Centralized page instructions, element explanations, and active-control guidelines."""

from __future__ import annotations

from typing import Any

PAGE_GUIDES: dict[str, dict[str, Any]] = {
    "setup": {
        "purpose": "Read-only operational readiness checklist showing counts, status (not "
        "started / in progress / done), and direct links to each workflow page.",
        "elements": [
            "**Checklist Rows**: Tracks reviewed sources with evidence, last "
            "collection run, corpus snapshots, indicator observations & adequacy, "
            "claims, active hypotheses, signposts, and open alerts."
        ],
        "filters": [
            "**None**: Displays live counts across the active SQLite database."
        ],
        "active_guidelines": [
            "**Open <Page>**: Navigates directly to the relevant page to "
            "complete or review that step."
        ],
        "how_to_read": "Read each row's status ('not started', 'in progress', 'done') and "
        "summary counts from top to bottom.",
        "limits": "Shows operational readiness counts only; it cannot evaluate scientific "
        "quality or model accuracy.",
        "related_terms": [
            "Reviewed source",
            "Snapshot",
            "Adequacy",
            "Claim",
            "Hypothesis",
        ],
        "workflow": "Start here -> complete Source Governance -> collect signals/indicators -> "
        "freeze Snapshot -> review Claims and Signposts.",
    },
    "overview": {
        "purpose": "System health summary, recent scenario-generation runs, and operational "
        "collection diagnostics across the active SQLite database.",
        "elements": [
            "**Top Metrics & Resource Telemetry**: Total experiments, well-formed "
            "scenarios, ingested signals, evolution generations, and live CPU/RAM "
            "usage.",
            "**Recent Experiments Table**: Most recent runs with "
            "`generation_method`, `status`, and creation timestamp.",
            "**Tool Health (Weekly Coverage & Open Alerts)**: Operational "
            "scraper/collector diagnostics kept strictly separate from empirical "
            "World Indicators.",
            "**Database Integrity Report & Cleanup**: Checks for stale "
            "pending/running runs and orphaned records.",
        ],
        "filters": [
            "**Sidebar Navigation & Database/Model Controls**: Switch pages, inspect "
            "active database path, and check Ollama connection status."
        ],
        "active_guidelines": [
            "**Refresh Overview / Check Health**: Read-only diagnostics; "
            "Refresh reloads counts/telemetry and Check Health verifies "
            "database counts and local Ollama connectivity.",
            "**Inspect Database Integrity / Run Integrity Cleanup**: "
            "Inspect is read-only; Cleanup defaults to dry-run and creates "
            "a `.bak` backup before modifying SQLite when `Apply changes` "
            "is checked (requires acting person and confirmation).",
        ],
        "how_to_read": "Compare tool-health coverage and open alerts separately from "
        "scenario counts.",
        "limits": "Cannot show which scenario is more likely in the real world; counts "
        "reflect generator runs, not probabilities.",
        "related_terms": ["Well-formed", "Reviewed source", "Snapshot"],
        "workflow": "Setup Checklist -> Overview -> Experiments / Signals / Analysis.",
    },
    "experiments": {
        "purpose": "Browse past scenario-generation experiments, inspect validation "
        "pass/fail counts, and launch new local Ollama runs.",
        "elements": [
            "**Experiments Table**: One row per experiment showing "
            "`generation_method` (`speculative`, `evidence_based`, `genetic`), "
            "`status`, `random_seed`, `parameter_sets`, `scenarios_total`, "
            "well-formed and rejected scenario counts.",
            "**Ablations, Step 19 Confirmatory Runner & Model Check**: Tabs for "
            "`Model Smoke Test`, `Cold-Start Ablation`, and `Pinned Step 19`.",
        ],
        "filters": [
            "**Filter by method**: Narrows the table to a single generation "
            "pathway or `all`.",
            "**Filter by status**: Narrows to `pending`, `running`, `completed`, "
            "`failed`, or `cancelled`.",
        ],
        "active_guidelines": [
            "**Create & Run Experiment -> Run Experiment**: Requires a "
            "running local Ollama server with the selected model "
            "installed. Writes a new experiment, parameter sets, and "
            "well-formed/rejected scenarios to SQLite. Keep `Cold start "
            "(keep_alive=0)` checked for reproducible CPU-only memory "
            "cleanup, and fix `Base random seed` when comparing "
            "methods.",
            "**Run Model Smoke Test**: Verifies local Ollama model "
            "availability without writing to SQLite.",
            "**Run Ablation Cell (--cold) / Run Step 19 Condition**: "
            "Step 19 defaults to dry-run; live writes require acting "
            "person's name and confirmation (disabled on demo DB).",
        ],
        "how_to_read": "Compare generation_method, random_seed, and well-formed vs. "
        "rejected counts per experiment.",
        "limits": "Cannot assess external validity; well-formed means only that "
        "structural, semantic, and consistency checks passed.",
        "related_terms": ["Well-formed", "Influence model"],
        "workflow": "Signals -> Experiments -> Scenarios -> Analysis.",
    },
    "scenarios": {
        "purpose": "Filter, compare, and read generated ASI scenarios alongside their "
        "structured parameters, linked signals, and validation history.",
        "elements": [
            "**3 Scenario Charts**: Check Status by Method (well-formed / rejected "
            "/ draft), Target Horizon Distribution by Method (box/strip with n), "
            "and Narrative Depth vs. Linked Signals.",
            "**Scenarios Table**: Filterable by Experiment, Method, Check Status, "
            "Multi-ASI Scope, Schema Version, and the five `multi_asi` fields "
            "(`not specified` when absent).",
            "**Strategic Configuration Inspector**: Shows the five `multi_asi` "
            "fields, system names found in the narrative, composed parents/rule "
            "(if composed), matrix version, and entity-count check.",
        ],
        "filters": [
            "**Experiment / Method / Check Status / Multi-ASI Scope**: Filter the "
            "table and charts to a specific cohort (`all`, `multi_asi_only`, "
            "`single_asi_only`).",
            "**Multi-ASI & Schema Filters**: Filter by `schema_version` (`1.0`, "
            "`2.0`) and each of the five `multi_asi` fields.",
            "**More Search Parameters**: Keyword/title/ID search, `takeoff_speed`, "
            "horizon bounds, minimum linked signals, and `random_seed`.",
        ],
        "active_guidelines": [
            "Read-only exploration page; no database writes occur here."
        ],
        "how_to_read": "Inspect structured parameters alongside narrative arcs and linked "
        "signal provenance.",
        "limits": "Scenarios are imagined explorations under stated assumptions, not "
        "predictions.",
        "related_terms": ["Well-formed", "Influence model"],
        "workflow": "Experiments -> Scenarios -> Consistency Matrix / Review & Releases.",
    },
    "signals": {
        "purpose": "Inspect ingested weak signals, source corroboration, emerging signal "
        "trends, and optionally trigger reviewed-source scraping.",
        "elements": [
            "**Classification, Source & Relevance/Confidence Charts**: Breakdown of "
            "stored signals by topic, source, and classifier confidence.",
            "**Emerging Signal Trends & Weak-Signal Analytics**: Volume/momentum "
            "rankings and auditable signal-strength scores.",
            "**Source Coverage & Corroboration Report**: Shows independent source "
            "support and potential redundancy.",
            "**Signals Table & Tool Health**: Individual signal records (filtered) "
            "plus operational collector alerts.",
        ],
        "filters": [
            "**Classification / Source / Relevance / Search Filters**: Narrow the "
            "Signals Table and summary charts by topic, source, minimum relevance, or "
            "keyword."
        ],
        "active_guidelines": [
            "**Run Signal Scraper -> Scrape & Ingest Signals**: Only "
            "scrapes sources marked `reviewed=true` and `OPEN` in "
            "Governance unless explicitly overridden via CLI. Respects "
            "per-source rate limits and writes new signals to SQLite.",
            "**Add Feed to Presets**: Appends a custom RSS/Atom feed URL to "
            "local presets (`config/feeds.json`)—verify the source's Terms "
            "of Service on the Governance page first.",
        ],
        "how_to_read": "Check review_status_at_collection and relevance/confidence scores "
        "before using signals downstream.",
        "limits": "Signal counts reflect collection volume and connector coverage, not "
        "real-world event frequency.",
        "related_terms": ["Reviewed source", "Influence model"],
        "workflow": "Source Governance -> Signals -> Snapshot -> Experiments / Analysis.",
    },
    "evolution": {
        "purpose": "Inspect multi-generation genetic algorithm runs (fitness progression, "
        "rank, parent lineage) and launch new evolutionary searches.",
        "elements": [
            "**Generation Trajectory Table & Chart**: Best and mean fitness across "
            "generations for the selected genetic experiment.",
            "**Individuals Table**: Ranked candidate parameter sets with "
            "`fitness`, `parameter_set_id`, `parent_1_id`, and `parent_2_id`.",
        ],
        "filters": [
            "**Genetic Experiment Selector**: Chooses which persisted `genetic` "
            "experiment to inspect."
        ],
        "active_guidelines": [
            "**Run Genetic Evolution Experiment**: Requires local Ollama. "
            "Evolves parameter sets using tournament selection, "
            "crossover, and mutation, then generates narratives for top "
            "candidates. Set `Population size`, `Generations`, and `Base "
            "random seed` before clicking Run."
        ],
        "how_to_read": "Track fitness curves across generations while inspecting parameter "
        "diversity.",
        "limits": "Evolutionary fitness measures internal structural/diversity objectives, "
        "not real-world plausibility.",
        "related_terms": ["Well-formed", "Influence model"],
        "workflow": "Experiments -> Evolution -> Scenarios -> Analysis.",
    },
    "analysis": {
        "purpose": "Compare cohorts (`speculative`, `evidence_based`, `genetic`), inspect "
        "parameter deltas, novelty rankings, scenario archetypes, and evidence "
        "sensitivity.",
        "elements": [
            "**Cohort Summary & Numeric Parameter Deltas**: Effect sizes and "
            "distribution shifts relative to the selected baseline method.",
            "**Signal -> Scenario Links**: Traces how collected signals map to "
            "parameter shifts.",
            "**Top Novel Parameter Configurations & Scenario Archetypes**: K-means "
            "clusters in normalized `[0, 1]` parameter space plus possibility-space "
            "empty regions.",
            "**Evidence Sensitivity Study, Claim Registry Gate & Descriptive "
            "Stats**: Shows how switching influence strength affects parameters and "
            "audits confirmatory readiness (`n >= 30`).",
        ],
        "filters": [
            "**Baseline Method / Experiment / Baseline Mode**: Selects the reference "
            "cohort (`speculative` by default) for delta and novelty comparisons."
        ],
        "active_guidelines": [
            "Read-only analytical page; use identical seeds and snapshots "
            "when interpreting cross-method deltas."
        ],
        "how_to_read": "Check sample size (n >= 30 per condition) and model-digest pinning "
        "before interpreting comparisons.",
        "limits": "Exploratory comparisons with n < 30 cannot support confirmatory claims; "
        "archetype shares are not probabilities.",
        "related_terms": ["Well-formed", "Influence model", "Indicator alignment"],
        "workflow": "Scenarios -> Analysis -> Claims / Hypotheses.",
    },
    "governance": {
        "purpose": "Review Terms of Service, license terms, and access classes (`OPEN`, "
        "`CONDITIONAL`, `EXCLUDED`) for external data sources before allowing "
        "collection.",
        "elements": [
            "**Governance Metrics & Source Registry Table**: Displays every "
            "configured source's `access_class`, `reviewed` status, `license`, "
            "`metadata_allowed`, `full_text_allowed`, and `rate_limit_seconds`.",
            "**Registry Audit Panel (Read-Only)**: Lists reviewed sources with "
            "missing `terms_url`, empty `notes`, or contradictory `OPEN` / "
            "conditional-or-non-commercial licenses, with CSV export.",
            "**Collection Control Panel**: Shows last run time and days since "
            "last run per source (banner after >8 days) plus copyable `cron` and "
            "Windows Task Scheduler commands.",
        ],
        "filters": [
            "**Select Source**: Chooses which source entry to inspect or sign off "
            "in the Human Source Review form."
        ],
        "active_guidelines": [
            "**Human Source Review -> Save Human Review**: Persists a "
            "signed review to `config/source_registry.json`, "
            "`config/sources.yaml`, and SQLite. Requires acting reviewer "
            "name, valid `http(s)` `terms_url`, `license`, "
            "`rate_limit_seconds > 0`, `notes`, all three checklist "
            "boxes, and confirmation.",
            "**Reset to Unreviewed**: Reverts the selected source to "
            "unreviewed status (requires acting person and "
            "confirmation).",
            "**Run all reviewed now**: Executes collection strictly on "
            "reviewed `OPEN` sources (no `allow_unreviewed` option; "
            "requires acting person and confirmation).",
        ],
        "how_to_read": "Verify every reviewed source has a valid http(s) Terms URL, "
        "license, rate limit, and review note.",
        "limits": "Human governance tracks legal/ToS permission and metadata scope, not "
        "scientific truth of the source.",
        "related_terms": ["Reviewed source", "Snapshot"],
        "workflow": "Source Governance -> Signals / World Indicators.",
    },
    "consistency": {
        "purpose": "Audit the versioned morphological consistency matrix of pairwise "
        "parameter ratings and see what share of the parameter space is "
        "excluded.",
        "elements": [
            "**Matrix Metrics**: Matrix version, total evaluated pairs, excluded "
            "parameter-space share, and count of existing inconsistent "
            "scenarios.",
            "**Rated Pairs Table**: Pairwise ratings (`consistent`, "
            "`conditional`, `inconsistent`) with human-authored `reason` "
            "explanations.",
        ],
        "filters": [
            "**Filter by rating**: Shows `inconsistent`, `conditional`, "
            "`consistent`, or `all` pairs.",
            "**Filter by reason text**: Substring search across rationale notes.",
        ],
        "active_guidelines": [
            "**Edit Consistency Matrix Rating -> Save Matrix Rating**: "
            "Updates `config/consistency_matrix.yaml` with a named "
            "human `rated_by` and date. `conditional` and "
            "`inconsistent` ratings require a non-empty `reason`."
        ],
        "how_to_read": "Inspect pairwise parameter ratings (`consistent`, `conditional`, "
        "`inconsistent`, `unrated`) across dimensions; unrated pairs must "
        "be rated by a human before running v2 generation.",
        "limits": "Matrix ratings encode domain consistency assumptions, not empirical "
        "probabilities or likelihoods of configurations.",
        "related_terms": ["Well-formed"],
        "workflow": "Consistency Matrix -> Scenarios / Experiments.",
    },
    "indicators": {
        "purpose": "Track empirical World Indicators (separate from Tool Health), data "
        "freshness, and statistical adequacy / Minimum Detectable Change (MDC).",
        "elements": [
            "**Indicators Summary Table**: Shows `source_id`, `unit`, "
            "`latest_value`, `observations_n`, `freshness`, `status`, `adequacy`, "
            "and `blocked_reason`.",
            "**Indicator Adequacy & MDC Table**: Evaluates sample size "
            "(`realtime`/`backfilled`), history span, missing/revision rates, and "
            "MDC power (`adequate`, `marginal`, `insufficient`).",
            "**Time-Series Line Charts**: Plotted automatically for indicators "
            "with recorded observations.",
            "**Backfill Indicator History**: Backfills historical observations "
            "from reviewed indicator sources.",
        ],
        "filters": [
            "All configured indicators are shown; indicators with unreviewed "
            "sources or `defined_by: pending` stay `blocked_until_reviewed`."
        ],
        "active_guidelines": [
            "**Collect Active Indicators / Evaluate Adequacy & MDC / "
            "Backfill Indicator**: Operates only on active, reviewed "
            "sources (never `blocked_until_reviewed`) and requires "
            "acting person's name and confirmation."
        ],
        "how_to_read": "Check observation count, freshness, and adequacy status (adequate "
        "/ marginal / insufficient) plus MDC.",
        "limits": "Insufficient or marginal indicators lack power to detect trends; MDC is "
        "conditional on assumed noise structure.",
        "related_terms": ["Adequacy", "MDC", "Reviewed source"],
        "workflow": "Source Governance -> World Indicators -> Trends / Signposts.",
    },
    "hypotheses": {
        "purpose": "Audit versioned causal hypotheses linking indicators, signal "
        "categories, parameters, and events, and spot unreviewed influence "
        "deltas or unlinked claims.",
        "elements": [
            "**Registered Hypotheses Table**: Versioned entries with `status` "
            "(`proposed`, `active`, `retired`, `refuted`), `author`, "
            "`evidence_basis`, `links`, and latest association test "
            "(`association, not causation`).",
            "**Unreviewed Influence Deltas Table**: Model assumptions lacking an "
            "`active` human-approved hypothesis.",
            "**Unlinked Claims Table**: Short-horizon claims not yet tied to a "
            "hypothesis.",
        ],
        "filters": ["Displays latest version per `hypothesis_key`."],
        "active_guidelines": [
            "**Manage Hypotheses (Add, Activate, Test)**: Propose new "
            "hypotheses (`proposed`), activate or retire them with a "
            "human reviewer name, or run lag-association tests "
            "(`association, not causation`)."
        ],
        "how_to_read": "Distinguish proposed vs. active hypotheses and inspect linked "
        "empirical tests.",
        "limits": "Consistent test results do not prove causation; adequacy of underlying "
        "indicators still constrains inference.",
        "related_terms": ["Hypothesis", "Adequacy", "Claim"],
        "workflow": "World Indicators -> Hypotheses -> Signposts.",
    },
    "trends": {
        "purpose": "View statistical trend evaluations with multiple-testing correction, "
        "keeping empirical World Signals strictly separate from internal Tool "
        "Health trends.",
        "elements": [
            "**World Signals Table**: Trend slope, conditional 95% CI, adjusted "
            "p-value (`p_adj`), `adequacy`, `mdc_value`, and `status_label` (`below "
            "detectable change`, `insufficient data`, etc.).",
            "**Tool Health Table**: Generator, fitness, and narrative-theme "
            "diagnostics.",
        ],
        "filters": [
            "Automatically partitioned by `scope` (`world_indicator` / "
            "`world_coverage_signal` vs. `tool_health`)."
        ],
        "active_guidelines": [
            "**Run Trend Detection**: Computes Mann-Kendall / Sen's slope "
            "and BH-FDR adjusted p-values across World Signals and Tool "
            "Health using the selected `Min series length`, `FDR alpha`, and "
            "`Random seed`."
        ],
        "how_to_read": "Read trend direction and magnitude alongside indicator adequacy and "
        "MDC thresholds.",
        "limits": "Short or noisy series can produce apparent trends that fall below the "
        "Minimum Detectable Change.",
        "related_terms": ["Adequacy", "MDC"],
        "workflow": "World Indicators -> Trends -> Signposts.",
    },
    "signposts": {
        "purpose": "Monitor indicator alignment per scenario archetype using pre-registered "
        "signposts linked to active hypotheses (never normalized into "
        "probabilities).",
        "elements": [
            "**Indicator Alignment by Archetype Table**: Independent alignment "
            "summary per archetype; multiple archetypes can align simultaneously.",
            "**Signpost Statuses Table**: Evaluates each signpost (`triggered`, "
            "`not_triggered`, `uncertain`, `insufficient_data`) with evidence "
            "value and confidence interval.",
            "**Non-Discriminating Signposts Table**: Signposts excluded from "
            "alignment summaries because they do not distinguish between "
            "archetypes.",
        ],
        "filters": [
            "Displays all registered signposts and their latest persisted "
            "evaluation."
        ],
        "active_guidelines": [
            "**Evaluate Active Signposts**: Evaluates all `active` "
            "signposts (requiring a human `defined_by`, `rationale`, and "
            "`active` `hypothesis_id`) and updates alignment summaries."
        ],
        "how_to_read": "Read per-archetype indicator alignment as independent evidence "
        "counts, not normalized weights.",
        "limits": "Indicator alignment is not probability or likelihood; non-discriminating "
        "signposts are excluded.",
        "related_terms": ["Indicator alignment", "Adequacy", "Hypothesis"],
        "workflow": "World Indicators / Hypotheses -> Signposts -> Review & Releases.",
    },
    "triggers": {
        "purpose": "Manage open review triggers, compare scenario releases (separating "
        "world/corpus changes from generator-setting changes), and export "
        "provenance bundles.",
        "elements": [
            "**Open Review Triggers Table**: Automated alerts raised when new "
            "signals/trends exceed configured thresholds.",
            "**Release Comparison Panel**: Compares two `scenario_releases` across "
            "corpus diffs, generator settings diffs, and three-part uncertainty.",
            "**Unified Review Queue & Corpus Snapshots / Export**: Pending human "
            "reviews and immutable snapshot IDs.",
            "**Snapshot Verify/Export, Bundle Verify & Release Refresh**: Integrity "
            "verification, JSON/PROV/RO-Crate export, and scheduled refresh.",
        ],
        "filters": [
            "**Select Release / Comparison Selectors**: Choose which release or pair "
            "of releases to compare."
        ],
        "active_guidelines": [
            "**Trigger, Snapshot & Export Actions**: Evaluate open review "
            "triggers, create a frozen corpus snapshot, or export a "
            "PROV-JSON bundle (requires acting person and confirmation).",
            "**Verify / Export Snapshot, Verify Bundle & Run Release "
            "Refresh**: Verify snapshot/bundle checksums read-only; "
            "Release Refresh defaults to dry-run and requires a frozen "
            "snapshot plus confirmation when writing.",
        ],
        "how_to_read": "Inspect open review triggers, frozen corpus snapshots, and release "
        "diffs.",
        "limits": "Triggers propose human review only; they cannot verify claims or trigger "
        "automatic scenario generation.",
        "related_terms": ["Snapshot", "Reviewed source", "Well-formed"],
        "workflow": "Signals -> Review & Releases (Snapshot) -> Analysis.",
    },
    "wildcards": {
        "purpose": "Inspect wild-card perturbation stress tests and see which scenario "
        "archetypes remain coherent or break under parameter shocks.",
        "elements": [
            "**Archetype Robustness Profile Table**: Share of coherent, "
            "conditional, and incoherent outcomes per archetype.",
            "**Perturbation Run Outcomes Table**: Individual shock results "
            "(`wildcard_id`, `coherence_status`, and exact `broken_pairs` "
            "reasons).",
        ],
        "filters": ["Displays the latest recorded `wildcard_run` batch."],
        "active_guidelines": [
            "**Run Wild-Card Stress Test**: Applies documented "
            "perturbations from `config/wildcards.yaml` in memory and "
            "persists coherence results (`coherent`, `conditional`, "
            "`incoherent`) without generating narratives."
        ],
        "how_to_read": "Compare baseline vs. shock-applied trajectories (`system_dynamics` "
        "or `agent_race`) to see sensitivity to extreme boundary events.",
        "limits": "Wildcard shocks are stylized stress-test assumptions, not calibrated "
        "probabilities or likelihoods of occurrence.",
        "related_terms": ["Influence model", "Well-formed"],
        "workflow": "Scenarios -> Stress Test -> Simulation.",
    },
    "knowledge_graph": {
        "purpose": "Visualize entity co-mentions across signals and scenarios, "
        "inspect registered entities, and review pending entity-mention "
        "candidates.",
        "elements": [
            "**Knowledge Graph Visualization**: Interactive entity network "
            "built from co-mentions (or entity fallback when mentions are "
            "sparse).",
            "**Registered Entities & Cross-Source Co-Mentions Tables**: "
            "Canonical entities (`config/entities.yaml`) and pairs "
            "co-occurring across sources.",
            "**Pending Mention Review Queue**: Candidate mentions awaiting "
            "human approval or rejection.",
        ],
        "filters": [
            "**Entity Search / Filter**: Narrows the signal/scenario evidence "
            "tables to signals and scenarios mentioning a specific entity."
        ],
        "active_guidelines": [
            "**Preview KG Extraction (Dry-Run)**: Scans signals in "
            "memory without writing to SQLite.",
            "**Extract & Save Mentions**: Persists extracted entity "
            "mentions to SQLite (`kg_mentions`) so they appear in "
            "the graph and review queue.",
            "**Approve Mention / Reject Mention**: Requires a "
            "`Reviewer` name; records human sign-off or rejection "
            "for the selected pending mention.",
        ],
        "how_to_read": "Trace entity mentions and co-occurrence links back to their "
        "source signals.",
        "limits": "Graph edges reflect extracted mentions in collected text, not "
        "verified causal relationships.",
        "related_terms": ["Reviewed source"],
        "workflow": "Signals -> Knowledge Graph -> Hypotheses.",
    },
    "backtesting": {
        "purpose": "Run and inspect as-of historical backtests that freeze signals at "
        "past cutoff dates to test parameter shifts without look-ahead "
        "leakage.",
        "elements": [
            "**Pre-Registered Backtest Plan Table**: Lists cutoff dates and "
            "target checks from `config/backtest_plan.yaml`.",
            "**Persisted Backtest Runs & Latest Run Outcomes Tables**: "
            "Historical runs with config hashes and per-cutoff evaluation "
            "results.",
        ],
        "filters": [
            "Automatically displays the pre-registered plan and latest persisted "
            "backtest outcomes."
        ],
        "active_guidelines": [
            "**Run Backtest (Dry-Run)**: Executes the pre-registered "
            "as-of checks in memory without writing to SQLite.",
            "**Run & Save Backtest**: Persists the deterministic "
            "backtest run and outcome rows to SQLite.",
        ],
        "how_to_read": "Compare historical indicators and signal snapshots against past "
        "model configurations.",
        "limits": "Backtesting checks historical consistency under assumptions, not "
        "future predictive accuracy.",
        "related_terms": ["Snapshot", "Adequacy", "Influence model"],
        "workflow": "World Indicators / Snapshot -> Backtesting -> Claims.",
    },
    "claims": {
        "purpose": "Track short-horizon, falsifiable claims, resolve due claims against "
        "observed outcomes, and compare calibration against external baseline "
        "probabilities.",
        "elements": [
            "**Due Claims / Open Claims / Resolved Claims Tables**: Claims grouped by "
            "resolution deadline and status.",
            "**Calibration & Baselines**: Brier/log-score diagnostics and reliability "
            "summary once enough claims are resolved.",
            "**External Probabilities & Assisted Match Review**: Matches against "
            "external forecasting platforms (Metaculus/Manifold) requiring human "
            "confirmation.",
            "**CSV / YAML Batch Import**: Dry-run preview validates all structured "
            "fields per row before committing.",
        ],
        "filters": ["Automatically separates due, open, and resolved claims."],
        "active_guidelines": [
            "**Register, Import, or Resolve Claim**: All structured fields "
            "are required with no pre-filled defaults; CSV/YAML import "
            "previews validation per row without writing in dry-run mode. "
            "Claims and resolutions are immutable after saving.",
            "**Ingest External Probability or Approve Match**: Ingests "
            "external probabilities from reviewed sources or links a "
            "suggested match to a claim (requires acting person and "
            "confirmation).",
        ],
        "how_to_read": "Separate open, due, and resolved claims; compare calibration scores "
        "against baselines.",
        "limits": "Calibration requires sufficient resolved claims; small-n scores are "
        "exploratory only.",
        "related_terms": ["Claim", "Reviewed source"],
        "workflow": "Hypotheses -> Claims -> Resolution -> Calibration.",
    },
    "elicitation": {
        "purpose": "Run anonymous, append-only local expert elicitation and Delphi "
        "rounds, keeping human and LLM panelists strictly separated.",
        "elements": [
            "**Round Aggregation & Export**: Per-question median, IQR, and "
            "anonymized distribution separated by `human` vs. `llm` "
            "respondents."
        ],
        "filters": [
            "**Select Panel / Inspect Round**: Choose which elicitation panel and "
            "round to view or export."
        ],
        "active_guidelines": [
            "**Create Panel & Panel Setup**: Create a panel, register "
            "pseudonymous `human` vs. `llm` members, add probability "
            "questions, and open numbered rounds.",
            "**Submit Response (Append-Only) -> Submit Response**: "
            "Records a pseudonymous probability (`0.0 - 1.0`) and "
            "rationale for an open round. Responses are append-only and "
            "cannot be edited or deleted.",
            "**Export Anonymized Round JSON**: Downloads an anonymized "
            "JSON summary of the selected round.",
        ],
        "how_to_read": "Compare human vs. LLM panelist medians and IQRs strictly in "
        "separate columns.",
        "limits": "Panelist judgments reflect subjective beliefs at the time of the "
        "round, not observed outcomes.",
        "related_terms": ["Claim", "Hypothesis"],
        "workflow": "Claims -> Elicitation -> Analysis.",
    },
    "simulation": {
        "purpose": "Run deterministic quantitative simulations (`system_dynamics`, "
        "`agent_race`), audit parameter provenance, and inspect sensitivity "
        "sweeps (`model output under assumptions`).",
        "elements": [
            "**Parameter Provenance & Hypothesis Links Table**: Shows every "
            "parameter's `source_note`, `author`, and linked hypothesis.",
            "**One-at-a-Time (OAT) & Morris Sensitivity Tables**: Ranks "
            "parameters by output swing across `[min, max]` bounds.",
            "**Persisted Simulation Runs & Trajectory Charts**: Saved runs with "
            "`config_hash` and time-series trajectories.",
        ],
        "filters": [
            "**Select Model**: Switches between `system_dynamics` and " "`agent_race`."
        ],
        "active_guidelines": [
            "**Run Simulation (Dry-Run)**: Runs the selected model "
            "deterministically in memory without saving to SQLite.",
            "**Run & Save Simulation**: Persists the trajectory, "
            "`config_hash`, and provenance warnings to SQLite. Outputs "
            "are model explorations under explicit assumptions, not "
            "calibrated predictions.",
        ],
        "how_to_read": "Read trajectories and sensitivity sweeps as conditional outputs "
        "under stated parameter assumptions.",
        "limits": "Intervals and trajectories are conditional on the model structure, "
        "which is assumed.",
        "related_terms": ["Influence model", "Hypothesis"],
        "workflow": "Hypotheses / Stress Test -> Simulation -> Analysis.",
    },
    "help": {
        "purpose": "In-app documentation, glossary definitions, methodology, page guides, local "
        "search, and version metadata.",
        "how_to_read": "Use the tabs to browse documents or search across all local markdown "
        "docs.",
        "limits": "Renders local docs/ files only; missing or stub files show 'Document not yet "
        "written'.",
        "related_terms": [
            "Well-formed",
            "Indicator alignment",
            "Adequacy",
            "MDC",
            "Influence model",
            "Snapshot",
            "Claim",
            "Hypothesis",
            "Reviewed source",
        ],
        "workflow": "Help & Docs -> any operational page.",
        "elements": [
            "**Search Box**: Searches local markdown sections with highlighted "
            "snippets.",
            "**Tabs**: Getting started, How-to guides, Glossary, Methodology, Page "
            "guides, About.",
        ],
        "filters": ["**Search Query**: Filters sections across all Help documents."],
        "active_guidelines": [
            "**Read-Only**: Help & Docs makes no database writes and no "
            "network calls."
        ],
    },
    "workbench": {
        "purpose": "Inspect, audit, plan, and run retrospective vs. real-time time-series evaluations across indicator series.",
        "how_to_read": "Compare series coverage, adequacy gates, and evaluation metrics while keeping retrospective backtests separate from real-time runs.",
        "limits": "Retrospective evaluations do not guarantee out-of-sample future performance; requires sufficient historical observations per series.",
        "workflow": "World Indicators -> Time-Series Workbench (Audit -> Recipe -> Plan -> Run -> Record) -> Analysis / Trends.",
        "related_terms": ["Adequacy", "MDC", "Snapshot", "Well-formed"],
        "controls": [
            "**Series Audit & Adequacy Check**: Evaluates observation count, gaps, and minimum data criteria without writing to SQLite.",
            "**Recipe & Plan Preview (Dry-Run)**: Validates evaluation parameters and horizon splits before execution.",
            "**Run & Record Evaluation**: Executes the configured time-series evaluation and persists results (requires acting person's name and confirmation).",
        ],
        "elements": [
            "**Series Inventory & Audit Table**: Displays series length, cadence, missingness, and adequacy status.",
            "**Evaluation Plan & Results Panel**: Shows retrospective vs. real-time splits and summary diagnostics.",
        ],
        "filters": [
            "**Series Selector & Horizon**: Chooses the indicator series, evaluation window, and split mode."
        ],
        "active_guidelines": [
            "**Record Evaluation**: Persists evaluation results to SQLite (requires acting person's name and confirmation)."
        ],
    },
    "multi_asi": {
        "purpose": "Explore Multi-ASI strata coverage, dry-run stratified sampling, parent "
        "composition plans, and three-way method comparisons.",
        "how_to_read": "Compare strata counts against minimum quotas and inspect "
        "cell/method comparisons only when n >= 30 and controls match.",
        "limits": "Exploratory Multi-ASI counts and archetype alignments are not "
        "probabilities; parent composition here is dry-run only.",
        "related_terms": [
            "Indicator alignment",
            "Well-formed",
            "Snapshot",
            "Influence model",
        ],
        "workflow": "Scenarios -> Multi-ASI (Strata & Composition Dry-Run) -> Simulation / "
        "Analysis.",
        "elements": [
            "**Strata Quota Coverage Table**: Shows `stratum_id`, `example` "
            "(`yes`/`no`), `min_count`, `observed_count` (exact match on scenarios "
            "with a `multi_asi` block), and `deficit`.",
            "**Consistency Matrix v2 Status & CSV Export**: Counts `consistent`, "
            "`conditional`, `inconsistent`, and `unrated` pairs, with CSV export "
            "of unrated `multi_asi` pairs for human rating.",
            "**Cell Comparison & Distributions**: Formatted comparison table "
            "(`status`, `reason`, `epistemic_label`, `sampling_note`), per-field "
            "distribution charts (`n`), and coverage-vs-quota chart.",
            "**Quota Editor & Narrative Audits**: Edit `min_count` per stratum "
            "(warns `< 30`), run qualitative-word vs. numeric-parameter audits "
            "(`config/narrative_audit_words.yaml`), and check entity-count "
            "consistency.",
        ],
        "filters": [
            "**Parent Arity / Max Groups / Seed**: Controls dry-run parent "
            "composition and stratified sampling previews."
        ],
        "active_guidelines": [
            "**Download Unrated Multi-ASI Pairs (CSV)**: Exports unrated "
            "`multi_asi` pairs with empty `rating`, `reason`, and "
            "`rated_by` columns for human review.",
            "**Save Strata Quotas**: Updates `min_count` in "
            "`config/multi_asi_strata.yaml` (requires editor's name, "
            "confirmation, and warns when `min_count < 30`).",
            "**Preview Stratified Plan / Preview Composition Plan "
            "(Dry-Run)**: Read-only previews; Parent Composition requires "
            "a pinned `model_digest`.",
            "**Run Qualitative Narrative Audit / Run Multi-ASI Narrative "
            "Audit**: Read-only diagnostic checks.",
        ],
    },
}


def render_page_guide(page_key: str, *, expanded: bool = False) -> None:
    """Render a standardized collapsible Page Guide & Element Explanations block in Streamlit."""
    import streamlit as st

    guide = PAGE_GUIDES.get(page_key)
    if not guide:
        return
    if page_key == "claims":
        st.caption(guide["purpose"])
        st.caption(f"Limits: {guide['limits']}")
        st.caption("Workflow: Hypotheses → Claims → Resolution → Calibration")
        return
    st.caption(guide["purpose"])
    with st.expander(
        "Page Guide: How to Read, Limits, Terms & Controls", expanded=expanded
    ):
        if guide.get("how_to_read"):
            st.markdown(f"**How to Read**: {guide['how_to_read']}")
        if guide.get("limits"):
            st.markdown(f"**What This Page Cannot Show (Limits)**: {guide['limits']}")
        if guide.get("workflow"):
            st.markdown(f"**Workflow**: {guide['workflow']}")
        if guide.get("related_terms"):
            st.markdown(
                "**Related Terms**: "
                + ", ".join(f"`{t}`" for t in guide["related_terms"])
            )
        if guide.get("elements"):
            st.markdown("**Major Elements (Tables & Charts)**")
            for item in guide["elements"]:
                st.markdown(f"- {item}")
        if guide.get("filters"):
            st.markdown("**Filters & Selectors**")
            for item in guide["filters"]:
                st.markdown(f"- {item}")
        controls = guide.get("controls") or guide.get("active_guidelines")
        if controls:
            st.markdown("**Controls**")
            for item in controls:
                st.markdown(f"- {item}")
        if (
            guide.get("active_guidelines")
            and guide.get("controls")
            and guide["active_guidelines"] != guide["controls"]
        ):
            st.markdown("**Active-Control Guidelines**")
            for item in guide["active_guidelines"]:
                st.markdown(f"- {item}")


for _gk, _gv in PAGE_GUIDES.items():
    if not _gv.get("controls"):
        _gv["controls"] = list(
            _gv.get("active_guidelines") or ["Read-only inspection controls."]
        )
