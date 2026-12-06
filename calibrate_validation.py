#!/usr/bin/env python3
"""
OASIOS — Validation Calibration Run
============================================================

Runs reproducible seeds through the speculative generation and validation
pipeline and reports how the Validation System behaves on model output:

    * outcome mix: first-pass valid / repaired in code / LLM-corrected / rejected
    * which validation checks fire on the first pass and at final rejection
    * latency per scenario and number of LLM correction attempts

Use the report to tune ``settings.validation.*`` in ``config/settings.json``.

Examples
--------
    python calibrate_validation.py --count 5            # real Ollama run
    python calibrate_validation.py --mock --count 8     # pipeline smoke test,
                                                        # no Ollama needed

``--mock`` uses synthetic defects and its numbers are NOT calibration data.
A real run on CPU-only hardware can take several minutes per scenario.
"""

from __future__ import annotations

import argparse
import copy
import json
import statistics
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config_manager import ConfigManager  # noqa: E402
from core.logging_manager import logging_manager  # noqa: E402
from database.database import Database  # noqa: E402
from database.repositories.experiment_repository import (
    ExperimentRepository,
)  # noqa: E402
from database.repositories.parameter_repository import ParameterRepository  # noqa: E402
from database.repositories.scenario_repository import ScenarioRepository  # noqa: E402
from parameter_engine.parameter_mapper import ParameterMapper  # noqa: E402
from parameter_engine.speculative_generator import (
    SpeculativeParameterGenerator,
)  # noqa: E402
from scenario_engine.scenario_generator import (  # noqa: E402
    ScenarioGenerationError,
    ScenarioGenerator,
)

# ----------------------------------------------------------------------
# MOCK MODE (synthetic defects, exercises every pipeline path)
# ----------------------------------------------------------------------

MOCK_TEXT = {
    "title": "Mock Scenario",
    "executive_summary": "A synthetic scenario used only to exercise the validation pipeline end to end.",
    "narrative_arcs": {
        "catalyst": "A synthetic catalyst starts the chain of events here.",
        "acceleration": "Synthetic acceleration compounds capability gains across labs.",
        "inflection_point": "A synthetic inflection reshapes institutional decision making.",
        "stabilization": "Synthetic stabilization settles into a durable new equilibrium.",
    },
    "implications": {
        "economic": "Synthetic economic effects reshape labor markets over years.",
        "geopolitical": "Synthetic geopolitical shifts redistribute strategic leverage broadly.",
        "societal": "Synthetic societal adaptation unfolds unevenly across regions.",
        "alignment": "Synthetic alignment outcomes depend on oversight quality.",
    },
    "wildcards": ["Synthetic wildcard one", "Synthetic wildcard two"],
}


def _mock_payload(spec: dict[str, Any], defect: int) -> dict[str, Any]:
    payload = copy.deepcopy(MOCK_TEXT)
    payload["target_horizon_years"] = spec["target_horizon_years"]
    payload["emergence_profile"] = dict(spec["emergence_profile"])
    payload["regime_tags"] = list(spec["regime_tags"])
    if defect == 1:  # repairable in code
        payload["target_horizon_years"] = 1 if spec["target_horizon_years"] != 1 else 2
        payload["regime_tags"] = ["custom_tag"]
    elif defect in (2, 3):  # needs the LLM corrector
        payload["narrative_arcs"]["catalyst"] = "Lorem ipsum dolor sit amet here."
    return payload


class _MockNarrative:
    def __init__(self) -> None:
        self.next_payload: dict[str, Any] = {}

    def generate_narrative(
        self, prompt_context, schema=None, experiment_id=None, seed=None
    ):
        return copy.deepcopy(self.next_payload)


class _MockOllama:
    """Corrector backend: fixes defect 2, never fixes defect 3."""

    model = "mock-model"

    def __init__(self) -> None:
        self.fixed: dict[str, Any] = {}
        self.unfixed: dict[str, Any] = {}
        self.fixable = True

    def generate_json(self, prompt, **kwargs):
        return copy.deepcopy(self.fixed if self.fixable else self.unfixed)


# ----------------------------------------------------------------------
# RUN
# ----------------------------------------------------------------------


def _codes(results: list[dict[str, Any]], key: str) -> list[str]:
    return [issue["code"] for r in results for issue in r[key]]


def run_one(
    generator: ScenarioGenerator,
    repository: ScenarioRepository,
    params: dict[str, Any],
    experiment_id: str,
    parameter_set_id: str,
    seed: int,
    max_attempts: Optional[int],
) -> dict[str, Any]:
    started = time.perf_counter()
    scenario_id: Optional[str] = None
    outcome = "validated"
    error: Optional[str] = None

    try:
        record = generator.generate_scenario_from_parameters(
            parameters=params,
            experiment_id=experiment_id,
            parameter_set_id=parameter_set_id,
            random_seed=seed,
            max_correction_attempts=max_attempts,
        )
        scenario_id = record["id"]
    except ScenarioGenerationError as exc:
        outcome = "rejected"
        scenario_id = exc.scenario_id
    except Exception as exc:  # generation itself failed (e.g. Ollama error)
        outcome = "error"
        error = f"{type(exc).__name__}: {exc}"

    row: dict[str, Any] = {
        "seed": seed,
        "prompt_version": None,
        "scenario_id": scenario_id,
        "outcome": outcome,
        "duration_seconds": round(time.perf_counter() - started, 3),
        "error": error,
        "llm_attempts": 0,
        "repairs_applied": 0,
        "termination_reason": None,
        "first_pass_error_codes": [],
        "final_error_codes": [],
        "warning_codes": [],
    }

    if scenario_id is not None:
        stored = repository.get_by_id(scenario_id)
        row["prompt_version"] = stored["prompt_version"] if stored else None
        results = repository.get_validation_results(scenario_id)
        finals = [r for r in results if r["validation_stage"] == "final"]
        first_pass = [
            r
            for r in results
            if r["validation_stage"] != "final" and r["correction_iteration"] == 0
        ]
        if finals:
            meta = finals[0]["execution_metadata"]
            row["llm_attempts"] = meta.get("llm_attempts", 0)
            row["repairs_applied"] = meta.get("repairs_applied", 0)
            row["termination_reason"] = meta.get("termination_reason")
            row["final_error_codes"] = _codes([finals[0]], "errors")
            row["warning_codes"] = _codes([finals[0]], "warnings")
        row["first_pass_error_codes"] = _codes(first_pass, "errors")

    if outcome == "validated":
        if row["llm_attempts"] > 0:
            row["category"] = "llm_corrected"
        elif row["repairs_applied"] > 0:
            row["category"] = "repaired_in_code"
        else:
            row["category"] = "first_pass_valid"
    else:
        row["category"] = outcome

    return row


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(rows)
    categories = Counter(r["category"] for r in rows)

    def latency(subset: list[dict[str, Any]]) -> Optional[dict[str, float]]:
        values = [r["duration_seconds"] for r in subset]
        if not values:
            return None
        return {
            "mean": round(statistics.mean(values), 2),
            "median": round(statistics.median(values), 2),
            "max": round(max(values), 2),
        }

    return {
        "total": total,
        "categories": dict(categories),
        "rates": (
            {k: round(v / total, 3) for k, v in categories.items()} if total else {}
        ),
        "llm_attempts_total": sum(r["llm_attempts"] for r in rows),
        "prompt_versions": dict(Counter(r["prompt_version"] for r in rows)),
        "latency_seconds": {
            "all": latency(rows),
            **{c: latency([r for r in rows if r["category"] == c]) for c in categories},
        },
        # Each count is the number of scenarios affected, not of issues.
        "first_pass_error_codes": dict(
            Counter(c for r in rows for c in set(r["first_pass_error_codes"]))
        ),
        "final_error_codes_of_rejected": dict(
            Counter(c for r in rows for c in set(r["final_error_codes"]))
        ),
        "warning_codes_at_final": dict(
            Counter(c for r in rows for c in set(r["warning_codes"]))
        ),
        "termination_reasons": dict(
            Counter(r["termination_reason"] for r in rows if r["termination_reason"])
        ),
    }


def print_summary(summary: dict[str, Any], mock: bool) -> None:
    bar = "=" * 64
    print(
        f"\n{bar}\nVALIDATION CALIBRATION SUMMARY"
        + ("  (MOCK - not calibration data)" if mock else "")
    )
    print(bar)
    print(f"scenarios run: {summary['total']}")
    for name, count in sorted(summary["categories"].items()):
        rate = summary["rates"].get(name, 0)
        print(f"  {name:<18} {count:>3}  ({rate:.0%})")
    print(f"LLM correction calls: {summary['llm_attempts_total']}")
    print(f"prompt versions: {summary['prompt_versions']}")
    lat = summary["latency_seconds"]["all"]
    if lat:
        print(
            f"latency (s): mean {lat['mean']}  median {lat['median']}  max {lat['max']}"
        )
    for title, key in (
        ("first-pass error codes (scenarios affected)", "first_pass_error_codes"),
        (
            "final error codes of rejected (scenarios affected)",
            "final_error_codes_of_rejected",
        ),
        ("warnings at final (scenarios affected)", "warning_codes_at_final"),
        ("termination reasons", "termination_reasons"),
    ):
        print(f"\n{title}:")
        data = summary[key]
        if not data:
            print("  (none)")
        for code, n in sorted(data.items(), key=lambda kv: -kv[1]):
            print(f"  {code:<26} {n}")
    print()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("Examples")[0].strip())
    parser.add_argument(
        "--count", type=int, default=5, help="number of scenarios (default 5)"
    )
    parser.add_argument(
        "--seed-start", type=int, default=1, help="first random seed (default 1)"
    )
    parser.add_argument(
        "--max-attempts",
        type=int,
        default=None,
        help="override max LLM correction attempts",
    )
    parser.add_argument(
        "--db",
        default=str(PROJECT_ROOT / "data" / "calibration.db"),
        help="SQLite file (kept separate from oasios.db)",
    )
    parser.add_argument(
        "--out",
        default=None,
        help="report path (default reports/validation_calibration_<time>.json)",
    )
    parser.add_argument(
        "--mock", action="store_true", help="use a synthetic model; no Ollama required"
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Ollama model to use (default: configured model); "
        "use a separate --db per model so results stay comparable",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="show the model's output as it is generated (raw JSON, piece by piece); not with --mock",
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
    return parser.parse_args()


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
    args = parse_args()
    if args.count <= 0:
        print("--count must be positive")
        return 2

    if args.mock and args.db == str(PROJECT_ROOT / "data" / "calibration.db"):
        # Keep synthetic scenarios out of the real calibration database.
        args.db = str(PROJECT_ROOT / "data" / "calibration_mock.db")

    config = ConfigManager()
    db = Database(database_path=args.db)
    db.initialize()

    scenario_repository = ScenarioRepository(db)
    experiment = ExperimentRepository(db).create(
        name=f"Validation calibration {datetime.now(timezone.utc):%Y-%m-%d %H:%M}",
        generation_method="speculative",
    )
    parameter_repository = ParameterRepository(db)
    parameter_generator = SpeculativeParameterGenerator(
        config=config, logger_manager=logging_manager
    )
    mapper = ParameterMapper()

    mock_narrative: Optional[_MockNarrative] = None
    mock_ollama: Optional[_MockOllama] = None

    if args.mock:
        mock_ollama = _MockOllama()
        client: Any = mock_ollama
    else:
        from core.ollama_client import OllamaClient

        client = OllamaClient(
            config=config, model=args.model, keep_alive=0 if args.cold else None
        )
        if not client.check_connection():
            print("Ollama is not reachable. Start it (ollama serve) or use --mock.")
            return 1
        if client.model not in client.get_model_names():
            print(
                f"Model {client.model!r} is not installed. Run: ollama pull {client.model}"
            )
            return 1

    if args.cold and not args.mock:
        client.ensure_cold_start()

    if args.live and not args.mock:
        client.stream_callback = lambda text: print(text, end="", flush=True)

    generator = ScenarioGenerator(
        database=db, config=config, logger_manager=logging_manager, ollama_client=client
    )
    if args.mock:
        mock_narrative = _MockNarrative()
        generator.narrative_generator = mock_narrative

    rows: list[dict[str, Any]] = []
    for index in range(args.count):
        seed = args.seed_start + index
        params = parameter_generator.generate_parameters(random_seed=seed)
        pset = parameter_repository.create(
            experiment_id=experiment["id"],
            generation_method="speculative",
            parameters=params,
            random_seed=seed,
        )

        if args.mock:
            spec = mapper.map_to_scenario_specification(params)
            defect = index % 4
            mock_narrative.next_payload = _mock_payload(spec, defect)
            mock_ollama.fixed = _mock_payload(spec, 0)
            mock_ollama.unfixed = _mock_payload(spec, 3)
            mock_ollama.fixable = defect != 3

        print(f"[{index + 1}/{args.count}] seed={seed} ...", flush=True)
        row = run_one(
            generator,
            scenario_repository,
            params,
            experiment["id"],
            pset["id"],
            seed,
            args.max_attempts,
        )
        if args.live and not args.mock:
            print(flush=True)  # end the streamed line
        print(
            f"    -> {row['category']} in {row['duration_seconds']}s "
            f"(llm_attempts={row['llm_attempts']}, repairs={row['repairs_applied']})",
            flush=True,
        )
        if args.show and row["scenario_id"]:
            stored = scenario_repository.get_by_id(row["scenario_id"])
            print(
                format_scenario(
                    ((stored or {}).get("assembled_data") or {}).get("scenario")
                ),
                flush=True,
            )
        rows.append(row)

    summary = summarize(rows)
    print_summary(summary, args.mock)

    out = (
        Path(args.out)
        if args.out
        else (
            PROJECT_ROOT
            / "reports"
            / f"validation_calibration_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.json"
        )
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "mock": args.mock,
                "model": getattr(client, "model", None),
                "experiment_id": experiment["id"],
                "database": args.db,
                "validation_settings": config.get_section("settings").get(
                    "validation", {}
                ),
                "summary": summary,
                "scenarios": rows,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"report written: {out}")
    db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
