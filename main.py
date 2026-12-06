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
    p_run.add_argument("--db-path", default=None, help="Path to SQLite database.")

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
        ctx = open_services(db_path=args.db_path, with_ollama=False)
        try:
            report = ctx.analysis_manager.run_full_report()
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

    if args.command == "run":
        ctx = open_services(db_path=args.db_path, with_ollama=True)
        try:
            if args.cold and ctx.ollama_client is not None:
                ctx.ollama_client.keep_alive = 0
            exp_name = args.name or f"cli-{args.method}-seed{args.seed}"
            exp = ctx.experiment_manager.create_experiment(
                name=exp_name,
                generation_method=args.method,
                random_seed=args.seed,
                parameters_count=args.count,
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
