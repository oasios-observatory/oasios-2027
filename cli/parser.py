"""CLI argument parser definitions for OASIOS."""

from __future__ import annotations

import argparse

from core.version import APP_VERSION


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="oasios",
        description="OASIOS Observatory unified CLI and dashboard launcher.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {APP_VERSION}",
    )
    sub = parser.add_subparsers(dest="command")

    # dashboard
    p_dash = sub.add_parser("dashboard", help="Launch the Streamlit Observatory UI.")
    p_dash.add_argument("--port", type=int, default=8501, help="Streamlit server port.")

    # health
    p_health = sub.add_parser(
        "health", help="Check database, resource telemetry, and optional Ollama health."
    )
    p_health.add_argument("--db-path", default=None, help="Path to SQLite database.")
    p_health.add_argument(
        "--check-ollama",
        action="store_true",
        default=False,
        help="Verify live Ollama server connectivity.",
    )
    p_health.add_argument(
        "--stale-hours",
        type=float,
        default=24.0,
        help="Hours without a checkpoint before a running experiment is flagged stale.",
    )

    # mark-abandoned
    p_abandon = sub.add_parser(
        "mark-abandoned",
        help="Explicitly mark a stale running experiment as abandoned (status='cancelled').",
    )
    p_abandon.add_argument("experiment_id", help="Experiment ID to mark abandoned.")
    p_abandon.add_argument("--db-path", default=None, help="Path to SQLite database.")
    p_abandon.add_argument(
        "-y",
        "--yes",
        action="store_true",
        default=False,
        help="Confirm marking the experiment abandoned without interactive prompt.",
    )

    # scrape
    p_scrape = sub.add_parser("scrape", help="Collect and persist weak signals.")
    p_scrape.add_argument(
        "--source",
        default="seed_records",
        choices=["github", "arxiv", "huggingface", "feeds", "seed_records"],
        help="Signal connector source.",
    )
    p_scrape.add_argument(
        "--query", default="AI alignment safety evaluation", help="Search query."
    )
    p_scrape.add_argument(
        "--max-items", type=int, default=10, help="Maximum records to fetch."
    )
    p_scrape.add_argument(
        "--feed-url", action="append", default=None, help="Feed URL (repeatable)."
    )
    p_scrape.add_argument(
        "--allow-unreviewed",
        action="store_true",
        default=False,
        help="Allow scraping CONDITIONAL or unreviewed sources (still blocks EXCLUDED).",
    )
    p_scrape.add_argument("--db-path", default=None, help="Path to SQLite database.")

    # analyze
    p_analyze = sub.add_parser(
        "analyze", help="Run read-only comparative and provenance analysis."
    )
    p_analyze.add_argument(
        "--snapshot",
        dest="snapshot_id",
        default=None,
        help="Load signals from corpus snapshot ID.",
    )
    p_analyze.add_argument("--db-path", default=None, help="Path to SQLite database.")
    p_analyze.add_argument(
        "--include-multi-asi",
        action="store_true",
        default=False,
        help="Include schema v2.0 multi_asi scenarios (excluded by default).",
    )

    # stats
    p_stats = sub.add_parser(
        "stats",
        help="Run statistical comparison (CIs, effect sizes, permutation tests).",
    )
    p_stats.add_argument("--db-path", default=None, help="Path to SQLite database.")
    p_stats.add_argument(
        "--include-multi-asi",
        action="store_true",
        default=False,
        help="Include schema v2.0 multi_asi scenarios (excluded by default).",
    )
    p_stats.add_argument(
        "--baseline", default="speculative", help="Baseline generation method."
    )

    # report
    p_report = sub.add_parser(
        "report", help="Generate a PDF report (single page or full report)."
    )
    p_report.add_argument(
        "--type",
        dest="report_type",
        default="full",
        choices=["monitoring", "study", "full"],
        help="Report type selecting sections (monitoring, study, full).",
    )
    p_report.add_argument(
        "--section",
        default="full",
        choices=[
            "full",
            "dashboard",
            "experiments",
            "scenarios",
            "signals",
            "evolution",
            "analysis",
            "scenarios_detail",
            "signals_detail",
        ],
        help="Section or detail report type ('scenarios_detail' for 10 scenarios, 'signals_detail' for 100 signals).",
    )
    p_report.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Max items for scenarios_detail (default 10) or signals_detail (default 100).",
    )
    p_report.add_argument(
        "--method",
        default=None,
        help="Scenario method filter (speculative, evidence_based, genetic).",
    )
    p_report.add_argument(
        "--status",
        default=None,
        help="Scenario status filter (validated, rejected, draft).",
    )
    p_report.add_argument(
        "--model", default=None, help="Scenario model_name filter (e.g. Gemma3:4b)."
    )
    p_report.add_argument(
        "--seed", type=int, default=None, help="Scenario random_seed filter."
    )
    p_report.add_argument(
        "--min-horizon", type=int, default=None, help="Scenario minimum horizon years."
    )
    p_report.add_argument(
        "--max-horizon", type=int, default=None, help="Scenario maximum horizon years."
    )
    p_report.add_argument(
        "--takeoff-speed", default=None, help="Scenario takeoff_speed filter."
    )
    p_report.add_argument(
        "--param-filter",
        action="append",
        default=None,
        help="Parameter filter 'section.field=value' (repeatable).",
    )
    p_report.add_argument(
        "--classification", default=None, help="Signal classification filter."
    )
    p_report.add_argument(
        "--signal-source", default=None, help="Signal source_name filter."
    )
    p_report.add_argument(
        "--signal-type", default=None, help="Signal signal_type filter."
    )
    p_report.add_argument(
        "--min-relevance",
        type=float,
        default=0.0,
        help="Signal minimum relevance_score.",
    )
    p_report.add_argument(
        "--min-confidence",
        type=float,
        default=0.0,
        help="Signal minimum classification_confidence.",
    )
    p_report.add_argument(
        "--date-from", default=None, help="Signal collection_date start (YYYY-MM-DD)."
    )
    p_report.add_argument(
        "--date-to", default=None, help="Signal collection_date end (YYYY-MM-DD)."
    )
    p_report.add_argument("--query", default=None, help="Signal text search filter.")
    p_report.add_argument(
        "--output", default="reports/oasios_report.pdf", help="Output PDF path."
    )
    p_report.add_argument(
        "--reviewed-only",
        action="store_true",
        default=True,
        help="Restrict signal and sensitivity sections to reviewed sources only (default).",
    )
    p_report.add_argument(
        "--allow-unreviewed",
        action="store_true",
        default=False,
        help="Include unreviewed sources in full-corpus comparisons.",
    )
    p_report.add_argument(
        "--allow-pending-definitions",
        action="store_true",
        default=False,
        help="Allow building a report when metrics in config/metrics.yaml have TODO/missing definitions.",
    )
    p_report.add_argument(
        "--allow-dirty",
        action="store_true",
        default=False,
        help="Allow generating a report from an uncommitted/dirty git working tree.",
    )
    p_report.add_argument(
        "--snapshot",
        dest="snapshot_id",
        default=None,
        help="Load signals from corpus snapshot ID.",
    )
    p_report.add_argument("--db-path", default=None, help="Path to SQLite database.")
    p_report.add_argument(
        "--include-multi-asi",
        action="store_true",
        default=False,
        help="Include schema v2.0 multi_asi scenarios (excluded by default).",
    )

    # run
    p_run = sub.add_parser("run", help="Create and execute an OASIOS experiment.")
    p_run.add_argument(
        "--method",
        default="speculative",
        choices=["speculative", "evidence_based", "genetic"],
        help="Parameter generation method.",
    )
    p_run.add_argument("--name", default=None, help="Optional experiment name.")
    p_run.add_argument(
        "--count", type=int, default=1, help="Number of scenarios to generate."
    )
    p_run.add_argument("--seed", type=int, default=200, help="Base random seed.")
    p_run.add_argument(
        "--cold", action="store_true", default=False, help="Force keep_alive=0."
    )
    p_run.add_argument(
        "--min-relevance", type=float, default=None, help="Evidence minimum relevance."
    )
    p_run.add_argument(
        "--classification", default=None, help="Evidence signal classification filter."
    )
    p_run.add_argument(
        "--max-signals", type=int, default=None, help="Evidence max signals."
    )
    p_run.add_argument(
        "--population-size", type=int, default=None, help="Genetic population size."
    )
    p_run.add_argument(
        "--generations", type=int, default=None, help="Genetic generations."
    )
    p_run.add_argument(
        "--consistency-matrix",
        default=None,
        help="Optional consistency matrix version or YAML path (default off).",
    )
    p_run.add_argument(
        "--snapshot",
        dest="snapshot_id",
        default=None,
        help="Load signals from corpus snapshot ID.",
    )
    p_run.add_argument(
        "--multi-asi",
        action="store_true",
        default=False,
        help="Opt-in to schema v2.0 multi_asi stratified parameter block (default off).",
    )
    p_run.add_argument(
        "--strata",
        default="config/multi_asi_strata.yaml",
        help="Stratified Multi-ASI sampling template YAML.",
    )
    p_run.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Print generation plan without running LLM calls or mutating DB.",
    )
    p_run.add_argument("--db-path", default=None, help="Path to SQLite database.")

    # collect (scheduled, reviewed-only — never accepts --allow-unreviewed)
    p_collect = sub.add_parser(
        "collect", help="Run scheduled collection on reviewed sources only."
    )
    p_collect.add_argument(
        "--all-reviewed",
        action="store_true",
        default=False,
        help="Collect from all reviewed OPEN sources in the registry.",
    )
    p_collect.add_argument(
        "--source",
        action="append",
        default=None,
        help="Specific reviewed source_id to collect (repeatable; refuses unreviewed/excluded).",
    )
    p_collect.add_argument(
        "--query", default="artificial intelligence", help="Search query."
    )
    p_collect.add_argument(
        "--max-items", type=int, default=10, help="Max items per source."
    )
    p_collect.add_argument(
        "--anomaly-factor",
        type=float,
        default=2.0,
        help="Coverage anomaly factor vs trailing 4-week median.",
    )
    p_collect.add_argument("--db-path", default=None, help="Path to SQLite database.")

    # coverage
    p_cov = sub.add_parser(
        "coverage", help="Inspect weekly source collection coverage and anomalies."
    )
    p_cov.add_argument(
        "--weeks", type=int, default=8, help="Trailing weeks per source to display."
    )
    p_cov.add_argument(
        "--anomaly-factor",
        type=float,
        default=2.0,
        help="Coverage anomaly factor vs trailing 4-week median.",
    )
    p_cov.add_argument("--db-path", default=None, help="Path to SQLite database.")

    # alerts
    p_alerts = sub.add_parser("alerts", help="List collection alerts.")
    p_alerts.add_argument(
        "--status",
        default="open",
        choices=["open", "resolved", "all"],
        help="Filter alert status.",
    )
    p_alerts.add_argument("--source", default=None, help="Optional source_id filter.")
    p_alerts.add_argument("--db-path", default=None, help="Path to SQLite database.")
    # claims
    p_claims = sub.add_parser(
        "claims", help="Manage immutable short-horizon forecast claims and resolutions."
    )
    claims_sub = p_claims.add_subparsers(dest="claims_command", required=True)

    p_c_add = claims_sub.add_parser(
        "add", help="Register a new immutable short-horizon claim."
    )
    p_c_add.add_argument("--title", required=True, help="Short claim title.")
    p_c_add.add_argument("--indicator", required=True, help="Measurable indicator.")
    p_c_add.add_argument(
        "--threshold-value", type=float, required=True, help="Numeric threshold."
    )
    p_c_add.add_argument("--threshold-unit", required=True, help="Threshold unit.")
    p_c_add.add_argument(
        "--threshold-direction",
        required=True,
        choices=[">=", ">", "<=", "<", "==", "!="],
        help="Threshold comparison.",
    )
    p_c_add.add_argument(
        "--resolution-date",
        required=True,
        help="ISO date YYYY-MM-DD (>= 7 days ahead).",
    )
    p_c_add.add_argument(
        "--resolution-source", required=True, help="URL or named dataset."
    )
    p_c_add.add_argument(
        "--predicted-outcome", required=True, help="Expected outcome label."
    )
    p_c_add.add_argument(
        "--predicted-probability",
        type=float,
        default=None,
        help="Optional probability in [0, 1].",
    )
    p_c_add.add_argument(
        "--baseline-method",
        required=True,
        choices=["base_rate", "naive_extrapolation", "last_value"],
        help="Baseline method.",
    )
    p_c_add.add_argument(
        "--baseline-value",
        type=float,
        default=None,
        help="Optional baseline numeric value.",
    )
    p_c_add.add_argument(
        "--scenario-id", default=None, help="Optional linked scenario ID."
    )
    p_c_add.add_argument("--archetype", default=None, help="Optional archetype label.")
    p_c_add.add_argument(
        "--assessed-by",
        default="human_expert",
        choices=["llm", "human_expert", "external_forecast", "observed_outcome"],
        help="Assessor type.",
    )
    p_c_add.add_argument(
        "--model-digest", default=None, help="Required when assessed-by=llm."
    )
    p_c_add.add_argument(
        "--prompt-hash", default=None, help="Required when assessed-by=llm."
    )
    p_c_add.add_argument(
        "--created-by", default="human_researcher", help="Author identifier."
    )
    p_c_add.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_c_list = claims_sub.add_parser("list", help="List registered claims.")
    p_c_list.add_argument(
        "--status",
        default="all",
        choices=["all", "open", "due", "resolved"],
        help="Filter by lifecycle status.",
    )
    p_c_list.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_c_show = claims_sub.add_parser(
        "show", help="Show a claim and its resolution history."
    )
    p_c_show.add_argument("claim_id", help="Claim UUID.")
    p_c_show.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_c_resolve = claims_sub.add_parser(
        "resolve", help="Append a resolution (or correction) for a claim."
    )
    p_c_resolve.add_argument("claim_id", help="Claim UUID.")
    p_c_resolve.add_argument(
        "--outcome",
        required=True,
        choices=["occurred", "did_not_occur", "ambiguous", "unresolvable"],
        help="Observed outcome.",
    )
    p_c_resolve.add_argument(
        "--source-url", required=True, help="Evidence URL or dataset."
    )
    p_c_resolve.add_argument(
        "--recorded-by", required=True, help="Recorder identifier."
    )
    p_c_resolve.add_argument(
        "--observed-value", type=float, default=None, help="Observed numeric value."
    )
    p_c_resolve.add_argument("--notes", default=None, help="Optional resolution notes.")
    p_c_resolve.add_argument(
        "--supersedes-id",
        default=None,
        help="Optional prior resolution ID for corrections.",
    )
    p_c_resolve.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_c_due = claims_sub.add_parser(
        "due", help="List claims whose resolution date has passed with no resolution."
    )
    p_c_due.add_argument("--as-of", default=None, help="Optional ISO date YYYY-MM-DD.")
    p_c_due.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_c_score = claims_sub.add_parser(
        "score", help="Score resolved claims against outcomes and baselines."
    )
    p_c_score.add_argument(
        "--min-resolved",
        type=int,
        default=20,
        help="Minimum resolved claims for reliability curve.",
    )
    p_c_score.add_argument(
        "--num-bins", type=int, default=10, help="Number of calibration bins."
    )
    p_c_score.add_argument(
        "--plot-out", default=None, help="Optional PNG path for calibration plot."
    )
    p_c_score.add_argument("--db-path", default=None, help="Path to SQLite database.")
    # snapshot
    p_snap = sub.add_parser(
        "snapshot", help="Create, list, verify, and export immutable corpus snapshots."
    )
    snap_sub = p_snap.add_subparsers(dest="snapshot_command", required=True)

    p_s_create = snap_sub.add_parser("create", help="Create a new corpus snapshot.")
    p_s_create.add_argument("--label", default=None, help="Optional snapshot label.")
    p_s_create.add_argument(
        "--out-dir", default="data/snapshots", help="Snapshot archive directory."
    )
    p_s_create.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_s_list = snap_sub.add_parser("list", help="List recorded corpus snapshots.")
    p_s_list.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_s_verify = snap_sub.add_parser(
        "verify", help="Verify snapshot integrity against stored SHA-256 hash."
    )
    p_s_verify.add_argument("snapshot_id", help="Snapshot UUID.")
    p_s_verify.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_s_export = snap_sub.add_parser(
        "export", help="Export verified snapshot archive to a path."
    )
    p_s_export.add_argument("snapshot_id", help="Snapshot UUID.")
    p_s_export.add_argument(
        "--output", required=True, help="Destination file path (.jsonl.gz or .jsonl)."
    )
    p_s_export.add_argument("--db-path", default=None, help="Path to SQLite database.")
    # indicators
    p_ind = sub.add_parser(
        "indicators", help="Inspect, collect, and check freshness of world indicators."
    )
    ind_sub = p_ind.add_subparsers(dest="indicators_command", required=True)

    p_i_list = ind_sub.add_parser("list", help="List world indicators and status.")
    p_i_list.add_argument(
        "--config-path", default="config/indicators.yaml", help="Indicators YAML path."
    )
    p_i_list.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_i_show = ind_sub.add_parser(
        "show", help="Show an indicator and its observations."
    )
    p_i_show.add_argument("indicator_id", help="Indicator ID.")
    p_i_show.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_i_collect = ind_sub.add_parser(
        "collect", help="Collect active indicators from reviewed sources only."
    )
    p_i_collect.add_argument(
        "--indicator",
        action="append",
        default=None,
        help="Specific indicator ID (repeatable).",
    )
    p_i_collect.add_argument(
        "--config-path", default="config/indicators.yaml", help="Indicators YAML path."
    )
    p_i_collect.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_i_fresh = ind_sub.add_parser(
        "freshness",
        help="Check indicator freshness and emit alerts for missed updates.",
    )
    p_i_fresh.add_argument(
        "--grace-days",
        type=int,
        default=7,
        help="Grace period in days past expected_next_update.",
    )
    p_i_fresh.add_argument(
        "--as-of", default=None, help="Optional ISO date YYYY-MM-DD."
    )
    p_i_fresh.add_argument("--db-path", default=None, help="Path to SQLite database.")
    p_i_adeq = ind_sub.add_parser(
        "adequacy", help="Evaluate statistical adequacy and MDC for world indicators."
    )
    p_i_adeq.add_argument("--indicator", default=None, help="Specific indicator ID.")
    p_i_adeq.add_argument(
        "--all",
        action="store_true",
        default=False,
        help="Evaluate all indicators in registry.",
    )
    p_i_adeq.add_argument(
        "--config-path",
        default="config/adequacy.yaml",
        help="Adequacy YAML config path.",
    )
    p_i_adeq.add_argument(
        "--indicators-config",
        default="config/indicators.yaml",
        help="Indicators YAML config path.",
    )
    p_i_adeq.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_i_bf = ind_sub.add_parser(
        "backfill", help="Backfill historical observations for a reviewed indicator."
    )
    p_i_bf.add_argument("--indicator", required=True, help="Indicator ID to backfill.")
    p_i_bf.add_argument(
        "--indicators-config",
        default="config/indicators.yaml",
        help="Indicators YAML config path.",
    )
    p_i_bf.add_argument("--db-path", default=None, help="Path to SQLite database.")
    # hypotheses
    p_hyp = sub.add_parser(
        "hypotheses",
        help="Manage versioned causal hypotheses, links, and association tests.",
    )
    hyp_sub = p_hyp.add_subparsers(dest="hypotheses_command", required=True)

    p_h_list = hyp_sub.add_parser("list", help="List causal hypotheses.")
    p_h_list.add_argument(
        "--status",
        default="all",
        choices=["all", "proposed", "active", "retired", "refuted"],
        help="Filter status.",
    )
    p_h_list.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_h_show = hyp_sub.add_parser(
        "show", help="Show hypothesis version history, links, and tests."
    )
    p_h_show.add_argument("key_or_id", help="Hypothesis key or UUID.")
    p_h_show.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_h_add = hyp_sub.add_parser("add", help="Add a proposed causal hypothesis.")
    p_h_add.add_argument("--key", required=True, help="Stable hypothesis_key.")
    p_h_add.add_argument("--title", required=True, help="Hypothesis title.")
    p_h_add.add_argument(
        "--cause-type",
        required=True,
        choices=["indicator", "signal_category", "parameter", "event"],
    )
    p_h_add.add_argument("--cause-ref", required=True)
    p_h_add.add_argument(
        "--effect-type",
        required=True,
        choices=["indicator", "signal_category", "parameter", "event"],
    )
    p_h_add.add_argument("--effect-ref", required=True)
    p_h_add.add_argument(
        "--direction",
        required=True,
        choices=["increases", "decreases", "shifts", "unclear"],
    )
    p_h_add.add_argument(
        "--evidence-basis",
        required=True,
        choices=["assumption", "literature", "empirical_association"],
    )
    p_h_add.add_argument("--author", required=True, help="Named human author.")
    p_h_add.add_argument("--mechanism", default="", help="Mechanism explanation.")
    p_h_add.add_argument("--rationale", default="", help="Rationale explanation.")
    p_h_add.add_argument("--expected-lag-value", type=float, default=None)
    p_h_add.add_argument("--expected-lag-unit", default=None)
    p_h_add.add_argument("--source-citation", default=None)
    p_h_add.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_h_act = hyp_sub.add_parser(
        "activate",
        help="Append an active version of a hypothesis (requires human author, mechanism, rationale).",
    )
    p_h_act.add_argument("key_or_id", help="Hypothesis key or UUID.")
    p_h_act.add_argument("--author", required=True, help="Named human author.")
    p_h_act.add_argument("--mechanism", default=None, help="Mechanism explanation.")
    p_h_act.add_argument("--rationale", default=None, help="Rationale explanation.")
    p_h_act.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_h_ret = hyp_sub.add_parser(
        "retire", help="Append a retired version of a hypothesis."
    )
    p_h_ret.add_argument("key_or_id", help="Hypothesis key or UUID.")
    p_h_ret.add_argument("--author", required=True, help="Named human author.")
    p_h_ret.add_argument("--rationale", default=None, help="Retirement rationale.")
    p_h_ret.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_h_link = hyp_sub.add_parser(
        "link",
        help="Link a hypothesis to a delta, signpost, claim, or simulation parameter.",
    )
    p_h_link.add_argument("key_or_id", help="Hypothesis key or UUID.")
    p_h_link.add_argument(
        "--linked-type",
        required=True,
        choices=["influence_delta", "signpost", "claim", "simulation_parameter"],
    )
    p_h_link.add_argument("--linked-ref", required=True)
    p_h_link.add_argument("--note", default=None)
    p_h_link.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_h_test = hyp_sub.add_parser(
        "test",
        help="Run adequacy-gated lagged Spearman association test on an indicator hypothesis.",
    )
    p_h_test.add_argument("key_or_id", help="Hypothesis key or UUID.")
    p_h_test.add_argument(
        "--lags", default="0,1,2,3", help="Comma-separated non-negative integer lags."
    )
    p_h_test.add_argument(
        "--permutations", type=int, default=500, help="Permutation null iterations."
    )
    p_h_test.add_argument("--seed", type=int, default=42, help="Random seed.")
    p_h_test.add_argument("--db-path", default=None, help="Path to SQLite database.")
    # trends
    p_trends = sub.add_parser(
        "trends", help="Run safeguarded trend detection and inspect stored results."
    )
    trends_sub = p_trends.add_subparsers(dest="trends_command", required=True)

    p_t_run = trends_sub.add_parser(
        "run",
        help="Run trend detection across world indicators, coverage-adjusted signals, and Tool Health.",
    )
    p_t_run.add_argument(
        "--min-length", type=int, default=20, help="Minimum series length."
    )
    p_t_run.add_argument(
        "--alpha", type=float, default=0.05, help="Significance level."
    )
    p_t_run.add_argument(
        "--null-runs", type=int, default=200, help="Permutation null runs."
    )
    p_t_run.add_argument("--seed", type=int, default=42, help="Random seed.")
    p_t_run.add_argument(
        "--snapshot", dest="snapshot_id", default=None, help="Optional snapshot ID."
    )
    p_t_run.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_t_list = trends_sub.add_parser(
        "list", help="List persisted trend detection results."
    )
    p_t_list.add_argument(
        "--scope",
        default="all",
        choices=["all", "world_indicator", "world_coverage_signal", "tool_health"],
    )
    p_t_list.add_argument("--db-path", default=None, help="Path to SQLite database.")
    # signposts
    p_sp = sub.add_parser(
        "signposts",
        help="Manage signposts and compute per-archetype indicator alignment.",
    )
    sp_sub = p_sp.add_subparsers(dest="signposts_command", required=True)

    p_sp_list = sp_sub.add_parser("list", help="List registered signposts.")
    p_sp_list.add_argument(
        "--config-path", default="config/signposts.yaml", help="Signposts YAML path."
    )
    p_sp_list.add_argument(
        "--status",
        default="all",
        choices=["all", "draft", "active"],
        help="Filter status.",
    )
    p_sp_list.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_sp_eval = sp_sub.add_parser("evaluate", help="Evaluate all active signposts.")
    p_sp_eval.add_argument(
        "--config-path", default="config/signposts.yaml", help="Signposts YAML path."
    )
    p_sp_eval.add_argument(
        "--snapshot", dest="snapshot_id", default=None, help="Optional snapshot ID."
    )
    p_sp_eval.add_argument("--seed", type=int, default=42, help="Random seed.")
    p_sp_eval.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_sp_align = sp_sub.add_parser(
        "alignment", help="Show per-archetype indicator alignment summary."
    )
    p_sp_align.add_argument(
        "--include-non-discriminating", action="store_true", default=False
    )
    p_sp_align.add_argument("--db-path", default=None, help="Path to SQLite database.")
    # triggers
    p_trig = sub.add_parser(
        "triggers", help="Inspect, sync, accept, or dismiss human review triggers."
    )
    trig_sub = p_trig.add_subparsers(dest="triggers_command", required=True)

    p_tr_list = trig_sub.add_parser("list", help="List review triggers.")
    p_tr_list.add_argument(
        "--status", default="open", choices=["open", "accepted", "dismissed", "all"]
    )
    p_tr_list.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_tr_show = trig_sub.add_parser("show", help="Show one review trigger.")
    p_tr_show.add_argument("trigger_id", help="Trigger UUID.")
    p_tr_show.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_tr_acc = trig_sub.add_parser(
        "accept", help="Accept a review trigger with reviewer name and note."
    )
    p_tr_acc.add_argument("trigger_id", help="Trigger UUID.")
    p_tr_acc.add_argument("--reviewer", required=True, help="Named human reviewer.")
    p_tr_acc.add_argument("--note", required=True, help="Decision note.")
    p_tr_acc.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_tr_dis = trig_sub.add_parser(
        "dismiss", help="Dismiss a review trigger with reviewer name and note."
    )
    p_tr_dis.add_argument("trigger_id", help="Trigger UUID.")
    p_tr_dis.add_argument("--reviewer", required=True, help="Named human reviewer.")
    p_tr_dis.add_argument("--note", required=True, help="Decision note.")
    p_tr_dis.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_tr_sync = trig_sub.add_parser(
        "sync",
        help="Create open triggers from eligible trends and signpost status changes.",
    )
    p_tr_sync.add_argument("--db-path", default=None, help="Path to SQLite database.")

    # refresh
    p_ref = sub.add_parser(
        "refresh",
        help="Plan or execute a digest-pinned, snapshot-frozen scenario refresh.",
    )
    p_ref.add_argument(
        "--snapshot",
        dest="snapshot_id",
        required=True,
        help="Frozen corpus snapshot ID.",
    )
    p_ref.add_argument(
        "--config",
        dest="config_path",
        default="config/refresh.yaml",
        help="Refresh YAML config path.",
    )
    p_ref.add_argument(
        "--execute",
        action="store_true",
        default=False,
        help="Execute refresh (default is dry-run).",
    )
    p_ref.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Print planned work without writing (default).",
    )
    p_ref.add_argument("--db-path", default=None, help="Path to SQLite database.")

    # release-compare
    p_rcmp = sub.add_parser("release-compare", help="Compare two scenario releases.")
    p_rcmp.add_argument("prev_release_id", help="Previous release ID.")
    p_rcmp.add_argument("curr_release_id", help="Current release ID.")
    p_rcmp.add_argument(
        "--include-multi-asi",
        action="store_true",
        default=False,
        help="Include schema v2.0 multi_asi scenarios (excluded by default).",
    )
    p_rcmp.add_argument("--db-path", default=None, help="Path to SQLite database.")

    # wildcards
    p_wc = sub.add_parser(
        "wildcards",
        help="Run wild-card stress tests and inspect archetype robustness profiles.",
    )
    wc_sub = p_wc.add_subparsers(dest="wildcards_command", required=True)

    p_wc_run = wc_sub.add_parser(
        "run", help="Apply documented wild-card perturbations and record coherence."
    )
    p_wc_run.add_argument(
        "--wildcards", default="config/wildcards.yaml", help="Wildcards YAML path."
    )
    p_wc_run.add_argument(
        "--matrix",
        default="config/consistency_matrix.yaml",
        help="Consistency matrix YAML path.",
    )
    p_wc_run.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_wc_prof = wc_sub.add_parser(
        "profile", help="Show latest archetype robustness profile."
    )
    p_wc_prof.add_argument("--db-path", default=None, help="Path to SQLite database.")

    # kg (Knowledge Graph)
    p_kg = sub.add_parser(
        "kg",
        help="Extract and query Knowledge Graph entities, mentions, and provenance.",
    )
    kg_sub = p_kg.add_subparsers(dest="kg_command", required=True)

    p_kg_ext = kg_sub.add_parser(
        "extract", help="Extract entity mentions from signals (dry-run by default)."
    )
    p_kg_ext.add_argument(
        "--db-path", default="data/oasios.db", help="Path to SQLite database."
    )
    p_kg_ext.add_argument(
        "--apply",
        action="store_true",
        help="Create .bak-<timestamp> backup and persist extracted mentions.",
    )
    p_kg_ext.add_argument(
        "--include-excluded",
        action="store_true",
        help="Include excluded signals.",
    )

    p_kg_sig = kg_sub.add_parser("signals", help="Find signals mentioning entity X.")
    p_kg_sig.add_argument(
        "--entity", required=True, help="Entity ID, canonical name, or alias."
    )
    p_kg_sig.add_argument(
        "--include-pending",
        action="store_true",
        help="Include pending_review mentions.",
    )
    p_kg_sig.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_kg_scen = kg_sub.add_parser(
        "scenarios", help="Find scenarios linked to signals about entity X."
    )
    p_kg_scen.add_argument(
        "--entity", required=True, help="Entity ID, canonical name, or alias."
    )
    p_kg_scen.add_argument(
        "--include-pending",
        action="store_true",
        help="Include pending_review mentions.",
    )
    p_kg_scen.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_kg_co = kg_sub.add_parser(
        "co-mentions",
        help="Find entities co-mentioned across independent sources (not corroboration).",
    )
    p_kg_co.add_argument(
        "--min-sources",
        type=int,
        default=2,
        help="Minimum independent sources (default: 2).",
    )
    p_kg_co.add_argument(
        "--include-pending",
        action="store_true",
        help="Include pending_review mentions.",
    )
    p_kg_co.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_kg_pend = kg_sub.add_parser(
        "pending", help="List entity mentions in pending_review state."
    )
    p_kg_pend.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_kg_prov = kg_sub.add_parser(
        "provenance",
        help="Trace provenance chain from a scenario to mentioned entities.",
    )
    p_kg_prov.add_argument("--scenario", required=True, help="Scenario ID.")
    p_kg_prov.add_argument("--db-path", default=None, help="Path to SQLite database.")

    # backtest
    p_bt = sub.add_parser(
        "backtest",
        help="Replay stored snapshots as of past dates and compare flagged trends/signposts.",
    )
    bt_sub = p_bt.add_subparsers(dest="backtest_command", required=True)

    p_bt_run = bt_sub.add_parser(
        "run",
        help="Run backtest against config/backtest_plan.yaml (dry-run by default).",
    )
    p_bt_run.add_argument(
        "--plan",
        default="config/backtest_plan.yaml",
        help="Path to backtest_plan.yaml.",
    )
    p_bt_run.add_argument("--snapshot-id", default=None, help="Optional snapshot ID.")
    p_bt_run.add_argument(
        "--apply",
        action="store_true",
        help="Create .bak-<timestamp> backup and persist backtest_runs.",
    )
    p_bt_run.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_bt_list = bt_sub.add_parser("list", help="List persisted backtest runs.")
    p_bt_list.add_argument("--db-path", default=None, help="Path to SQLite database.")

    p_bt_show = bt_sub.add_parser("show", help="Show details of a backtest run.")
    p_bt_show.add_argument("run_id", help="Backtest run ID.")
    p_bt_show.add_argument("--db-path", default=None, help="Path to SQLite database.")

    # elicit (Expert Elicitation & Delphi)
    p_el = sub.add_parser(
        "elicit",
        help="Manage anonymous expert elicitation panels, Delphi rounds, and aggregation.",
    )
    el_sub = p_el.add_subparsers(dest="elicit_command", required=True)

    p_el_cp = el_sub.add_parser("create-panel", help="Create an elicitation panel.")
    p_el_cp.add_argument("--name", required=True)
    p_el_cp.add_argument("--description", default="")
    p_el_cp.add_argument("--db-path", default=None)

    p_el_am = el_sub.add_parser("add-member", help="Add a pseudonymous panel member.")
    p_el_am.add_argument("--panel-id", required=True)
    p_el_am.add_argument("--pseudo-id", required=True)
    p_el_am.add_argument(
        "--type", dest="member_type", required=True, choices=["human", "llm"]
    )
    p_el_am.add_argument("--model-family", default=None)
    p_el_am.add_argument("--model-digest", default=None)
    p_el_am.add_argument("--db-path", default=None)

    p_el_sr = el_sub.add_parser("start-round", help="Start a new Delphi round.")
    p_el_sr.add_argument("--panel-id", required=True)
    p_el_sr.add_argument("--round-number", type=int, default=None)
    p_el_sr.add_argument("--instructions", default="")
    p_el_sr.add_argument("--db-path", default=None)

    p_el_aq = el_sub.add_parser(
        "add-question", help="Add a question linked to a claim or archetype."
    )
    p_el_aq.add_argument("--panel-id", required=True)
    p_el_aq.add_argument("--text", required=True)
    p_el_aq.add_argument("--claim-id", default=None)
    p_el_aq.add_argument("--archetype-id", default=None)
    p_el_aq.add_argument("--db-path", default=None)

    p_el_sub = el_sub.add_parser("submit", help="Submit an append-only response.")
    p_el_sub.add_argument("--round-id", required=True)
    p_el_sub.add_argument("--question-id", required=True)
    p_el_sub.add_argument("--member-id", required=True)
    p_el_sub.add_argument("--probability", type=float, default=None)
    p_el_sub.add_argument("--range-low", type=float, default=None)
    p_el_sub.add_argument("--range-high", type=float, default=None)
    p_el_sub.add_argument("--rationale", default="")
    p_el_sub.add_argument("--db-path", default=None)

    p_el_agg = el_sub.add_parser(
        "aggregate", help="Aggregate anonymized responses for a round question."
    )
    p_el_agg.add_argument("--round-id", required=True)
    p_el_agg.add_argument("--question-id", required=True)
    p_el_agg.add_argument("--min-respondents", type=int, default=3)
    p_el_agg.add_argument("--db-path", default=None)

    p_el_exp = el_sub.add_parser(
        "export", help="Export anonymized round results to JSON."
    )
    p_el_exp.add_argument("--panel-id", required=True)
    p_el_exp.add_argument("--round-id", required=True)
    p_el_exp.add_argument("--out", default=None)
    p_el_exp.add_argument("--min-respondents", type=int, default=3)
    p_el_exp.add_argument("--db-path", default=None)

    # external-forecasts
    p_ef = sub.add_parser(
        "external-forecasts",
        help="Ingest reviewed external probabilities, match to claims, and compare priors.",
    )
    ef_sub = p_ef.add_subparsers(dest="ef_command", required=True)

    p_ef_ing = ef_sub.add_parser(
        "ingest", help="Ingest an external forecast from a reviewed source."
    )
    p_ef_ing.add_argument("--source-id", required=True)
    p_ef_ing.add_argument("--question", required=True)
    p_ef_ing.add_argument("--probability", type=float, required=True)
    p_ef_ing.add_argument("--as-of", required=True)
    p_ef_ing.add_argument("--url", required=True)
    p_ef_ing.add_argument("--licence-note", required=True)
    p_ef_ing.add_argument("--archetype", default=None)
    p_ef_ing.add_argument("--parameter-name", default=None)
    p_ef_ing.add_argument("--db-path", default=None)

    p_ef_list = ef_sub.add_parser("list", help="List ingested external forecasts.")
    p_ef_list.add_argument("--source-id", default=None)
    p_ef_list.add_argument("--db-path", default=None)

    p_ef_match = ef_sub.add_parser(
        "match", help="Manually link an external forecast to a claim."
    )
    p_ef_match.add_argument("--forecast-id", required=True)
    p_ef_match.add_argument("--claim-id", required=True)
    p_ef_match.add_argument(
        "--quality", required=True, choices=["exact", "close", "partial"]
    )
    p_ef_match.add_argument("--matched-by", required=True)
    p_ef_match.add_argument("--notes", default="")
    p_ef_match.add_argument("--db-path", default=None)

    p_ef_sug = ef_sub.add_parser(
        "suggest", help="Suggest candidate claim matches for human review."
    )
    p_ef_sug.add_argument("--forecast-id", required=True)
    p_ef_sug.add_argument("--db-path", default=None)

    # simulate (Quantitative Backbone)
    p_sim = sub.add_parser(
        "simulate",
        help="Run deterministic scenario trajectories, sensitivity analysis, and indicator comparisons.",
    )
    sim_sub = p_sim.add_subparsers(dest="simulate_command", required=True)

    p_sim_run = sim_sub.add_parser(
        "run", help="Run simulation model (dry-run by default)."
    )
    p_sim_run.add_argument(
        "--model", default="system_dynamics", choices=["system_dynamics", "agent_race"]
    )
    p_sim_run.add_argument("--scenario-id", default=None)
    p_sim_run.add_argument("--seed", type=int, default=42)
    p_sim_run.add_argument(
        "--calibrated", action="store_true", help="Explicitly mark run as calibrated."
    )
    p_sim_run.add_argument("--config", default="config/simulation_models.yaml")
    p_sim_run.add_argument(
        "--apply",
        action="store_true",
        help="Create .bak-<timestamp> backup and persist simulation_runs.",
    )
    p_sim_run.add_argument("--db-path", default=None)

    p_sim_sens = sim_sub.add_parser(
        "sensitivity", help="Run OAT and Morris sensitivity analysis."
    )
    p_sim_sens.add_argument(
        "--model", default="system_dynamics", choices=["system_dynamics", "agent_race"]
    )
    p_sim_sens.add_argument("--trajectories", type=int, default=10)
    p_sim_sens.add_argument("--seed", type=int, default=42)
    p_sim_sens.add_argument("--config", default="config/simulation_models.yaml")

    p_sim_list = sim_sub.add_parser("list", help="List persisted simulation runs.")
    p_sim_list.add_argument("--scenario-id", default=None)
    p_sim_list.add_argument("--db-path", default=None)

    # api
    p_api = sub.add_parser("api", help="Run the local read-only OASIOS REST API.")
    api_sub = p_api.add_subparsers(dest="api_command", required=True)
    p_api_serve = api_sub.add_parser(
        "serve", help="Start local API server on 127.0.0.1."
    )
    p_api_serve.add_argument("--host", default="127.0.0.1")
    p_api_serve.add_argument("--port", type=int, default=8000)
    p_api_serve.add_argument("--db-path", default=None)

    # export (Open Provenance Bundle)
    p_exp = sub.add_parser(
        "export",
        help="Export or verify a reproducible PROV-JSON or RO-Crate release bundle.",
    )
    p_exp.add_argument(
        "action",
        nargs="?",
        default=None,
        choices=["verify"],
        help="Optional 'verify' action.",
    )
    p_exp.add_argument(
        "bundle",
        nargs="?",
        default=None,
        help="Bundle directory path when running 'export verify BUNDLE'.",
    )
    p_exp.add_argument("--release", default=None, help="Release ID to export.")
    p_exp.add_argument(
        "--format",
        dest="export_format",
        default="prov",
        choices=["prov", "rocrate"],
        help="Bundle format (prov or rocrate).",
    )
    p_exp.add_argument("--out", default=None, help="Output bundle directory.")
    p_exp.add_argument("--db-path", default=None, help="Path to SQLite database.")

    # compose (Session 22)
    p_comp = sub.add_parser(
        "compose",
        help="Plan or compose Multi-ASI scenarios from parent scenarios.",
    )
    p_comp.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Print planned parent sets, rejections, and count without writing (default).",
    )
    p_comp.add_argument(
        "--apply",
        action="store_true",
        default=False,
        help="Execute composition (requires approved config/composition.yaml and pinned digest).",
    )
    p_comp.add_argument(
        "--model-digest",
        required=True,
        help="Pinned model digest (cannot be empty or 'latest').",
    )
    p_comp.add_argument("--config-path", default="config/composition.yaml")
    p_comp.add_argument(
        "--exclusions-path", default="config/composition_exclusions.yaml"
    )
    p_comp.add_argument("--arity", type=int, default=2, choices=[2, 3])
    p_comp.add_argument("--limit", type=int, default=10)
    p_comp.add_argument("--seed", type=int, default=42)
    p_comp.add_argument("--db-path", default=None, help="Path to SQLite database.")

    # backup
    p_backup = sub.add_parser(
        "backup",
        help="Create a timestamped SQLite backup (.bak-<UTC>) of the database.",
    )
    p_backup.add_argument("--db-path", default=None, help="Path to SQLite database.")

    # backups
    p_backups = sub.add_parser(
        "backups",
        help="List or prune timestamped database backups (.bak-*).",
    )
    p_backups.add_argument("--db-path", default=None, help="Path to SQLite database.")
    p_backups.add_argument(
        "--prune",
        action="store_true",
        default=False,
        help="Delete older backups beyond --keep N (requires confirmation).",
    )
    p_backups.add_argument(
        "--keep",
        type=int,
        default=None,
        help="Number of newest backups to retain when using --prune.",
    )
    p_backups.add_argument(
        "-y",
        "--yes",
        action="store_true",
        default=False,
        help="Confirm pruning without interactive prompt.",
    )

    return parser
