"""OASIOS unified application entry point."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

from analysis.statistical_runner import run_statistical_comparison
from core.execution_manager import ExecutionManager
from core.resource_manager import ResourceManager
from interface import open_services
from interface.signal_view import run_signal_scrape


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="oasios",
        description="OASIOS Observatory unified CLI and dashboard launcher.",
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


def _parse_utc_iso(raw: Optional[str]) -> Optional[Any]:
    from datetime import datetime, timezone

    if not raw or not str(raw).strip():
        return None
    s = str(raw).strip()
    if s.endswith("Z") or s.endswith("z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _find_stale_running_experiments(
    ctx: Any,
    *,
    stale_hours: float = 24.0,
) -> list[dict[str, Any]]:
    from datetime import datetime, timedelta, timezone

    running = ctx.experiments.get_by_status("running")
    if not running:
        return []

    cutoff = datetime.now(timezone.utc) - timedelta(hours=float(stale_hours))
    stale: list[dict[str, Any]] = []
    for exp in running:
        exp_id = str(exp.get("id") or "")
        latest_cp: Optional[str] = None
        try:
            row = ctx.database.fetchone(
                "SELECT MAX(updated_at) AS latest_cp FROM run_checkpoints WHERE experiment_id = ?",
                (exp_id,),
            )
            if row is not None:
                latest_cp = row["latest_cp"]
        except Exception:
            latest_cp = None

        last_activity = (
            latest_cp
            or exp.get("started_at")
            or exp.get("updated_at")
            or exp.get("created_at")
        )
        last_dt = _parse_utc_iso(last_activity)
        if last_dt is None or last_dt < cutoff:
            stale.append(
                {
                    "id": exp_id,
                    "name": exp.get("name"),
                    "status": exp.get("status"),
                    "created_at": exp.get("created_at"),
                    "last_checkpoint_at": latest_cp,
                    "last_activity_at": last_activity,
                    "suggested_command": f"python main.py mark-abandoned {exp_id}",
                }
            )
    return stale


def _cmd_health(
    db_path: Optional[str],
    check_ollama: bool,
    stale_hours: float = 24.0,
) -> dict[str, Any]:
    ctx = open_services(db_path=db_path, with_ollama=check_ollama)
    try:
        snap = ResourceManager().snapshot("health")
        ollama_status: dict[str, Any] = {
            "checked": check_ollama,
            "model": ctx.config.get("ollama.model", "Gemma3:4b"),
        }
        if check_ollama and ctx.ollama_client is not None:
            try:
                ctx.ollama_client.require_connection()
                ollama_status["connected"] = True
            except Exception as exc:
                ollama_status["connected"] = False
                ollama_status["error"] = str(exc)

        stale_running = _find_stale_running_experiments(ctx, stale_hours=stale_hours)

        return {
            "status": "ok",
            "database": {
                "path": str(ctx.db_path),
                "experiments": ctx.experiments.count(),
                "parameter_sets": ctx.parameters.count(),
                "scenarios": ctx.scenarios.count(),
                "scenarios_validated": ctx.scenarios.count(status="validated"),
                "signals": ctx.signals.count(),
                "evolution_generations": ctx.evolution.count_generations(),
            },
            "stale_running_experiments": stale_running,
            "resource_telemetry": {
                "process_rss_mb": snap.process_rss_mb,
                "system_available_mb": snap.system_available_mb,
                "load_avg_1m": snap.load_avg_1m,
            },
            "ollama": ollama_status,
        }
    finally:
        ctx.close()


def _cmd_mark_abandoned(
    experiment_id: str,
    db_path: Optional[str],
    assume_yes: bool = False,
) -> tuple[int, dict[str, Any]]:
    ctx = open_services(db_path=db_path, with_ollama=False)
    try:
        exp = ctx.experiments.get_by_id(experiment_id)
        if exp is None:
            return 1, {
                "status": "error",
                "error": f"Experiment not found: {experiment_id}",
            }
        if exp.get("status") != "running":
            return 1, {
                "status": "error",
                "error": (
                    f"Experiment {experiment_id} has status {exp.get('status')!r}, "
                    "not 'running'."
                ),
            }
        if not assume_yes:
            try:
                ans = input(
                    f"Mark running experiment {experiment_id} ({exp.get('name')}) "
                    "as abandoned (status='cancelled')? [y/N]: "
                )
            except (EOFError, KeyboardInterrupt):
                ans = ""
            if ans.strip().lower() not in {"y", "yes"}:
                return 1, {
                    "status": "aborted",
                    "experiment_id": experiment_id,
                    "experiment_status": "running",
                }
        ctx.experiments.update_status(experiment_id, "cancelled")
        return 0, {
            "status": "ok",
            "experiment_id": experiment_id,
            "previous_status": "running",
            "new_status": "cancelled",
        }
    finally:
        ctx.close()


def _resolve_db_path(db_path: Optional[str]) -> Path:
    if db_path:
        return Path(db_path)
    from core.config_manager import ConfigManager

    cfg = ConfigManager()
    return Path(str(cfg.get("database.path", "data/oasios.db")))


def _list_db_backups(db_file: Path) -> list[Path]:
    pattern = f"{db_file.name}.bak-*"
    candidates = [p for p in db_file.parent.glob(pattern) if p.is_file()]
    candidates.sort(key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
    return candidates


def _cmd_backup(db_path: Optional[str]) -> tuple[int, dict[str, Any]]:
    import sqlite3
    from datetime import datetime, timezone

    db_file = _resolve_db_path(db_path)
    if not db_file.exists():
        return 1, {"status": "error", "error": f"Database not found: {db_file}"}

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    bak_path = db_file.with_name(f"{db_file.name}.bak-{ts}")
    idx = 1
    while bak_path.exists():
        bak_path = db_file.with_name(f"{db_file.name}.bak-{ts}-{idx}")
        idx += 1

    src_conn = sqlite3.connect(str(db_file))
    dst_conn = sqlite3.connect(str(bak_path))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    return 0, {
        "status": "ok",
        "database": str(db_file),
        "backup_path": str(bak_path),
        "size_bytes": bak_path.stat().st_size,
    }


def _cmd_backups(
    db_path: Optional[str],
    *,
    prune: bool = False,
    keep: Optional[int] = None,
    assume_yes: bool = False,
) -> tuple[int, dict[str, Any]]:
    db_file = _resolve_db_path(db_path)
    backups = _list_db_backups(db_file) if db_file.parent.exists() else []

    if not prune:
        return 0, {
            "database": str(db_file),
            "count": len(backups),
            "backups": [
                {
                    "path": str(b),
                    "name": b.name,
                    "size_bytes": b.stat().st_size,
                }
                for b in backups
            ],
        }

    if keep is None or keep < 0:
        return 1, {
            "status": "error",
            "error": "--prune requires --keep N with N >= 0.",
        }

    to_keep = backups[:keep]
    to_delete = backups[keep:]
    if not to_delete:
        return 0, {
            "status": "ok",
            "database": str(db_file),
            "kept": [str(b) for b in to_keep],
            "deleted": [],
            "message": "Nothing to prune.",
        }

    print("Backups scheduled for deletion:")
    for b in to_delete:
        print(f"  - {b} ({b.stat().st_size} bytes)")

    if not assume_yes:
        try:
            ans = input(f"Delete {len(to_delete)} backup file(s)? [y/N]: ")
        except (EOFError, KeyboardInterrupt):
            ans = ""
        if ans.strip().lower() not in {"y", "yes"}:
            return 1, {
                "status": "aborted",
                "database": str(db_file),
                "would_delete": [str(b) for b in to_delete],
                "deleted": [],
            }

    deleted: list[str] = []
    for b in to_delete:
        b.unlink()
        deleted.append(str(b))

    return 0, {
        "status": "ok",
        "database": str(db_file),
        "kept": [str(b) for b in to_keep],
        "deleted": deleted,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Initialize and execute the OASIOS application CLI or dashboard."""
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command is None:
        parser.print_help()
        return 0

    if args.command == "dashboard":
        dash_file = Path(__file__).resolve().parent / "interface" / "dashboard.py"
        cmd = [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(dash_file),
            "--server.port",
            str(args.port),
        ]
        return subprocess.call(cmd)

    if args.command == "health":
        report = _cmd_health(
            args.db_path,
            args.check_ollama,
            stale_hours=float(getattr(args, "stale_hours", 24.0)),
        )
        print(json.dumps(report, indent=2))
        return 0

    if args.command == "mark-abandoned":
        code, payload = _cmd_mark_abandoned(
            args.experiment_id,
            args.db_path,
            assume_yes=bool(getattr(args, "yes", False)),
        )
        print(json.dumps(payload, indent=2))
        return code

    if args.command == "scrape":
        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            res = run_signal_scrape(
                ctx,
                source=args.source,
                query=args.query,
                feed_urls=args.feed_url,
                max_items=args.max_items,
                allow_unreviewed=args.allow_unreviewed,
            )
            print(json.dumps(res, indent=2))
            return 0
        finally:
            ctx.close()

    if args.command == "analyze":
        ctx = open_services(
            db_path=args.db_path, with_ollama=False, snapshot_id=args.snapshot_id
        )
        try:
            from analysis.diversity import (
                compare_matrix_before_and_after,
                filter_scenarios_by_schema,
            )

            all_scenarios = ctx.scenarios.get_all()
            filtered_scenarios, schema_meta = filter_scenarios_by_schema(
                all_scenarios,
                include_multi_asi=bool(getattr(args, "include_multi_asi", False)),
            )
            report = ctx.analysis_manager.run_full_report()
            report["schema_comparability"] = schema_meta
            try:
                from parameter_engine.consistency_matrix import load_consistency_matrix

                matrix = load_consistency_matrix()
                report["matrix_coverage"] = matrix.compute_coverage(
                    existing_scenarios=filtered_scenarios
                )
                report["diversity_before_after"] = compare_matrix_before_and_after(
                    list(range(1000, 1015)),
                    n_bootstrap=60,
                    seed=42,
                )
            except Exception as _exc:
                report["diversity_before_after_error"] = str(_exc)
            snap_id = (
                str(ctx.active_snapshot["id"])
                if getattr(ctx, "active_snapshot", None)
                else None
            )
            report["snapshot_id"] = snap_id
            if hasattr(ctx, "snapshots") and ctx.snapshots is not None:
                try:
                    ctx.snapshots.record_analysis_run(
                        snapshot_id=snap_id, summary=report
                    )
                except Exception:
                    pass
            print(json.dumps(report, indent=2, default=str))
            return 0
        finally:
            ctx.close()

    if args.command == "stats":
        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            from analysis.diversity import filter_scenarios_by_schema

            _, schema_meta = filter_scenarios_by_schema(
                ctx.scenarios.get_all(),
                include_multi_asi=bool(getattr(args, "include_multi_asi", False)),
            )
            report = run_statistical_comparison(
                ctx.experiments,
                ctx.parameters,
                ctx.signals,
                ctx.scenarios,
                baseline_method=args.baseline,
            )
            report["schema_comparability"] = schema_meta
            print(json.dumps(report, indent=2, default=str))
            return 0
        finally:
            ctx.close()

    if args.command == "report":
        from analysis.pdf_report import (
            generate_pdf_report,
            generate_scenarios_report,
            generate_signals_report,
        )

        if args.section == "scenarios_detail":
            lim = args.limit if args.limit is not None else 10
            out_path = generate_scenarios_report(
                args.output,
                db_path=args.db_path,
                limit=lim,
                method=args.method,
                status=args.status,
                model_name=args.model,
                seed=args.seed,
                min_horizon=args.min_horizon,
                max_horizon=args.max_horizon,
                takeoff_speed=args.takeoff_speed,
                param_filters=args.param_filter,
                allow_dirty=args.allow_dirty,
                snapshot_id=args.snapshot_id,
            )
            print(
                json.dumps(
                    {
                        "status": "ok",
                        "output": str(out_path),
                        "sections": ["scenarios_detail"],
                        "limit": lim,
                    },
                    indent=2,
                )
            )
            return 0

        if args.section == "signals_detail":
            lim = args.limit if args.limit is not None else 100
            out_path = generate_signals_report(
                args.output,
                db_path=args.db_path,
                limit=lim,
                classification=args.classification,
                source_name=args.signal_source,
                signal_type=args.signal_type,
                min_relevance=args.min_relevance,
                min_confidence=args.min_confidence,
                reviewed_only=not args.allow_unreviewed,
                date_from=args.date_from,
                date_to=args.date_to,
                query=args.query,
                allow_dirty=args.allow_dirty,
            )
            print(
                json.dumps(
                    {
                        "status": "ok",
                        "output": str(out_path),
                        "sections": ["signals_detail"],
                        "limit": lim,
                    },
                    indent=2,
                )
            )
            return 0

        from analysis.pdf_report import REPORT_TYPES

        rtype = getattr(args, "report_type", "full")
        sections = (
            list(REPORT_TYPES[rtype]) if args.section == "full" else [args.section]
        )
        out_path = generate_pdf_report(
            args.output,
            db_path=args.db_path,
            sections=sections,
            report_type=rtype,
            reviewed_only=not args.allow_unreviewed,
            allow_dirty=args.allow_dirty,
            allow_pending_definitions=True,
            snapshot_id=args.snapshot_id,
        )
        print(
            json.dumps(
                {"status": "ok", "output": str(out_path), "sections": sections},
                indent=2,
            )
        )
        return 0
    if args.command == "collect":
        from signal_intelligence.scheduled_collector import collect_reviewed_sources

        if not args.all_reviewed and not args.source:
            parser.error("collect requires --all-reviewed or at least one --source")
        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            res = collect_reviewed_sources(
                signal_repository=ctx.signals,
                collection_repository=ctx.collection,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                sources=args.source if args.source else None,
                query=args.query,
                max_items=args.max_items,
                anomaly_factor=args.anomaly_factor,
            )
            print(json.dumps(res, indent=2, default=str))
            return 0
        finally:
            ctx.close()

    if args.command == "coverage":
        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            rows = ctx.collection.get_weekly_coverage(
                weeks=args.weeks,
                anomaly_factor=args.anomaly_factor,
            )
            print(
                json.dumps(
                    {
                        "weeks": args.weeks,
                        "anomaly_factor": args.anomaly_factor,
                        "coverage": rows,
                    },
                    indent=2,
                    default=str,
                )
            )
            return 0
        finally:
            ctx.close()

    if args.command == "alerts":
        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            rows = ctx.collection.get_alerts(status=args.status, source_id=args.source)
            print(
                json.dumps(
                    {"status": args.status, "count": len(rows), "alerts": rows},
                    indent=2,
                    default=str,
                )
            )
            return 0
        finally:
            ctx.close()
    if args.command == "claims":
        from datetime import date as _date

        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            if args.claims_command == "add":
                row = ctx.claims.create_claim(
                    title=args.title,
                    indicator=args.indicator,
                    threshold_value=args.threshold_value,
                    threshold_unit=args.threshold_unit,
                    threshold_direction=args.threshold_direction,
                    resolution_date=args.resolution_date,
                    resolution_source=args.resolution_source,
                    predicted_outcome=args.predicted_outcome,
                    predicted_probability=args.predicted_probability,
                    baseline_method=args.baseline_method,
                    baseline_value=args.baseline_value,
                    scenario_id=args.scenario_id,
                    archetype=args.archetype,
                    assessed_by=args.assessed_by,
                    model_digest=args.model_digest,
                    prompt_hash=args.prompt_hash,
                    created_by=args.created_by,
                )
                print(json.dumps(row, indent=2, default=str))
                return 0
            if args.claims_command == "list":
                rows = ctx.claims.list_claims(status=args.status)
                print(
                    json.dumps(
                        {"counts": ctx.claims.get_claim_counts(), "claims": rows},
                        indent=2,
                        default=str,
                    )
                )
                return 0
            if args.claims_command == "show":
                row = ctx.claims.get_claim(args.claim_id)
                if row is None:
                    print(
                        json.dumps({"error": f"Claim not found: {args.claim_id}"}),
                        file=sys.stderr,
                    )
                    return 1
                print(json.dumps(row, indent=2, default=str))
                return 0
            if args.claims_command == "resolve":
                res = ctx.claims.resolve_claim(
                    claim_id=args.claim_id,
                    outcome=args.outcome,
                    source_url=args.source_url,
                    recorded_by=args.recorded_by,
                    observed_value=args.observed_value,
                    notes=args.notes,
                    supersedes_id=args.supersedes_id,
                )
                print(json.dumps(res, indent=2, default=str))
                return 0
            if args.claims_command == "due":
                as_of = _date.fromisoformat(args.as_of) if args.as_of else None
                rows = ctx.claims.get_due_claims(as_of_date=as_of)
                print(
                    json.dumps(
                        {"count": len(rows), "due_claims": rows}, indent=2, default=str
                    )
                )
                return 0
            if args.claims_command == "score":
                from database.repositories.external_forecast_repository import (
                    ExternalForecastRepository,
                )
                from forecasting.scoring import plot_calibration_curve, score_claims

                all_claims = ctx.claims.list_claims(status="all")
                matched_ext = ExternalForecastRepository(
                    ctx.database
                ).get_matched_external_probabilities()
                ext_probs = {k: float(v["probability"]) for k, v in matched_ext.items()}
                scored = score_claims(
                    all_claims,
                    min_resolved_for_curve=int(args.min_resolved),
                    num_bins=int(args.num_bins),
                    external_probabilities=ext_probs or None,
                )
                if args.plot_out:
                    plotted = plot_calibration_curve(
                        scored["reliability"], args.plot_out
                    )
                    scored["plot_path"] = str(plotted) if plotted else None
                print(json.dumps(scored, indent=2, default=str))
                return 0
        finally:
            ctx.close()
    if args.command == "snapshot":
        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            if args.snapshot_command == "create":
                row = ctx.snapshots.create_snapshot(
                    label=args.label,
                    snapshots_dir=args.out_dir,
                    influence_model_version=str(
                        ctx.config.get(
                            "evidence_influence.model_version", "influence-v1.0"
                        )
                    ),
                )
                print(json.dumps(row, indent=2, default=str))
                return 0
            if args.snapshot_command == "list":
                rows = ctx.snapshots.list_snapshots()
                print(
                    json.dumps(
                        {"count": len(rows), "snapshots": rows}, indent=2, default=str
                    )
                )
                return 0
            if args.snapshot_command == "verify":
                res = ctx.snapshots.verify_snapshot(args.snapshot_id)
                print(json.dumps(res, indent=2, default=str))
                return 0 if res.get("valid") else 1
            if args.snapshot_command == "export":
                dest = ctx.snapshots.export_snapshot(args.snapshot_id, args.output)
                print(
                    json.dumps(
                        {"snapshot_id": args.snapshot_id, "exported_to": str(dest)},
                        indent=2,
                    )
                )
                return 0
        finally:
            ctx.close()
    if args.command == "indicators":
        from datetime import date as _date

        from signal_intelligence.indicator_collector import collect_indicators

        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            if args.indicators_command == "list":
                ctx.indicators.sync_from_config(args.config_path)
                summary = ctx.indicators.get_indicator_summary()
                print(
                    json.dumps(
                        {"count": len(summary), "indicators": summary},
                        indent=2,
                        default=str,
                    )
                )
                return 0
            if args.indicators_command == "show":
                ind = ctx.indicators.get_indicator(args.indicator_id)
                if ind is None:
                    print(
                        json.dumps(
                            {"error": f"Indicator not found: {args.indicator_id}"}
                        ),
                        file=sys.stderr,
                    )
                    return 1
                obs = ctx.indicators.get_observations(args.indicator_id)
                print(
                    json.dumps(
                        {"indicator": ind, "observations": obs}, indent=2, default=str
                    )
                )
                return 0
            if args.indicators_command == "collect":
                ctx.indicators.sync_from_config(args.config_path)
                res = collect_indicators(
                    indicator_repository=ctx.indicators,
                    indicator_ids=args.indicator,
                )
                print(json.dumps(res, indent=2, default=str))
                return 0
            if args.indicators_command == "freshness":
                as_of = _date.fromisoformat(args.as_of) if args.as_of else None
                alerts = ctx.indicators.check_freshness(
                    as_of_date=as_of, grace_days=args.grace_days
                )
                summary = ctx.indicators.get_indicator_summary(
                    as_of_date=as_of, grace_days=args.grace_days
                )
                stale = [s for s in summary if s.get("freshness") == "stale"]
                print(
                    json.dumps(
                        {
                            "stale_count": len(stale),
                            "alerts_created": len(alerts),
                            "alerts": alerts,
                        },
                        indent=2,
                        default=str,
                    )
                )
                return 0
            if args.indicators_command == "adequacy":
                from analysis.adequacy import (
                    evaluate_all_indicators,
                    evaluate_indicator_adequacy,
                )

                ctx.indicators.sync_from_config(args.indicators_config)
                if args.indicator:
                    res = evaluate_indicator_adequacy(
                        ctx.indicators,
                        args.indicator,
                        config_path=args.config_path,
                    )
                    print(json.dumps(res, indent=2, default=str))
                    return 0
                if not args.all:
                    parser.error("indicators adequacy requires --indicator ID or --all")
                rows = evaluate_all_indicators(
                    ctx.indicators, config_path=args.config_path
                )
                print(
                    json.dumps(
                        {"count": len(rows), "evaluations": rows}, indent=2, default=str
                    )
                )
                return 0
            if args.indicators_command == "backfill":
                from signal_intelligence.indicator_collector import backfill_indicator

                ctx.indicators.sync_from_config(args.indicators_config)
                res = backfill_indicator(
                    indicator_repository=ctx.indicators,
                    indicator_id=args.indicator,
                )
                print(json.dumps(res, indent=2, default=str))
                return 0
        finally:
            ctx.close()
    if args.command == "hypotheses":
        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            if args.hypotheses_command == "list":
                rows = ctx.hypotheses.list_hypotheses(status=args.status)
                print(
                    json.dumps(
                        {"count": len(rows), "hypotheses": rows}, indent=2, default=str
                    )
                )
                return 0
            if args.hypotheses_command == "show":
                row = ctx.hypotheses.get_hypothesis(args.key_or_id)
                if row is None:
                    print(
                        json.dumps(
                            {"error": f"Hypothesis not found: {args.key_or_id}"}
                        ),
                        file=sys.stderr,
                    )
                    return 1
                print(json.dumps(row, indent=2, default=str))
                return 0
            if args.hypotheses_command == "add":
                row = ctx.hypotheses.create_hypothesis(
                    hypothesis_key=args.key,
                    title=args.title,
                    cause_type=args.cause_type,
                    cause_ref=args.cause_ref,
                    effect_type=args.effect_type,
                    effect_ref=args.effect_ref,
                    direction=args.direction,
                    evidence_basis=args.evidence_basis,
                    author=args.author,
                    status="proposed",
                    mechanism=args.mechanism,
                    rationale=args.rationale,
                    expected_lag_value=args.expected_lag_value,
                    expected_lag_unit=args.expected_lag_unit,
                    source_citation=args.source_citation,
                )
                print(json.dumps(row, indent=2, default=str))
                return 0
            if args.hypotheses_command == "activate":
                row = ctx.hypotheses.activate_hypothesis(
                    args.key_or_id,
                    author=args.author,
                    mechanism=args.mechanism,
                    rationale=args.rationale,
                )
                print(json.dumps(row, indent=2, default=str))
                return 0
            if args.hypotheses_command == "retire":
                row = ctx.hypotheses.retire_hypothesis(
                    args.key_or_id,
                    author=args.author,
                    rationale=args.rationale,
                )
                print(json.dumps(row, indent=2, default=str))
                return 0
            if args.hypotheses_command == "link":
                latest = ctx.hypotheses.get_latest_version(args.key_or_id)
                if latest is None:
                    print(
                        json.dumps(
                            {"error": f"Hypothesis not found: {args.key_or_id}"}
                        ),
                        file=sys.stderr,
                    )
                    return 1
                lnk = ctx.hypotheses.add_link(
                    hypothesis_id=str(latest["id"]),
                    linked_type=args.linked_type,
                    linked_ref=args.linked_ref,
                    note=args.note,
                )
                print(json.dumps(lnk, indent=2, default=str))
                return 0
            if args.hypotheses_command == "test":
                from analysis.hypothesis_tests import run_hypothesis_association_test

                lags = [int(x.strip()) for x in str(args.lags).split(",") if x.strip()]
                results = run_hypothesis_association_test(
                    ctx.hypotheses,
                    ctx.indicators,
                    args.key_or_id,
                    lags=lags,
                    n_permutations=args.permutations,
                    seed=args.seed,
                )
                print(
                    json.dumps(
                        {"count": len(results), "tests": results}, indent=2, default=str
                    )
                )
                return 0
        finally:
            ctx.close()
    if args.command == "trends":
        from analysis.trend_detection import run_trend_detection

        ctx = open_services(
            db_path=args.db_path,
            with_ollama=False,
            snapshot_id=getattr(args, "snapshot_id", None),
        )
        try:
            if args.trends_command == "run":
                res = run_trend_detection(
                    indicator_repository=ctx.indicators,
                    collection_repository=ctx.collection,
                    trend_repository=ctx.trends,
                    min_length=args.min_length,
                    alpha=args.alpha,
                    n_null=args.null_runs,
                    seed=args.seed,
                    snapshot_id=args.snapshot_id,
                )
                print(json.dumps(res, indent=2, default=str))
                return 0
            if args.trends_command == "list":
                rows = ctx.trends.list_trend_results(scope=args.scope)
                print(
                    json.dumps(
                        {"count": len(rows), "trends": rows}, indent=2, default=str
                    )
                )
                return 0
        finally:
            ctx.close()
    if args.command == "signposts":
        from analysis.signpost_evaluator import (
            compute_alignment_summary,
            evaluate_all_signposts,
        )

        ctx = open_services(
            db_path=args.db_path,
            with_ollama=False,
            snapshot_id=getattr(args, "snapshot_id", None),
        )
        try:
            if args.signposts_command == "list":
                ctx.signposts.sync_from_config(args.config_path)
                rows = ctx.signposts.list_signposts(status=args.status)
                print(
                    json.dumps(
                        {"count": len(rows), "signposts": rows}, indent=2, default=str
                    )
                )
                return 0
            if args.signposts_command == "evaluate":
                ctx.signposts.sync_from_config(args.config_path)
                res = evaluate_all_signposts(
                    signpost_repository=ctx.signposts,
                    indicator_repository=ctx.indicators,
                    trend_repository=ctx.trends,
                    signal_repository=ctx.signals,
                    snapshot_id=args.snapshot_id,
                    seed=args.seed,
                )
                print(json.dumps(res, indent=2, default=str))
                return 0
            if args.signposts_command == "alignment":
                summary = compute_alignment_summary(
                    signpost_repository=ctx.signposts,
                    include_non_discriminating=bool(args.include_non_discriminating),
                )
                print(json.dumps(summary, indent=2, default=str))
                return 0
        finally:
            ctx.close()
    if args.command == "triggers":
        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            if args.triggers_command == "list":
                rows = ctx.triggers.list_triggers(status=args.status)
                print(
                    json.dumps(
                        {"count": len(rows), "triggers": rows}, indent=2, default=str
                    )
                )
                return 0
            if args.triggers_command == "show":
                row = ctx.triggers.get_trigger(args.trigger_id)
                if row is None:
                    print(
                        json.dumps({"error": f"Trigger not found: {args.trigger_id}"}),
                        file=sys.stderr,
                    )
                    return 1
                print(json.dumps(row, indent=2, default=str))
                return 0
            if args.triggers_command in ("accept", "dismiss"):
                dec = "accepted" if args.triggers_command == "accept" else "dismissed"
                row = ctx.triggers.decide_trigger(
                    args.trigger_id,
                    decision=dec,
                    reviewer=args.reviewer,
                    note=args.note,
                )
                print(json.dumps(row, indent=2, default=str))
                return 0
            if args.triggers_command == "sync":
                res = ctx.triggers.sync_triggers_from_results()
                print(json.dumps(res, indent=2))
                return 0
        finally:
            ctx.close()

    if args.command == "refresh":
        from analysis.release_refresh import run_scheduled_refresh

        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            res = run_scheduled_refresh(
                ctx,
                snapshot_id=args.snapshot_id,
                config_path=args.config_path,
                dry_run=not bool(args.execute),
            )
            print(json.dumps(res, indent=2, default=str))
            return 0
        finally:
            ctx.close()

    if args.command == "release-compare":
        from analysis.release_refresh import compare_releases

        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            res = compare_releases(
                ctx,
                args.prev_release_id,
                args.curr_release_id,
                include_multi_asi=bool(getattr(args, "include_multi_asi", False)),
            )
            print(json.dumps(res, indent=2, default=str))
            return 0
        finally:
            ctx.close()

    if args.command == "wildcards":
        from analysis.wildcard_stress import run_wildcard_stress_test
        from interface.wildcards_view import load_wildcards_overview

        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            if args.wildcards_command == "run":
                res = run_wildcard_stress_test(
                    ctx,
                    wildcards_path=args.wildcards,
                    matrix_path=args.matrix,
                    persist=True,
                )
                print(
                    json.dumps(
                        {
                            "run_id": res["run_id"],
                            "matrix_version": res["matrix_version"],
                            "n_scenarios": res["n_scenarios"],
                            "n_wildcards": res["n_wildcards"],
                            "n_runs": res["n_runs"],
                            "robustness_profile": res["robustness_profile"],
                        },
                        indent=2,
                    )
                )
                return 0
            if args.wildcards_command == "profile":
                ov = load_wildcards_overview(ctx)
                print(json.dumps(ov, indent=2, default=str))
                return 0
        finally:
            ctx.close()

    if args.command == "kg":
        from signal_intelligence.knowledge_graph import KnowledgeGraphService
        from tools.extract_knowledge_graph import run_kg_extraction

        if args.kg_command == "extract":
            res = run_kg_extraction(
                Path(args.db_path),
                apply=bool(args.apply),
                include_excluded=bool(args.include_excluded),
            )
            print(json.dumps(res, indent=2, default=str))
            return 0

        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            svc = KnowledgeGraphService(ctx.database)
            if args.kg_command == "signals":
                rows = svc.query_signals_for_entity(
                    args.entity, include_pending=bool(args.include_pending)
                )
                print(json.dumps(rows, indent=2, default=str))
                return 0
            if args.kg_command == "scenarios":
                rows = svc.query_scenarios_for_entity(
                    args.entity, include_pending=bool(args.include_pending)
                )
                print(json.dumps(rows, indent=2, default=str))
                return 0
            if args.kg_command == "co-mentions":
                rows = svc.query_co_mentioned_entities(
                    min_independent_sources=int(args.min_sources),
                    include_pending=bool(args.include_pending),
                )
                print(json.dumps(rows, indent=2, default=str))
                return 0
            if args.kg_command == "pending":
                rows = svc.repository.list_mentions(resolution_status="pending_review")
                print(json.dumps(rows, indent=2, default=str))
                return 0
            if args.kg_command == "provenance":
                rows = svc.get_scenario_provenance(args.scenario)
                print(json.dumps(rows, indent=2, default=str))
                return 0
        finally:
            ctx.close()

    if args.command == "backtest":
        import shutil
        from datetime import datetime, timezone

        from analysis.backtesting import run_backtest
        from database.repositories.backtest_repository import BacktestRepository

        if args.backtest_command == "run" and args.apply and args.db_path:
            db_file = Path(args.db_path)
            if db_file.exists():
                ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                shutil.copy2(db_file, db_file.with_name(f"{db_file.name}.bak-{ts}"))

        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            if args.backtest_command == "run":
                res = run_backtest(
                    ctx.database,
                    plan_path=args.plan,
                    snapshot_id=args.snapshot_id,
                    persist=bool(args.apply),
                )
                print(json.dumps(res, indent=2, default=str))
                return 0
            bt_repo = BacktestRepository(ctx.database)
            if args.backtest_command == "list":
                print(json.dumps(bt_repo.list_backtest_runs(), indent=2, default=str))
                return 0
            if args.backtest_command == "show":
                row = bt_repo.get_backtest_run(args.run_id)
                print(json.dumps(row, indent=2, default=str))
                return 0
        finally:
            ctx.close()

    if args.command == "elicit":
        from analysis.elicitation import aggregate_round_question, export_round_results
        from database.repositories.elicitation_repository import ElicitationRepository

        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            repo = ElicitationRepository(ctx.database)
            if args.elicit_command == "create-panel":
                print(
                    json.dumps(
                        repo.create_panel(name=args.name, description=args.description),
                        indent=2,
                        default=str,
                    )
                )
                return 0
            if args.elicit_command == "add-member":
                print(
                    json.dumps(
                        repo.add_member(
                            panel_id=args.panel_id,
                            pseudonymous_id=args.pseudo_id,
                            member_type=args.member_type,
                            model_family=args.model_family,
                            model_digest=args.model_digest,
                        ),
                        indent=2,
                        default=str,
                    )
                )
                return 0
            if args.elicit_command == "start-round":
                print(
                    json.dumps(
                        repo.start_round(
                            panel_id=args.panel_id,
                            round_number=args.round_number,
                            instructions=args.instructions,
                        ),
                        indent=2,
                        default=str,
                    )
                )
                return 0
            if args.elicit_command == "add-question":
                print(
                    json.dumps(
                        repo.add_question(
                            panel_id=args.panel_id,
                            question_text=args.text,
                            claim_id=args.claim_id,
                            archetype_id=args.archetype_id,
                        ),
                        indent=2,
                        default=str,
                    )
                )
                return 0
            if args.elicit_command == "submit":
                print(
                    json.dumps(
                        repo.submit_response(
                            round_id=args.round_id,
                            question_id=args.question_id,
                            member_id=args.member_id,
                            probability=args.probability,
                            range_low=args.range_low,
                            range_high=args.range_high,
                            rationale=args.rationale,
                        ),
                        indent=2,
                        default=str,
                    )
                )
                return 0
            if args.elicit_command == "aggregate":
                print(
                    json.dumps(
                        aggregate_round_question(
                            repo,
                            round_id=args.round_id,
                            question_id=args.question_id,
                            min_respondents=int(args.min_respondents),
                        ),
                        indent=2,
                        default=str,
                    )
                )
                return 0
            if args.elicit_command == "export":
                print(
                    json.dumps(
                        export_round_results(
                            repo,
                            panel_id=args.panel_id,
                            round_id=args.round_id,
                            output_path=args.out,
                            min_respondents=int(args.min_respondents),
                        ),
                        indent=2,
                        default=str,
                    )
                )
                return 0
        finally:
            ctx.close()

    if args.command == "external-forecasts":
        from database.repositories.external_forecast_repository import (
            ExternalForecastRepository,
        )
        from forecasting.external_forecasts import suggest_claim_matches

        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            ef_repo = ExternalForecastRepository(ctx.database)
            if args.ef_command == "ingest":
                row = ef_repo.ingest_external_forecast(
                    source_id=args.source_id,
                    question_text=args.question,
                    probability=args.probability,
                    as_of=args.as_of,
                    url=args.url,
                    licence_note=args.licence_note,
                    archetype=args.archetype,
                    parameter_name=args.parameter_name,
                )
                print(json.dumps(row, indent=2, default=str))
                return 0
            if args.ef_command == "list":
                print(
                    json.dumps(
                        ef_repo.list_external_forecasts(source_id=args.source_id),
                        indent=2,
                        default=str,
                    )
                )
                return 0
            if args.ef_command == "match":
                row = ef_repo.link_to_claim(
                    external_forecast_id=args.forecast_id,
                    claim_id=args.claim_id,
                    match_quality=args.quality,
                    matched_by=args.matched_by,
                    notes=args.notes,
                )
                print(json.dumps(row, indent=2, default=str))
                return 0
            if args.ef_command == "suggest":
                all_ef = ef_repo.list_external_forecasts()
                target = next((e for e in all_ef if e["id"] == args.forecast_id), None)
                if target is None:
                    print(
                        json.dumps(
                            {"error": f"Unknown forecast_id {args.forecast_id!r}"}
                        )
                    )
                    return 1
                claims = ctx.claims.list_claims(status="all")
                print(
                    json.dumps(
                        suggest_claim_matches(target, claims), indent=2, default=str
                    )
                )
                return 0
        finally:
            ctx.close()

    if args.command == "simulate":
        import shutil
        from datetime import datetime, timezone

        from database.repositories.indicator_repository import IndicatorRepository
        from database.repositories.simulation_repository import SimulationRepository
        from simulation import (
            audit_hypothesis_links,
            audit_parameter_provenance,
            compare_trajectory_to_indicators,
            compute_config_hash,
            extract_default_params,
            load_simulation_config,
            map_scenario_params_to_model_inputs,
            morris_sensitivity,
            one_at_a_time_sensitivity,
            run_agent_race,
            run_system_dynamics,
        )

        if args.simulate_command == "sensitivity":
            cfg = load_simulation_config(args.config)
            m_cfg = cfg[args.model]
            specs = m_cfg["parameters"]
            base_p = extract_default_params(specs)
            fn = (
                run_system_dynamics
                if args.model == "system_dynamics"
                else run_agent_race
            )
            oat = one_at_a_time_sensitivity(fn, base_p, specs, seed=int(args.seed))
            morris = morris_sensitivity(
                fn,
                base_p,
                specs,
                n_trajectories=int(args.trajectories),
                seed=int(args.seed),
            )
            print(
                json.dumps(
                    {
                        "model": args.model,
                        "model_version": m_cfg["model_version"],
                        "config_hash": compute_config_hash(cfg),
                        "missing_source_notes": audit_parameter_provenance(specs),
                        "one_at_a_time": oat,
                        "morris": morris,
                    },
                    indent=2,
                    default=str,
                )
            )
            return 0

        if args.simulate_command == "run" and args.apply and args.db_path:
            db_file = Path(args.db_path)
            if db_file.exists():
                ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                shutil.copy2(db_file, db_file.with_name(f"{db_file.name}.bak-{ts}"))

        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            sim_repo = SimulationRepository(ctx.database)
            if args.simulate_command == "list":
                print(
                    json.dumps(
                        sim_repo.list_simulation_runs(scenario_id=args.scenario_id),
                        indent=2,
                        default=str,
                    )
                )
                return 0
            if args.simulate_command == "run":
                cfg = load_simulation_config(args.config)
                cfg_hash = compute_config_hash(cfg)
                m_cfg = cfg[args.model]
                specs = m_cfg["parameters"]
                params = extract_default_params(specs)
                if args.scenario_id:
                    scen = ctx.scenarios.get_by_id(args.scenario_id)
                    if scen and scen.get("parameter_set_id"):
                        pset = ctx.parameters.get_by_id(str(scen["parameter_set_id"]))
                        if pset:
                            sp_dict = pset.get("parameters") or json.loads(
                                pset.get("parameters_json") or "{}"
                            )
                            params = map_scenario_params_to_model_inputs(
                                sp_dict, params, model_name=args.model
                            )

                fn = (
                    run_system_dynamics
                    if args.model == "system_dynamics"
                    else run_agent_race
                )
                traj = fn(
                    params,
                    seed=int(args.seed),
                    model_version=str(m_cfg["model_version"]),
                )
                missing_notes = audit_parameter_provenance(specs)
                links = sim_repo.get_simulation_parameter_links()
                _, unlinked = audit_hypothesis_links(specs, links)
                ind_comp = compare_trajectory_to_indicators(
                    traj,
                    IndicatorRepository(ctx.database),
                    calibrated=bool(args.calibrated),
                )
                if args.apply:
                    saved = sim_repo.save_simulation_run(
                        scenario_id=args.scenario_id,
                        model_name=args.model,
                        model_version=str(m_cfg["model_version"]),
                        config_hash=cfg_hash,
                        random_seed=int(args.seed),
                        parameters=params,
                        trajectory=traj,
                        calibrated=bool(args.calibrated),
                        indicator_comparison=ind_comp,
                        unlinked_parameters=unlinked,
                        missing_source_notes=missing_notes,
                    )
                    print(json.dumps(saved, indent=2, default=str))
                else:
                    print(
                        json.dumps(
                            {
                                "dry_run": True,
                                "model_name": args.model,
                                "model_version": m_cfg["model_version"],
                                "config_hash": cfg_hash,
                                "calibration_label": (
                                    "calibrated" if args.calibrated else "uncalibrated"
                                ),
                                "missing_source_notes": missing_notes,
                                "unlinked_parameters": unlinked,
                                "indicator_comparison": ind_comp,
                                "trajectory": traj,
                            },
                            indent=2,
                            default=str,
                        )
                    )
                return 0
        finally:
            ctx.close()

    if args.command == "api":
        from api.app import serve_api

        if args.api_command == "serve":
            serve_api(db_path=args.db_path, host=args.host, port=int(args.port))
            return 0

    if args.command == "export":
        from analysis.provenance_export import (
            export_release_bundle,
            verify_bundle,
        )

        if args.action == "verify":
            if not args.bundle:
                print(json.dumps({"valid": False, "errors": ["Bundle path required."]}))
                return 1
            res = verify_bundle(args.bundle)
            print(json.dumps(res, indent=2, default=str))
            return 0 if res.get("valid") else 1

        if not args.release:
            print(json.dumps({"error": "--release ID is required for export."}))
            return 1
        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            res = export_release_bundle(
                ctx.database,
                release_id=args.release,
                fmt=args.export_format,
                output_dir=args.out,
            )
            print(json.dumps(res, indent=2, default=str))
            return 0
        finally:
            ctx.close()

    if args.command == "compose":
        from composition.composer import plan_composition_dry_run

        dbp = args.db_path or "data/oasios.db"
        if getattr(args, "apply", False):
            print(
                json.dumps(
                    {
                        "status": "blocked",
                        "reason": "compose --apply requires human-approved config/composition.yaml and explicit experiment execution.",
                    },
                    indent=2,
                )
            )
            return 1
        res = plan_composition_dry_run(
            dbp,
            model_digest=args.model_digest,
            config_path=args.config_path,
            exclusions_path=args.exclusions_path,
            arity=args.arity,
            limit=args.limit,
            seed=args.seed,
        )
        print(json.dumps(res, indent=2, default=str))
        return 0

    if args.command == "run":
        if getattr(args, "dry_run", False) and getattr(args, "multi_asi", False):
            from parameter_engine.multi_asi import plan_multi_asi_run

            plan = plan_multi_asi_run(
                count=int(args.count),
                seed=int(args.seed),
                strata_path=args.strata,
            )
            print(json.dumps(plan, indent=2, default=str))
            return 0
        ctx = open_services(
            db_path=args.db_path, with_ollama=True, snapshot_id=args.snapshot_id
        )
        try:
            if args.cold and ctx.ollama_client is not None:
                ctx.ollama_client.keep_alive = 0
            exp_name = args.name or f"cli-{args.method}-seed{args.seed}"
            active_snap_id = args.snapshot_id or (
                str(ctx.active_snapshot["id"])
                if getattr(ctx, "active_snapshot", None)
                else None
            )
            exp = ctx.experiment_manager.create_experiment(
                name=exp_name,
                generation_method=args.method,
                random_seed=args.seed,
                parameters_count=args.count,
                snapshot_id=active_snap_id,
            )
            exec_mgr = ExecutionManager(
                experiment_manager=ctx.experiment_manager,
                database=ctx.database,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
            )
            result = exec_mgr.run_experiment(
                str(exp["id"]),
                scenario_count=args.count,
                require_ollama=True,
                classification=args.classification,
                min_relevance=args.min_relevance,
                max_signals=args.max_signals,
                population_size=args.population_size,
                generations=args.generations,
                consistency_matrix=args.consistency_matrix,
                multi_asi=bool(getattr(args, "multi_asi", False)),
                strata_path=getattr(args, "strata", None),
            )
            print(
                json.dumps(
                    {
                        "experiment_id": str(exp["id"]),
                        "status": result.status,
                        "validated": result.validated,
                        "rejected": result.rejected,
                        "errors": result.errors,
                    },
                    indent=2,
                )
            )
            return 0
        finally:
            ctx.close()

    if args.command == "backup":
        code, payload = _cmd_backup(args.db_path)
        print(json.dumps(payload, indent=2))
        return code

    if args.command == "backups":
        code, payload = _cmd_backups(
            args.db_path,
            prune=bool(getattr(args, "prune", False)),
            keep=getattr(args, "keep", None),
            assume_yes=bool(getattr(args, "yes", False)),
        )
        print(json.dumps(payload, indent=2))
        return code

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
