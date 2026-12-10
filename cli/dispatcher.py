"""CLI command dispatcher for OASIOS."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Optional, Sequence

from analysis.statistical_runner import run_statistical_comparison
from cli.parser import _build_parser
from core.execution_manager import ExecutionManager
from core.health import (
    _cmd_backup,
    _cmd_backups,
    _cmd_health,
    _cmd_mark_abandoned,
)
from interface import open_services
from interface.signal_view import run_signal_scrape


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Initialize and execute the OASIOS application CLI or dashboard."""
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command is None:
        parser.print_help()
        return 0

    if args.command == "dashboard":
        dash_file = (
            Path(__file__).resolve().parent.parent / "interface" / "dashboard.py"
        )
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
