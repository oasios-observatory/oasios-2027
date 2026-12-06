"""Interactive + subcommand CLI orchestrator for OASIOS workflows."""

from __future__ import annotations

import argparse
import json
import secrets
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from analysis.analysis_manager import AnalysisManager
from analysis.evidence_analysis import (
    analyze_seed200_cold_ablations,
    load_evidence_records,
    summarize_provenance,
)
from core.config_manager import ConfigManager
from core.execution_manager import ExecutionManager
from core.experiment_manager import ExperimentManager
from core.logging_manager import LoggingManager
from core.ollama_client import OllamaClient
from database.database import Database
from database.repositories.evolution_repository import EvolutionRepository
from database.repositories.experiment_repository import ExperimentRepository
from database.repositories.parameter_repository import ParameterRepository
from database.repositories.scenario_repository import ScenarioRepository
from database.repositories.signal_repository import SignalRepository
from parameter_engine.evidence_generator import EvidenceParameterGenerator
from parameter_engine.genetic_generator import GeneticParameterGenerator
from parameter_engine.speculative_generator import SpeculativeParameterGenerator
from signal_intelligence.connectors.github import GitHubConnector
from signal_intelligence.scraper import SignalScraper
from signal_intelligence.signal_manager import SignalIntelligenceManager


def _default_real_db_path() -> Path:
    cfg = ConfigManager()
    configured = cfg.get("database.path", "data/oasios.db")
    path = Path(configured)
    return path if path.is_absolute() else (ROOT_DIR / path)


def _resolve_db_path(db_path: str | None, use_temp: bool) -> tuple[Path, bool]:
    if db_path:
        p = Path(db_path)
        return (p if p.is_absolute() else (ROOT_DIR / p)), False
    if use_temp:
        tmp = tempfile.NamedTemporaryFile(
            prefix="oasios_orch_", suffix=".db", delete=False
        )
        tmp.close()
        return Path(tmp.name), True
    return _default_real_db_path(), False


def _open_stack(path: Path) -> tuple[Database, dict[str, Any]]:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = Database(str(path))
    db.initialize()
    repos = {
        "experiments": ExperimentRepository(db),
        "parameters": ParameterRepository(db),
        "scenarios": ScenarioRepository(db),
        "signals": SignalRepository(db),
        "evolution": EvolutionRepository(db),
    }
    return db, repos


def _close_db(db: Database) -> None:
    if hasattr(db, "close"):
        db.close()


def _build_analysis_manager(repos: dict[str, Any]) -> AnalysisManager:
    return AnalysisManager(
        experiment_repo=repos["experiments"],
        parameter_repo=repos["parameters"],
        signal_repo=repos["signals"],
        scenario_repo=repos["scenarios"],
        evolution_repo=repos["evolution"],
    )


def _parse_bool_flag(value: str | None) -> bool | None:
    if value is None:
        return None
    low = value.strip().lower()
    if low in {"1", "true", "yes", "y"}:
        return True
    if low in {"0", "false", "no", "n"}:
        return False
    raise argparse.ArgumentTypeError(f"Invalid boolean value: {value}")


def _draw_explicit_seed() -> int:
    """Draw a concrete positive integer seed so every run remains reproducible."""
    return secrets.randbelow(899_999) + 100_000


def _parse_seeds_spec(spec: str | None, default_seed: int = 200) -> list[int]:
    if spec is None or not spec.strip():
        return [default_seed]
    cleaned = spec.strip().lower()
    if cleaned in {"random", "rand", "r"}:
        drawn = _draw_explicit_seed()
        print(f"[SEED] Drawn explicit random seed: {drawn}")
        return [drawn]
    seeds: list[int] = []
    for token in cleaned.split(","):
        part = token.strip()
        if not part:
            continue
        if part in {"random", "rand", "r"}:
            drawn = _draw_explicit_seed()
            print(f"[SEED] Drawn explicit random seed: {drawn}")
            seeds.append(drawn)
        else:
            seeds.append(int(part))
    return seeds or [default_seed]


def _resolve_single_seed_spec(spec: str | int | None, default_seed: int = 200) -> int:
    if isinstance(spec, int):
        return spec
    return _parse_seeds_spec(spec, default_seed=default_seed)[0]


def _fmt_num(val: Any, decimals: int = 3) -> str:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return "n/a"
    if isinstance(val, int):
        return str(val)
    return f"{val:.{decimals}f}"


def _print_signal_digest(
    *,
    total_signals: int,
    evidence_count: int,
    provenance: dict[str, Any],
    ablations: dict[str, Any] | None,
) -> None:
    print("\n--- Signal & Provenance Digest ---")
    print(
        f"Signals in DB: {total_signals} | Evidence parameter records: {evidence_count}"
    )
    classifications = provenance.get("classifications") or {}
    if classifications:
        cls_str = ", ".join(f"{k}={v}" for k, v in sorted(classifications.items()))
        print(f"Classifications: {cls_str}")
    rel = provenance.get("relevance") or {}
    if rel.get("count"):
        print(
            f"Relevance (n={rel.get('count')}): mean={_fmt_num(rel.get('mean'))}, "
            f"min={_fmt_num(rel.get('min'))}, max={_fmt_num(rel.get('max'))}"
        )
    weights = provenance.get("influence_weight") or {}
    w_count = weights.get("count") or 0
    if w_count > 0:
        print(
            f"Influence weight (n={w_count}): mean={_fmt_num(weights.get('mean'))}, "
            f"sum={_fmt_num(weights.get('sum'))}, range=[{_fmt_num(weights.get('min'))}, {_fmt_num(weights.get('max'))}]"
        )
    else:
        print(
            "Influence weight: 0 linked signals (run evidence_based on populated signals to link weights)"
        )
    if ablations is not None:
        runs = ablations.get("runs") or []
        print(f"Seed ablation runs matched: {len(runs)}")


def _print_scenario_digest(report: dict[str, Any]) -> None:
    print("\n--- Scenario & Regime Analysis Digest ---")
    filters = report.get("filters") or {}
    print(
        f"Scope: seeds={filters.get('seeds')}, cold_only={filters.get('cold_only')}, "
        f"baseline={filters.get('baseline_method')}"
    )

    regimes = report.get("regimes") or {}
    methods_map = regimes.get("methods") or {}
    if not methods_map:
        print("No parameter regimes found matching current filters.")
        return

    for method_name, m_data in methods_map.items():
        if not isinstance(m_data, dict):
            continue
        count = (
            m_data.get("count")
            or m_data.get("sample_count")
            or m_data.get("total_count")
            or "?"
        )
        print(f"Method [{method_name}]: records={count}")

        num_stats = m_data.get("numeric_summary") or m_data.get("parameters") or {}
        if isinstance(num_stats, dict):
            highlights: list[str] = []
            for key in (
                "horizon_years",
                "productivity_multiplier",
                "alignment_maturity",
                "deception_risk",
                "agentic_autonomy",
            ):
                stats = num_stats.get(key)
                if isinstance(stats, dict) and any(
                    k in stats for k in ("mean", "min", "max")
                ):
                    highlights.append(
                        f"{key}(min={_fmt_num(stats.get('min'), 2)}, "
                        f"mean={_fmt_num(stats.get('mean'), 2)}, "
                        f"max={_fmt_num(stats.get('max'), 2)})"
                    )
            if highlights:
                print("  Numeric params: " + " | ".join(highlights))

        top_tags = m_data.get("top_regime_tags") or m_data.get("regime_tags")
        if isinstance(top_tags, dict) and top_tags:
            tag_str = ", ".join(f"{k}({v})" for k, v in list(top_tags.items())[:5])
            print(f"  Regime tags: {tag_str}")
        elif isinstance(top_tags, list) and top_tags:
            print("  Regime tags: " + ", ".join(str(t) for t in top_tags[:5]))

    diversity = report.get("diversity") or {}
    print(
        f"Diversity: records={diversity.get('total_record_count', 0)}, "
        f"metrics={ {k: _fmt_num(v) for k, v in (diversity.get('summary') or {}).items() if isinstance(v, (int, float))} }"
    )

    novelty = report.get("novelty") or {}
    scored_count = novelty.get("total_scored_records", 0)
    print(f"Novelty: scored_records={scored_count}")
    entries = (
        novelty.get("scores") or novelty.get("records") or novelty.get("ranked") or []
    )
    if isinstance(entries, list) and entries:
        top_entries = sorted(
            [e for e in entries if isinstance(e, dict)],
            key=lambda item: float(
                item.get("novelty_score") or item.get("score") or 0.0
            ),
            reverse=True,
        )[:3]
        for item in top_entries:
            title = (
                item.get("title")
                or item.get("scenario_title")
                or item.get("parameter_set_id")
                or "record"
            )
            method = item.get("generation_method") or item.get("method") or "?"
            seed = (
                item.get("random_seed")
                if item.get("random_seed") is not None
                else item.get("seed", "?")
            )
            score = _fmt_num(
                item.get("novelty_score")
                if item.get("novelty_score") is not None
                else item.get("score")
            )
            print(f"  Top novelty: {title} [{method}, seed={seed}] -> score={score}")

    evolution = report.get("evolution") or {}
    evo_agg = evolution.get("aggregate") or {}
    if evo_agg:
        print(
            f"Evolution: runs={evo_agg.get('run_count', 0)}, candidates={evo_agg.get('candidate_count', 0)}, "
            f"fitness_mean={_fmt_num(evo_agg.get('candidate_fitness_mean'))}, "
            f"fitness_max={_fmt_num(evo_agg.get('candidate_fitness_max'))}"
        )

    cohorts = report.get("cohorts") or {}
    if cohorts:
        _print_cohort_digest(cohorts)


def _print_cohort_digest(result: dict[str, Any]) -> None:
    print("\n--- Cohort Comparison Digest ---")
    baseline = result.get("baseline_cohort") or result.get("baseline") or "n/a"
    cohorts = result.get("cohorts") or result.get("groups") or {}
    print(
        f"Baseline cohort: {baseline} | Compared cohorts: {len(cohorts) if isinstance(cohorts, dict) else 0}"
    )
    if isinstance(cohorts, dict):
        for name, c_data in cohorts.items():
            if not isinstance(c_data, dict):
                continue
            n_items = (
                c_data.get("count")
                or c_data.get("record_count")
                or c_data.get("size")
                or "?"
            )
            delta = c_data.get("mean_delta_from_baseline") or c_data.get("delta")
            delta_str = (
                f" | delta={_fmt_num(delta)}" if isinstance(delta, (int, float)) else ""
            )
            print(f"  Cohort [{name}]: n={n_items}{delta_str}")


def _print_evolution_digest(result: dict[str, Any]) -> None:
    print("\n--- Evolution Trajectory Digest ---")
    agg = result.get("aggregate") or {}
    if agg:
        print(
            f"Runs={agg.get('run_count', 0)} | Candidates={agg.get('candidate_count', 0)} | "
            f"Mean fitness={_fmt_num(agg.get('candidate_fitness_mean'))} | "
            f"Best fitness={_fmt_num(agg.get('best_fitness_max'))}"
        )
    runs = result.get("runs") or []
    for r in runs[:5]:
        if isinstance(r, dict):
            print(
                f"  Run {r.get('experiment_id', '?')}: seed={r.get('random_seed', r.get('seed', '?'))}, "
                f"gens={r.get('generation_count', '?')}, best={_fmt_num(r.get('best_fitness'))}"
            )


class _PersistingParameterGenerator:
    """Ensures generate_parameters returns a persisted parameter set record with 'id'."""

    def __init__(
        self,
        delegate: Any,
        parameter_repository: ParameterRepository,
        generation_method: str,
    ) -> None:
        self.delegate = delegate
        self.parameter_repository = parameter_repository
        self.generation_method = generation_method

    def generate_parameters(
        self,
        random_seed: int | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        experiment_id = kwargs.get("experiment_id")
        scenario_index = kwargs.get("scenario_index")
        meta = (
            {"scenario_index": scenario_index} if scenario_index is not None else None
        )

        if hasattr(self.delegate, "generate_and_persist") and experiment_id:
            forward_kwargs = {
                k: v
                for k, v in kwargs.items()
                if k not in {"experiment_id", "scenario_index"}
            }
            record = self.delegate.generate_and_persist(
                experiment_id=experiment_id,
                random_seed=random_seed,
                metadata=meta,
                **forward_kwargs,
            )
            if isinstance(record, dict) and "id" in record:
                return record

        raw = self.delegate.generate_parameters(random_seed=random_seed, **kwargs)
        if isinstance(raw, dict) and "id" in raw and "parameters" in raw:
            return raw

        if experiment_id:
            return self.parameter_repository.create(
                experiment_id=experiment_id,
                generation_method=self.generation_method,
                parameters=raw,
                generation_metadata=meta or {},
                random_seed=random_seed,
            )
        return {"parameters": raw}


def _build_param_generator(
    method: str,
    config: ConfigManager,
    logger_mgr: LoggingManager,
    repos: dict[str, Any],
) -> _PersistingParameterGenerator:
    if method == "evidence_based":
        gen: Any = EvidenceParameterGenerator(
            signal_repository=repos["signals"],
            parameter_repository=repos["parameters"],
            config=config,
            logger_manager=logger_mgr,
        )
    elif method == "genetic":
        gen = GeneticParameterGenerator(
            config=config,
            logger_manager=logger_mgr,
            parameter_repository=repos["parameters"],
        )
    else:
        gen = SpeculativeParameterGenerator(
            config=config,
            logger_manager=logger_mgr,
            parameter_repository=repos["parameters"],
        )
    return _PersistingParameterGenerator(
        delegate=gen,
        parameter_repository=repos["parameters"],
        generation_method=method,
    )


def cmd_generate(args: argparse.Namespace) -> None:
    """Generate scenarios across methods and seeds via ExecutionManager."""
    target, is_temp = _resolve_db_path(args.db_path, args.use_temp)
    db, repos = _open_stack(target)
    config = ConfigManager()
    logger_mgr = LoggingManager(config_manager=config)
    ollama = OllamaClient(config=config, logger_manager=logger_mgr)

    try:
        exp_mgr = ExperimentManager(
            database=db,
            config=config,
            logger_manager=logger_mgr,
            ollama_client=ollama,
            experiment_repository=repos["experiments"],
            parameter_repository=repos["parameters"],
            scenario_repository=repos["scenarios"],
            signal_repository=repos["signals"],
            evolution_repository=repos["evolution"],
        )

        seeds = _parse_seeds_spec(args.seeds, default_seed=200)
        methods = [m.strip() for m in args.methods.split(",") if m.strip()]
        runs: list[dict[str, Any]] = []

        for method in methods:
            param_gen = _build_param_generator(method, config, logger_mgr, repos)
            exec_mgr = ExecutionManager(
                experiment_manager=exp_mgr,
                parameter_generator=param_gen,
                signal_repository=repos["signals"],
            )
            for seed in seeds:
                for idx in range(args.count):
                    run_seed = seed + idx
                    exp = exp_mgr.create_experiment(
                        name=f"orch-{method}-seed{run_seed}-{idx}",
                        generation_method=method,
                        random_seed=run_seed,
                        configuration={"cold": args.cold, "orchestrator": True},
                    )
                    exec_res = exec_mgr.run_experiment(
                        exp["id"],
                        args.scenario_count,
                        require_ollama=args.require_ollama,
                    )
                    runs.append(
                        {
                            "experiment_id": exp["id"],
                            "method": method,
                            "seed": run_seed,
                            "validated": exec_res.validated,
                            "rejected": exec_res.rejected,
                            "errors": exec_res.errors,
                            "error_details": [
                                {"index": r.index, "error": r.error}
                                for r in exec_res.results
                                if r.error
                            ],
                        }
                    )

        print(
            json.dumps(
                {
                    "step": "generate",
                    "db": str(target),
                    "temp": is_temp,
                    "runs": runs,
                },
                indent=2,
            )
        )
    finally:
        ollama.close()
        logger_mgr.close()
        _close_db(db)


def cmd_scrape(args: argparse.Namespace) -> None:
    """Collect and process signals into SignalRepository via SignalIntelligenceManager."""
    target, is_temp = _resolve_db_path(args.db_path, args.use_temp)
    db, repos = _open_stack(target)
    config = ConfigManager()
    logger_mgr = LoggingManager(config_manager=config)
    scraper = SignalScraper(config=config, logger_manager=logger_mgr)
    sig_mgr = SignalIntelligenceManager(
        database=db,
        signal_repository=repos["signals"],
        parameter_repository=repos["parameters"],
        scenario_repository=repos["scenarios"],
        config=config,
        logger_manager=logger_mgr,
        scraper=scraper,
    )

    try:
        if args.input_file:
            raw_items = scraper.collect_from_file(
                args.input_file, max_items=args.max_items
            )
            records_to_process = [item.to_dict() for item in raw_items]
            source_mode = f"file:{args.input_file}"
        elif args.github:
            connector = GitHubConnector(
                default_query=args.query,
                config=config,
                logger_manager=logger_mgr,
                max_items=args.max_items,
            )
            raw_items = scraper.collect_from_connectors(
                [connector],
                query=args.query,
                max_items_per_connector=args.max_items,
            )
            records_to_process = [item.to_dict() for item in raw_items]
            source_mode = f"github:{args.query}"
        else:
            records_to_process = [
                {
                    "title": "Frontier AI Oversight Benchmark",
                    "summary": "Evaluation of alignment, safety evals, and capability scaling regimes.",
                    "source": "arxiv",
                    "signal_type": "research",
                },
                {
                    "title": "Open Weights Compute Governance Update",
                    "summary": "Policy and compute-threshold tracking across frontier training runs.",
                    "source": "policy_feed",
                    "signal_type": "governance",
                },
            ]
            source_mode = "seed_records"

        result = sig_mgr.process_records(records_to_process, persist=True)
        print(
            json.dumps(
                {
                    "step": "scrape",
                    "source_mode": source_mode,
                    "db": str(target),
                    "temp": is_temp,
                    "collected_count": result.get("collected_count"),
                    "unique_count": result.get("unique_count"),
                    "persisted_count": result.get("persisted_count"),
                    "near_duplicate_count": result.get("near_duplicate_count"),
                    "exact_duplicate_skipped": result.get("exact_duplicate_skipped"),
                },
                indent=2,
            )
        )
    finally:
        logger_mgr.close()
        _close_db(db)


def cmd_read_scenarios(args: argparse.Namespace) -> None:
    """Read persisted scenarios and experiments (read-only)."""
    target, _ = _resolve_db_path(args.db_path, args.use_temp)
    db, repos = _open_stack(target)
    try:
        scenarios = repos["scenarios"].get_all()
        experiments = repos["experiments"].get_all()
        preview = [
            {
                "id": s.get("id") if isinstance(s, dict) else getattr(s, "id", None),
                "experiment_id": (
                    s.get("experiment_id")
                    if isinstance(s, dict)
                    else getattr(s, "experiment_id", None)
                ),
                "title": (
                    s.get("title") if isinstance(s, dict) else getattr(s, "title", None)
                ),
                "status": (
                    s.get("status")
                    if isinstance(s, dict)
                    else getattr(s, "status", None)
                ),
            }
            for s in scenarios[: args.limit]
        ]
        print(
            json.dumps(
                {
                    "step": "read-scenarios",
                    "db": str(target),
                    "experiment_count": len(experiments),
                    "scenario_count": len(scenarios),
                    "sample": preview,
                },
                indent=2,
            )
        )
    finally:
        _close_db(db)


def cmd_analyze_signals(args: argparse.Namespace) -> None:
    """Analyze signal provenance and seed ablations (read-only)."""
    target, _ = _resolve_db_path(args.db_path, args.use_temp)
    db, repos = _open_stack(target)
    try:
        seeds = {args.seed} if args.seed is not None else None
        records = load_evidence_records(
            repos["experiments"],
            repos["parameters"],
            repos["signals"],
            seeds=seeds,
            cold_only=args.cold_only,
        )
        all_signals = (
            repos["signals"].get_all() if hasattr(repos["signals"], "get_all") else []
        )
        provenance = summarize_provenance(all_signals, {}, {})
        ablations = (
            analyze_seed200_cold_ablations(
                repos["experiments"],
                repos["parameters"],
                repos["signals"],
                seed=args.seed,
                cold_only=bool(args.cold_only) if args.cold_only is not None else True,
            )
            if args.seed is not None
            else None
        )
        print(
            json.dumps(
                {
                    "step": "analyze-signals",
                    "db": str(target),
                    "total_signals_in_db": len(all_signals),
                    "evidence_record_count": len(records),
                    "provenance": provenance,
                    "ablation_runs": (
                        len(ablations.get("runs", [])) if ablations else None
                    ),
                },
                indent=2,
                default=str,
            )
        )
        _print_signal_digest(
            total_signals=len(all_signals),
            evidence_count=len(records),
            provenance=provenance,
            ablations=ablations,
        )
    finally:
        _close_db(db)


def cmd_analyze_scenarios(args: argparse.Namespace) -> None:
    """Run consolidated read-only regime, cohort, diversity, novelty, and evolution analysis."""
    target, _ = _resolve_db_path(args.db_path, args.use_temp)
    db, repos = _open_stack(target)
    try:
        mgr = _build_analysis_manager(repos)
        seeds = {args.seed} if args.seed is not None else None
        report = mgr.run_full_report(seeds=seeds, cold_only=args.cold_only)
        summary = {
            "step": "analyze-scenarios",
            "db": str(target),
            "filters": report.get("filters"),
            "regime_methods": list(report["regimes"].get("methods", {}).keys()),
            "diversity_records": report["diversity"].get("total_record_count"),
            "novelty_scored": report["novelty"].get("total_scored_records"),
            "evolution_aggregate": report["evolution"].get("aggregate"),
        }
        print(json.dumps(summary, indent=2, default=str))
        _print_scenario_digest(report)
    finally:
        _close_db(db)


def cmd_compare_cohorts(args: argparse.Namespace) -> None:
    """Compare parameter/scenario cohorts (read-only)."""
    target, _ = _resolve_db_path(args.db_path, False)
    db, repos = _open_stack(target)
    try:
        mgr = _build_analysis_manager(repos)
        seeds = {args.seed} if args.seed is not None else None
        result = mgr.compare_cohorts(
            baseline_cohort=args.baseline_cohort,
            seeds=seeds,
            cold_only=args.cold_only,
        )
        print(
            json.dumps(
                {"step": "compare-cohorts", "db": str(target), "result": result},
                indent=2,
                default=str,
            )
        )
        _print_cohort_digest(result)
    finally:
        _close_db(db)


def cmd_analyze_evolution(args: argparse.Namespace) -> None:
    """Inspect evolutionary generation trajectories and fitness metrics (read-only)."""
    target, _ = _resolve_db_path(args.db_path, False)
    db, repos = _open_stack(target)
    try:
        mgr = _build_analysis_manager(repos)
        seeds = {args.seed} if args.seed is not None else None
        exp_ids = {args.experiment_id} if args.experiment_id else None
        result = mgr.analyze_evolution(
            experiment_ids=exp_ids,
            seeds=seeds,
        )
        print(
            json.dumps(
                {"step": "analyze-evolution", "db": str(target), "result": result},
                indent=2,
                default=str,
            )
        )
        _print_evolution_digest(result)
    finally:
        _close_db(db)


def cmd_all(args: argparse.Namespace) -> None:
    """Execute generation, scraping, scenario read, and signal/scenario analysis."""
    target, is_temp = _resolve_db_path(args.db_path, args.use_temp)
    run_seed = _resolve_single_seed_spec(args.seed, default_seed=200)
    analysis_seed = (
        args.analysis_seed if getattr(args, "analysis_seed", None) is not None else None
    )
    analysis_cold_only = (
        args.analysis_cold_only
        if getattr(args, "analysis_cold_only", None) is not None
        else None
    )
    sub_args = argparse.Namespace(
        methods=args.methods,
        seeds=str(run_seed),
        cold=args.cold,
        count=1,
        scenario_count=args.scenario_count,
        require_ollama=args.require_ollama,
        db_path=str(target),
        use_temp=False,
        input_file=args.input_file,
        github=args.github,
        query=args.query,
        max_items=args.max_items,
        limit=5,
        seed=analysis_seed,
        cold_only=analysis_cold_only,
    )
    cmd_generate(sub_args)
    cmd_scrape(sub_args)
    cmd_read_scenarios(sub_args)
    cmd_analyze_signals(sub_args)
    cmd_analyze_scenarios(sub_args)
    if is_temp and target.exists():
        target.unlink()


def _prompt_seed_args(default_seeds: str = "200") -> list[str]:
    """Prompt interactively for a seed, comma-separated seeds, or 'random'."""
    raw = input(
        f"Seed(s) [Enter={default_seeds}, 'random' for explicit random draw, or e.g. 201,202]: "
    ).strip()
    if not raw:
        return ["--seeds", default_seeds]
    low = raw.lower()
    if low in {"random", "rand", "r"}:
        drawn = _draw_explicit_seed()
        print(f"[SEED] Drawn explicit random seed: {drawn}")
        return ["--seeds", str(drawn)]
    return ["--seeds", raw]


def run_interactive_menu(parser: argparse.ArgumentParser) -> None:
    """Interactive numbered menu (1..N) when invoked without CLI subcommands."""
    default_db = str(_default_real_db_path())
    actions: list[tuple[str, str, list[str], bool]] = [
        (
            "Generate scenarios (real DB, require Ollama)",
            "generate",
            ["--db-path", default_db, "--require-ollama"],
            True,
        ),
        (
            "Scrape signals (real DB, seed records)",
            "scrape",
            ["--db-path", default_db],
            False,
        ),
        (
            "Scrape signals from GitHub (real DB)",
            "scrape",
            ["--db-path", default_db, "--github"],
            False,
        ),
        ("Read scenarios from DB", "read-scenarios", ["--db-path", default_db], False),
        (
            "Analyze signals & provenance",
            "analyze-signals",
            ["--db-path", default_db],
            False,
        ),
        (
            "Analyze scenarios, diversity & novelty",
            "analyze-scenarios",
            ["--db-path", default_db],
            False,
        ),
        (
            "Compare cohorts (baseline: speculative)",
            "compare-cohorts",
            ["--db-path", default_db],
            False,
        ),
        (
            "Analyze evolutionary runs",
            "analyze-evolution",
            ["--db-path", default_db],
            False,
        ),
        (
            "Run full pipeline (real DB, require Ollama)",
            "all",
            ["--db-path", default_db, "--require-ollama"],
            True,
        ),
    ]

    while True:
        print("\n=== OASIOS Orchestrator Menu ===")
        for idx, (label, _, _, _) in enumerate(actions, start=1):
            print(f"  {idx}) {label}")
        print("  0) Exit")

        choice = input(f"Select option [1-{len(actions)} / 0]: ").strip().lower()
        if choice in {"0", "q", "quit", "exit"}:
            break
        if not choice.isdigit() or not (1 <= int(choice) <= len(actions)):
            print("Invalid selection. Enter a number from the menu.")
            continue

        _, subcmd, default_args, ask_seed = actions[int(choice) - 1]
        custom_db = input(f"DB path (Enter for {default_db}): ").strip()
        extra_args = list(default_args)

        if custom_db:
            if "--db-path" in extra_args:
                idx_db = extra_args.index("--db-path")
                extra_args[idx_db + 1] = custom_db
            else:
                extra_args.extend(["--db-path", custom_db])

        if ask_seed:
            seed_tokens = _prompt_seed_args("200")
            if subcmd == "all":
                # Convert "--seeds <val>" into "--seed <val>" for `all`
                extra_args.extend(["--seed", seed_tokens[1]])
            else:
                extra_args.extend(seed_tokens)

        try:
            parsed = parser.parse_args([subcmd, *extra_args])
            parsed.func(parsed)
        except Exception as exc:
            print(f"[ERROR] {subcmd} failed: {exc}")


def build_parser() -> argparse.ArgumentParser:
    default_db = str(_default_real_db_path())
    parser = argparse.ArgumentParser(
        description="OASIOS interactive + CLI orchestrator."
    )
    sub = parser.add_subparsers(dest="command", required=False)

    p_gen = sub.add_parser("generate", help="Generate scenarios via ExecutionManager.")
    p_gen.add_argument("--methods", default="speculative")
    p_gen.add_argument(
        "--seeds", default="200", help="Comma-separated integer seeds or 'random'."
    )
    p_gen.add_argument("--count", type=int, default=1)
    p_gen.add_argument("--scenario-count", type=int, default=1)
    p_gen.add_argument("--cold", action="store_true", default=True)
    p_gen.add_argument(
        "--require-ollama", dest="require_ollama", action="store_true", default=True
    )
    p_gen.add_argument("--no-ollama", dest="require_ollama", action="store_false")
    p_gen.add_argument("--db-path", default=default_db)
    p_gen.add_argument("--use-temp", action="store_true", default=False)
    p_gen.set_defaults(func=cmd_generate)

    p_scr = sub.add_parser("scrape", help="Collect and persist signals.")
    p_scr.add_argument("--input-file", default=None)
    p_scr.add_argument("--github", action="store_true", default=False)
    p_scr.add_argument("--query", default="AI alignment safety evaluation")
    p_scr.add_argument("--max-items", type=int, default=20)
    p_scr.add_argument("--db-path", default=default_db)
    p_scr.add_argument("--use-temp", action="store_true", default=False)
    p_scr.set_defaults(func=cmd_scrape)

    p_read = sub.add_parser("read-scenarios", help="Read scenarios and experiments.")
    p_read.add_argument("--db-path", default=default_db)
    p_read.add_argument("--use-temp", action="store_true", default=False)
    p_read.add_argument("--limit", type=int, default=10)
    p_read.set_defaults(func=cmd_read_scenarios)

    p_asig = sub.add_parser(
        "analyze-signals", help="Analyze signal provenance and ablations."
    )
    p_asig.add_argument("--seed", type=int, default=None)
    p_asig.add_argument("--cold-only", type=_parse_bool_flag, default=None)
    p_asig.add_argument("--db-path", default=default_db)
    p_asig.add_argument("--use-temp", action="store_true", default=False)
    p_asig.set_defaults(func=cmd_analyze_signals)

    p_asce = sub.add_parser(
        "analyze-scenarios", help="Run full scenario/parameter analysis report."
    )
    p_asce.add_argument("--seed", type=int, default=None)
    p_asce.add_argument("--cold-only", type=_parse_bool_flag, default=None)
    p_asce.add_argument("--db-path", default=default_db)
    p_asce.add_argument("--use-temp", action="store_true", default=False)
    p_asce.set_defaults(func=cmd_analyze_scenarios)

    p_cmp = sub.add_parser(
        "compare-cohorts", help="Compare parameter/scenario cohorts."
    )
    p_cmp.add_argument("--baseline-cohort", default="speculative")
    p_cmp.add_argument("--seed", type=int, default=None)
    p_cmp.add_argument("--cold-only", type=_parse_bool_flag, default=None)
    p_cmp.add_argument("--db-path", default=default_db)
    p_cmp.set_defaults(func=cmd_compare_cohorts)

    p_evo = sub.add_parser(
        "analyze-evolution", help="Analyze evolutionary generation trajectories."
    )
    p_evo.add_argument("--experiment-id", default=None)
    p_evo.add_argument("--seed", type=int, default=None)
    p_evo.add_argument("--db-path", default=default_db)
    p_evo.set_defaults(func=cmd_analyze_evolution)

    p_all = sub.add_parser(
        "all", help="Run generation, scraping, read, and analysis steps."
    )
    p_all.add_argument("--methods", default="speculative")
    p_all.add_argument("--seed", default="200", help="Integer seed or 'random'.")
    p_all.add_argument("--analysis-seed", type=int, default=None)
    p_all.add_argument("--analysis-cold-only", type=_parse_bool_flag, default=None)
    p_all.add_argument("--scenario-count", type=int, default=1)
    p_all.add_argument("--cold", action="store_true", default=True)
    p_all.add_argument(
        "--require-ollama", dest="require_ollama", action="store_true", default=True
    )
    p_all.add_argument("--no-ollama", dest="require_ollama", action="store_false")
    p_all.add_argument("--input-file", default=None)
    p_all.add_argument("--github", action="store_true", default=False)
    p_all.add_argument("--query", default="AI alignment safety evaluation")
    p_all.add_argument("--max-items", type=int, default=20)
    p_all.add_argument("--db-path", default=default_db)
    p_all.add_argument("--use-temp", action="store_true", default=False)
    p_all.set_defaults(func=cmd_all)

    p_menu = sub.add_parser("menu", help="Launch interactive numbered menu.")
    p_menu.set_defaults(func=lambda _: run_interactive_menu(parser))

    return parser


def main() -> None:
    parser = build_parser()
    if len(sys.argv) == 1:
        run_interactive_menu(parser)
        return
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
