"""Centralized page instructions, element explanations, and active-control guidelines."""

from __future__ import annotations

from typing import Any

PAGE_GUIDES: dict[str, dict[str, Any]] = {
    "overview": {
        "purpose": (
            "System health summary, recent scenario-generation runs, and operational collection "
            "diagnostics across the active SQLite database."
        ),
        "elements": [
            "**Top Metrics & Resource Telemetry**: Total experiments, validated scenarios, ingested signals, evolution generations, and live CPU/RAM usage.",
            "**Recent Experiments Table**: Most recent runs with `generation_method`, `status`, and creation timestamp.",
            "**Tool Health (Weekly Coverage & Open Alerts)**: Operational scraper/collector diagnostics kept strictly separate from empirical World Indicators.",
        ],
        "filters": [
            "**Sidebar Navigation & Database/Model Controls**: Switch pages, inspect active database path, and check Ollama connection status.",
        ],
        "active_guidelines": [
            "**Refresh Overview / Check Health**: Read-only diagnostics; Refresh reloads counts/telemetry and Check Health verifies database counts and local Ollama connectivity.",
        ],
    },
    "experiments": {
        "purpose": (
            "Browse past scenario-generation experiments, inspect validation pass/fail counts, "
            "and launch new local Ollama runs."
        ),
        "elements": [
            "**Experiments Table**: One row per experiment showing `generation_method` (`speculative`, `evidence_based`, `genetic`), `status`, `random_seed`, `parameter_sets`, `scenarios_total`, `scenarios_validated`, and `scenarios_rejected`.",
        ],
        "filters": [
            "**Filter by method**: Narrows the table to a single generation pathway or `all`.",
            "**Filter by status**: Narrows to `pending`, `running`, `completed`, `failed`, or `cancelled`.",
        ],
        "active_guidelines": [
            "**Create & Run Experiment -> Run Experiment**: Requires a running local Ollama server with the selected model installed. Writes a new experiment, parameter sets, and validated/rejected scenarios to SQLite. Keep `Cold start (keep_alive=0)` checked for reproducible CPU-only memory cleanup, and fix `Base random seed` when comparing methods.",
        ],
    },
    "scenarios": {
        "purpose": (
            "Filter, compare, and read generated ASI scenarios alongside their structured parameters, "
            "linked signals, and validation history."
        ),
        "elements": [
            "**Validation Status, Target Horizon & Narrative Depth Charts**: Summary distributions across the currently filtered scenario set.",
            "**Scenarios Table**: Lists matching scenarios with method, validation status, horizon, and model metadata.",
            "**Detail Inspector (`Narrative Arcs`, `Implications`, `Wildcards`, `Linked Signals`, `Validation History`)**: Full text and provenance for the selected scenario.",
        ],
        "filters": [
            "**Experiment / Method / Status**: Core top-row filters for narrowing to a run or validation state.",
            "**More Search Parameters**: Expands additional filters (`takeoff_speed`, `horizon` range, `model`, `seed`, and parameter-level filters).",
            "**Select Scenario**: Chooses which scenario is rendered in the detail inspector below the table.",
        ],
        "active_guidelines": [
            "Read-only exploration page; no database writes occur here.",
        ],
    },
    "signals": {
        "purpose": (
            "Inspect ingested weak signals, source corroboration, emerging signal trends, "
            "and optionally trigger reviewed-source scraping."
        ),
        "elements": [
            "**Classification, Source & Relevance/Confidence Charts**: Breakdown of stored signals by topic, source, and classifier confidence.",
            "**Emerging Signal Trends & Weak-Signal Analytics**: Volume/momentum rankings and auditable signal-strength scores.",
            "**Source Coverage & Corroboration Report**: Shows independent source support and potential redundancy.",
            "**Signals Table & Tool Health**: Individual signal records (filtered) plus operational collector alerts.",
        ],
        "filters": [
            "**Classification / Source / Relevance / Search Filters**: Narrow the Signals Table and summary charts by topic, source, minimum relevance, or keyword.",
        ],
        "active_guidelines": [
            "**Run Signal Scraper -> Scrape & Ingest Signals**: Only scrapes sources marked `reviewed=true` and `OPEN` in Governance unless explicitly overridden via CLI. Respects per-source rate limits and writes new signals to SQLite.",
            "**Add Feed to Presets**: Appends a custom RSS/Atom feed URL to local presets (`config/feeds.json`)—verify the source's Terms of Service on the Governance page first.",
        ],
    },
    "evolution": {
        "purpose": (
            "Inspect multi-generation genetic algorithm runs (fitness progression, rank, parent lineage) "
            "and launch new evolutionary searches."
        ),
        "elements": [
            "**Generation Trajectory Table & Chart**: Best and mean fitness across generations for the selected genetic experiment.",
            "**Individuals Table**: Ranked candidate parameter sets with `fitness`, `parameter_set_id`, `parent_1_id`, and `parent_2_id`.",
        ],
        "filters": [
            "**Genetic Experiment Selector**: Chooses which persisted `genetic` experiment to inspect.",
        ],
        "active_guidelines": [
            "**Run Genetic Evolution Experiment**: Requires local Ollama. Evolves parameter sets using tournament selection, crossover, and mutation, then generates narratives for top candidates. Set `Population size`, `Generations`, and `Base random seed` before clicking Run.",
        ],
    },
    "analysis": {
        "purpose": (
            "Compare cohorts (`speculative`, `evidence_based`, `genetic`), inspect parameter deltas, "
            "novelty rankings, scenario archetypes, and evidence sensitivity."
        ),
        "elements": [
            "**Cohort Summary & Numeric Parameter Deltas**: Effect sizes and distribution shifts relative to the selected baseline method.",
            "**Signal -> Scenario Links**: Traces how collected signals map to parameter shifts.",
            "**Top Novel Parameter Configurations & Scenario Archetypes**: K-means clusters in normalized `[0, 1]` parameter space plus possibility-space empty regions.",
            "**Evidence Sensitivity Study & Epistemic Claim Registry Audit**: Shows how switching influence strength affects parameters and audits claim grounding.",
        ],
        "filters": [
            "**Baseline Method / Experiment / Baseline Mode**: Selects the reference cohort (`speculative` by default) for delta and novelty comparisons.",
        ],
        "active_guidelines": [
            "Read-only analytical page; use identical seeds and snapshots when interpreting cross-method deltas.",
        ],
    },
    "governance": {
        "purpose": (
            "Review Terms of Service, license terms, and access classes (`OPEN`, `CONDITIONAL`, `EXCLUDED`) "
            "for external data sources before allowing collection."
        ),
        "elements": [
            "**Governance Metrics & Source Registry Table**: Displays every configured source's `access_class`, `reviewed` status, `license`, `metadata_allowed`, `full_text_allowed`, and `rate_limit_seconds`.",
        ],
        "filters": [
            "**Select Source**: Chooses which source entry to inspect or sign off in the Human Source Review form.",
        ],
        "active_guidelines": [
            "**Human Source Review -> Save Human Review**: Persists a signed review to `config/source_registry.json`, `config/sources.yaml`, and SQLite. Requires a named `Reviewer`, an `Access class`, and all three ToS/scope/rate-limit checklist boxes checked.",
            "**Reset to Unreviewed**: Reverts the selected source to unreviewed status, immediately blocking automated collection from it.",
        ],
    },
    "consistency": {
        "purpose": (
            "Audit the versioned morphological consistency matrix of pairwise parameter ratings "
            "and see what share of the parameter space is excluded."
        ),
        "elements": [
            "**Matrix Metrics**: Matrix version, total evaluated pairs, excluded parameter-space share, and count of existing inconsistent scenarios.",
            "**Rated Pairs Table**: Pairwise ratings (`consistent`, `conditional`, `inconsistent`) with human-authored `reason` explanations.",
        ],
        "filters": [
            "**Filter by rating**: Shows `inconsistent`, `conditional`, `consistent`, or `all` pairs.",
            "**Filter by reason text**: Substring search across rationale notes.",
        ],
        "active_guidelines": [
            "**Edit Consistency Matrix Rating -> Save Matrix Rating**: Updates `config/consistency_matrix.yaml` with a named human `rated_by` and date. `conditional` and `inconsistent` ratings require a non-empty `reason`.",
        ],
    },
    "indicators": {
        "purpose": (
            "Track empirical World Indicators (separate from Tool Health), data freshness, "
            "and statistical adequacy / Minimum Detectable Change (MDC)."
        ),
        "elements": [
            "**Indicators Summary Table**: Shows `source_id`, `unit`, `latest_value`, `observations_n`, `freshness`, `status`, `adequacy`, and `blocked_reason`.",
            "**Indicator Adequacy & MDC Table**: Evaluates sample size (`realtime`/`backfilled`), history span, missing/revision rates, and MDC power (`adequate`, `marginal`, `insufficient`).",
            "**Time-Series Line Charts**: Plotted automatically for indicators with recorded observations.",
        ],
        "filters": [
            "All configured indicators are shown; indicators with unreviewed sources or `defined_by: pending` stay `blocked_until_reviewed`.",
        ],
        "active_guidelines": [
            "**Collect Active Indicators / Evaluate Adequacy & MDC**: Collects observations only from active, reviewed sources (never `blocked_until_reviewed`) and recomputes adequacy/MDC metrics.",
        ],
    },
    "hypotheses": {
        "purpose": (
            "Audit versioned causal hypotheses linking indicators, signal categories, parameters, "
            "and events, and spot unreviewed influence deltas or unlinked claims."
        ),
        "elements": [
            "**Registered Hypotheses Table**: Versioned entries with `status` (`proposed`, `active`, `retired`, `refuted`), `author`, `evidence_basis`, `links`, and latest association test (`association, not causation`).",
            "**Unreviewed Influence Deltas Table**: Model assumptions lacking an `active` human-approved hypothesis.",
            "**Unlinked Claims Table**: Short-horizon claims not yet tied to a hypothesis.",
        ],
        "filters": [
            "Displays latest version per `hypothesis_key`.",
        ],
        "active_guidelines": [
            "**Manage Hypotheses (Add, Activate, Test)**: Propose new hypotheses (`proposed`), activate or retire them with a human reviewer name, or run lag-association tests (`association, not causation`).",
        ],
    },
    "trends": {
        "purpose": (
            "View statistical trend evaluations with multiple-testing correction, keeping empirical "
            "World Signals strictly separate from internal Tool Health trends."
        ),
        "elements": [
            "**World Signals Table**: Trend slope, conditional 95% CI, adjusted p-value (`p_adj`), `adequacy`, `mdc_value`, and `status_label` (`below detectable change`, `insufficient data`, etc.).",
            "**Tool Health Table**: Generator, fitness, and narrative-theme diagnostics.",
        ],
        "filters": [
            "Automatically partitioned by `scope` (`world_indicator` / `world_coverage_signal` vs. `tool_health`).",
        ],
        "active_guidelines": [
            "**Run Trend Detection**: Computes Mann-Kendall / Sen's slope and BH-FDR adjusted p-values across World Signals and Tool Health using the selected `Min series length`, `FDR alpha`, and `Random seed`.",
        ],
    },
    "signposts": {
        "purpose": (
            "Monitor indicator alignment per scenario archetype using pre-registered signposts "
            "linked to active hypotheses (never normalized into probabilities)."
        ),
        "elements": [
            "**Indicator Alignment by Archetype Table**: Independent alignment summary per archetype; multiple archetypes can align simultaneously.",
            "**Signpost Statuses Table**: Evaluates each signpost (`triggered`, `not_triggered`, `uncertain`, `insufficient_data`) with evidence value and confidence interval.",
            "**Non-Discriminating Signposts Table**: Signposts excluded from alignment summaries because they do not distinguish between archetypes.",
        ],
        "filters": [
            "Displays all registered signposts and their latest persisted evaluation.",
        ],
        "active_guidelines": [
            "**Evaluate Active Signposts**: Evaluates all `active` signposts (requiring a human `defined_by`, `rationale`, and `active` `hypothesis_id`) and updates alignment summaries.",
        ],
    },
    "triggers": {
        "purpose": (
            "Manage open review triggers, compare scenario releases (separating world/corpus changes "
            "from generator-setting changes), and export provenance bundles."
        ),
        "elements": [
            "**Open Review Triggers Table**: Automated alerts raised when new signals/trends exceed configured thresholds.",
            "**Release Comparison Panel**: Compares two `scenario_releases` across corpus diffs, generator settings diffs, and three-part uncertainty.",
            "**Unified Review Queue & Corpus Snapshots / Export**: Pending human reviews and immutable snapshot IDs.",
        ],
        "filters": [
            "**Select Release / Comparison Selectors**: Choose which release or pair of releases to compare.",
        ],
        "active_guidelines": [
            "**Trigger, Snapshot & Export Actions**: Evaluate open review triggers, create a frozen corpus snapshot, or export a verifiable PROV-JSON provenance bundle for the latest release.",
        ],
    },
    "wildcards": {
        "purpose": (
            "Inspect wild-card perturbation stress tests and see which scenario archetypes remain "
            "coherent or break under parameter shocks."
        ),
        "elements": [
            "**Archetype Robustness Profile Table**: Share of coherent, conditional, and incoherent outcomes per archetype.",
            "**Perturbation Run Outcomes Table**: Individual shock results (`wildcard_id`, `coherence_status`, and exact `broken_pairs` reasons).",
        ],
        "filters": [
            "Displays the latest recorded `wildcard_run` batch.",
        ],
        "active_guidelines": [
            "**Run Wild-Card Stress Test**: Applies documented perturbations from `config/wildcards.yaml` in memory and persists coherence results (`coherent`, `conditional`, `incoherent`) without generating narratives.",
        ],
    },
    "knowledge_graph": {
        "purpose": (
            "Visualize entity co-mentions across signals and scenarios, inspect registered entities, "
            "and review pending entity-mention candidates."
        ),
        "elements": [
            "**Knowledge Graph Visualization**: Interactive entity network built from co-mentions (or entity fallback when mentions are sparse).",
            "**Registered Entities & Cross-Source Co-Mentions Tables**: Canonical entities (`config/entities.yaml`) and pairs co-occurring across sources.",
            "**Pending Mention Review Queue**: Candidate mentions awaiting human approval or rejection.",
        ],
        "filters": [
            "**Entity Search / Filter**: Narrows the signal/scenario evidence tables to signals and scenarios mentioning a specific entity.",
        ],
        "active_guidelines": [
            "**Preview KG Extraction (Dry-Run)**: Scans signals in memory without writing to SQLite.",
            "**Extract & Save Mentions**: Persists extracted entity mentions to SQLite (`kg_mentions`) so they appear in the graph and review queue.",
            "**Approve Mention / Reject Mention**: Requires a `Reviewer` name; records human sign-off or rejection for the selected pending mention.",
        ],
    },
    "backtesting": {
        "purpose": (
            "Run and inspect as-of historical backtests that freeze signals at past cutoff dates "
            "to test parameter shifts without look-ahead leakage."
        ),
        "elements": [
            "**Pre-Registered Backtest Plan Table**: Lists cutoff dates and target checks from `config/backtest_plan.yaml`.",
            "**Persisted Backtest Runs & Latest Run Outcomes Tables**: Historical runs with config hashes and per-cutoff evaluation results.",
        ],
        "filters": [
            "Automatically displays the pre-registered plan and latest persisted backtest outcomes.",
        ],
        "active_guidelines": [
            "**Run Backtest (Dry-Run)**: Executes the pre-registered as-of checks in memory without writing to SQLite.",
            "**Run & Save Backtest**: Persists the deterministic backtest run and outcome rows to SQLite.",
        ],
    },
    "claims": {
        "purpose": (
            "Track short-horizon, falsifiable claims, resolve due claims against observed outcomes, "
            "and compare calibration against external baseline probabilities."
        ),
        "elements": [
            "**Due Claims / Open Claims / Resolved Claims Tables**: Claims grouped by resolution deadline and status.",
            "**Calibration & Baselines**: Brier/log-score diagnostics and reliability summary once enough claims are resolved.",
            "**External Probabilities & Assisted Match Review**: Matches against external forecasting platforms (Metaculus/Manifold) requiring human confirmation.",
        ],
        "filters": [
            "Automatically separates due, open, and resolved claims.",
        ],
        "active_guidelines": [
            "**Add or Resolve Claim (Interactive)**: Register new short-horizon claims before outcomes are known, or append an observed outcome (`occurred`, `did_not_occur`, `ambiguous`, `unresolvable`) with evidence URL and recorder.",
        ],
    },
    "elicitation": {
        "purpose": (
            "Run anonymous, append-only local expert elicitation and Delphi rounds, keeping human "
            "and LLM panelists strictly separated."
        ),
        "elements": [
            "**Round Aggregation & Export**: Per-question median, IQR, and anonymized distribution separated by `human` vs. `llm` respondents.",
        ],
        "filters": [
            "**Select Panel / Inspect Round**: Choose which elicitation panel and round to view or export.",
        ],
        "active_guidelines": [
            "**Create Panel & Panel Setup**: Create a panel, register pseudonymous `human` vs. `llm` members, add probability questions, and open numbered rounds.",
            "**Submit Response (Append-Only) -> Submit Response**: Records a pseudonymous probability (`0.0 - 1.0`) and rationale for an open round. Responses are append-only and cannot be edited or deleted.",
            "**Export Anonymized Round JSON**: Downloads an anonymized JSON summary of the selected round.",
        ],
    },
    "simulation": {
        "purpose": (
            "Run deterministic quantitative simulations (`system_dynamics`, `agent_race`), audit parameter "
            "provenance, and inspect sensitivity sweeps (`model output under assumptions`)."
        ),
        "elements": [
            "**Parameter Provenance & Hypothesis Links Table**: Shows every parameter's `source_note`, `author`, and linked hypothesis.",
            "**One-at-a-Time (OAT) & Morris Sensitivity Tables**: Ranks parameters by output swing across `[min, max]` bounds.",
            "**Persisted Simulation Runs & Trajectory Charts**: Saved runs with `config_hash` and time-series trajectories.",
        ],
        "filters": [
            "**Select Model**: Switches between `system_dynamics` and `agent_race`.",
        ],
        "active_guidelines": [
            "**Run Simulation (Dry-Run)**: Runs the selected model deterministically in memory without saving to SQLite.",
            "**Run & Save Simulation**: Persists the trajectory, `config_hash`, and provenance warnings to SQLite. Outputs are model explorations under explicit assumptions, not calibrated predictions.",
        ],
    },
}


def render_page_guide(page_key: str, *, expanded: bool = False) -> None:
    """Render a standardized collapsible Page Guide & Element Explanations block in Streamlit."""
    import streamlit as st

    guide = PAGE_GUIDES.get(page_key)
    if not guide:
        return
    st.caption(guide["purpose"])
    with st.expander(
        "Page Guide: Tables, Filters & Active-Control Guidelines", expanded=expanded
    ):
        if guide.get("elements"):
            st.markdown("**Major Elements (Tables & Charts)**")
            for item in guide["elements"]:
                st.markdown(f"- {item}")
        if guide.get("filters"):
            st.markdown("**Filters & Selectors**")
            for item in guide["filters"]:
                st.markdown(f"- {item}")
        if guide.get("active_guidelines"):
            st.markdown("**Active-Control Guidelines**")
            for item in guide["active_guidelines"]:
                st.markdown(f"- {item}")
