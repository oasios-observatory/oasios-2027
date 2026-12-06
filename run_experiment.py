#!/usr/bin/env python3
"""
OASIOS — Run a Speculative, Evidence-Based, or Genetic Experiment
=======================================================================

Creates an experiment and runs it through the full workflow:
parameter generation -> scenario generation -> validation -> persistence,
with experiment lifecycle managed by ExperimentManager.

Examples
--------
    python run_experiment.py --name "Baseline run" --count 5 --seed 100
    python run_experiment.py --name "Evidence run" --method evidence_based --count 5 --seed 100
    python run_experiment.py --name "Genetic run" --method genetic --count 3 --seed 200 --cold
    python run_experiment.py --name "Overnight" --count 40 --seed 1000

Scenario i uses seed (--seed + i). Each scenario takes about a minute or more
on CPU. Ctrl-C cancels the experiment and keeps the scenarios already stored.
Results go to data/oasios.db unless --db is given.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config_manager import ConfigManager  # noqa: E402
from core.execution_manager import (  # noqa: E402
    ExecutionAbortedError,
    ExecutionManager,
    ScenarioRunResult,
)
from core.experiment_manager import (
    ExperimentManager,
    ExperimentManagerError,
)  # noqa: E402
from core.logging_manager import logging_manager  # noqa: E402
from core.ollama_client import OllamaClient, OllamaClientError  # noqa: E402
from database.database import Database  # noqa: E402


def format_scenario(scenario: dict) -> str:
    """Readable text form of a stored scenario, for --show."""
    if not isinstance(scenario, dict):
        return "(no scenario data)"

    arcs = scenario.get("narrative_arcs") or {}
    implications = scenario.get("implications") or {}

    lines = [
        "",
        "=" * 72,
        str(scenario.get("title")),
        "=" * 72,
        str(scenario.get("executive_summary")),
        "",
    ]
    for key in ("catalyst", "acceleration", "inflection_point", "stabilization"):
        if key in arcs:
            lines.append(f"{key.upper()}: {arcs[key]}")
    lines.append("")
    for key in ("economic", "geopolitical", "societal", "alignment"):
        if key in implications:
            lines.append(f"{key.capitalize()}: {implications[key]}")
    wildcards = scenario.get("wildcards") or []
    if wildcards:
        lines += ["", "Wildcards:"] + [f"  - {w}" for w in wildcards]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("Examples")[0].strip())
    parser.add_argument("--name", required=True, help="experiment name")
    parser.add_argument(
        "--method",
        choices=["speculative", "evidence_based", "genetic"],
        default="speculative",
        help="generation method (default: speculative)",
    )
    parser.add_argument(
        "--count", type=int, default=5, help="number of scenarios (default 5)"
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="base seed (default: configured default seed)",
    )
    parser.add_argument("--description", default=None)
    parser.add_argument("--db", default=str(PROJECT_ROOT / "data" / "oasios.db"))
    parser.add_argument(
        "--model", default=None, help="Ollama model (default: configured model)"
    )
    parser.add_argument(
        "--max-attempts",
        type=int,
        default=None,
        help="override max LLM correction attempts",
    )
    parser.add_argument(
        "--signal-classification",
        default=None,
        help="filter signals by classification for evidence_based runs",
    )
    parser.add_argument(
        "--signal-source",
        default=None,
        help="filter signals by source_name for evidence_based runs",
    )
    parser.add_argument(
        "--min-relevance",
        type=float,
        default=None,
        help="minimum signal relevance score for evidence_based runs",
    )
    parser.add_argument(
        "--max-signals",
        type=int,
        default=None,
        help="maximum signals to apply per parameter set",
    )
    parser.add_argument(
        "--evidence-weight",
        type=float,
        default=None,
        help="evidence weighting factor [0.0..1.0]",
    )
    parser.add_argument(
        "--population-size",
        type=int,
        default=None,
        help="evolutionary population size for genetic runs",
    )
    parser.add_argument(
        "--generations",
        type=int,
        default=None,
        help="number of evolution generations for genetic runs",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="show the model's output as it is generated (raw JSON, piece by piece)",
    )
    parser.add_argument(
        "--show",
        action="store_true",
        help="print each finished scenario in readable form",
    )
    parser.add_argument(
        "--cold",
        action="store_true",
        help="unload the model after every request (keep_alive=0) so seeded runs are reproducible; "
        "adds roughly 9 s per scenario",
    )
    args = parser.parse_args()

    config = ConfigManager()
    db = Database(database_path=args.db)
    db.initialize()

    # --model sets the client's model: this is the model that generates.
    client = OllamaClient(
        config=config, model=args.model, keep_alive=0 if args.cold else None
    )
    experiments = ExperimentManager(
        database=db, config=config, logger_manager=logging_manager, ollama_client=client
    )
    if args.live:
        client.stream_callback = lambda text: print(text, end="", flush=True)

    executor = ExecutionManager(experiments)

    experiment = experiments.create_experiment(
        name=args.name,
        generation_method=args.method,
        description=args.description,
        random_seed=args.seed,
    )
    print(
        f"experiment {experiment['id']}  method={args.method}  "
        f"seed={experiment['random_seed']}  scenarios={args.count}",
        flush=True,
    )

    def starting(index: int, seed) -> None:
        print(f"\n[{index}] seed={seed} generating ...", flush=True)

    def progress(result: ScenarioRunResult) -> None:
        if args.live:
            print(flush=True)  # end the streamed line
        print(
            f"  [{result.index}] seed={result.seed} {result.outcome:<9} "
            f"{result.duration_seconds:>7.1f}s"
            + (f"  {result.error}" if result.error else ""),
            flush=True,
        )
        if args.show and result.scenario_id:
            record = experiments.scenarios.get_by_id(result.scenario_id)
            scenario = ((record or {}).get("assembled_data") or {}).get("scenario")
            print(format_scenario(scenario), flush=True)

    try:
        outcome = executor.run_experiment(
            experiment["id"],
            args.count,
            max_correction_attempts=args.max_attempts,
            classification=args.signal_classification,
            source_name=args.signal_source,
            min_relevance=args.min_relevance,
            max_signals=args.max_signals,
            evidence_weight=args.evidence_weight,
            population_size=args.population_size,
            generations=args.generations,
            on_result=progress,
            on_start=starting,
        )
    except KeyboardInterrupt:
        print(
            "\ninterrupted: experiment cancelled; scenarios already stored were kept."
        )
        return 130
    except ExecutionAbortedError as exc:
        print(
            f"\naborted: {exc}\nexperiment marked failed; {len(exc.results)} scenario(s) were attempted."
        )
        return 1
    except (OllamaClientError, ExperimentManagerError) as exc:
        print(f"\ncould not run: {exc}")
        return 1
    finally:
        pass

    counts = outcome.experiment_summary["counts"]
    print(
        f"\nvalidated {outcome.validated}  rejected {outcome.rejected}  errors {outcome.errors}  "
        f"({outcome.total_duration_seconds:.0f}s total)"
    )
    print(
        f"database counts: parameter_sets={counts['parameter_sets']} scenarios={counts['scenarios_total']} "
        f"validated={counts['scenarios_validated']} rejected={counts['scenarios_rejected']}"
    )
    db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
