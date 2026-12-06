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

    # stats
    p_stats = sub.add_parser(
        "stats",
        help="Run statistical comparison (CIs, effect sizes, permutation tests).",
    )
    p_stats.add_argument("--db-path", default=None, help="Path to SQLite database.")
    p_stats.add_argument(
        "--baseline", default="speculative", help="Baseline generation method."
    )

    # report
    p_report = sub.add_parser(
        "report", help="Generate a PDF report (single page or full report)."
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

    return parser


def _cmd_health(db_path: Optional[str], check_ollama: bool) -> dict[str, Any]:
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
            "resource_telemetry": {
                "process_rss_mb": snap.process_rss_mb,
                "system_available_mb": snap.system_available_mb,
                "load_avg_1m": snap.load_avg_1m,
            },
            "ollama": ollama_status,
        }
    finally:
        ctx.close()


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
        report = _cmd_health(args.db_path, args.check_ollama)
        print(json.dumps(report, indent=2))
        return 0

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
            report = ctx.analysis_manager.run_full_report()
            try:
                from analysis.diversity import compare_matrix_before_and_after
                from parameter_engine.consistency_matrix import load_consistency_matrix

                matrix = load_consistency_matrix()
                report["matrix_coverage"] = matrix.compute_coverage(
                    existing_scenarios=ctx.scenarios.get_all()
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
            report = run_statistical_comparison(
                ctx.experiments,
                ctx.parameters,
                ctx.signals,
                ctx.scenarios,
                baseline_method=args.baseline,
            )
            print(json.dumps(report, indent=2, default=str))
            return 0
        finally:
            ctx.close()

    if args.command == "report":
        from analysis.pdf_report import (
            REPORT_SECTIONS,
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

        sections = list(REPORT_SECTIONS) if args.section == "full" else [args.section]
        out_path = generate_pdf_report(
            args.output,
            db_path=args.db_path,
            sections=sections,
            reviewed_only=not args.allow_unreviewed,
            allow_dirty=args.allow_dirty,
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

    if args.command == "run":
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

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
