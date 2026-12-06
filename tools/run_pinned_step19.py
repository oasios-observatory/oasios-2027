"""Resumable, digest-pinned Step 19 experiment runner for local Ollama (Gemma3:4b).

Safety & reproducibility contract:
- Queries Ollama for the exact model digest and REFUSES to run if missing or 'latest'.
- Records the pinned digest as `model_version` on every generated scenario.
- Enforces `--cold` (`keep_alive=0`) by default and fixed seeds `1000..1029` (n=30/condition).
- Supports `--resume` and `--dry-run` (never runs inference when `--dry-run` is set).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional
from urllib.error import URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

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
from genetic_algorithm.evolution_manager import EvolutionManager
from parameter_engine.evidence_generator import EvidenceParameterGenerator
from parameter_engine.genetic_generator import GeneticParameterGenerator
from parameter_engine.speculative_generator import SpeculativeParameterGenerator
from scenario_engine.scenario_generator import ScenarioGenerator

STEP19_SEEDS: tuple[int, ...] = tuple(range(1000, 1030))

STEP19_CONDITIONS: dict[str, dict[str, Any]] = {
    "speculative": {
        "method": "speculative",
        "description": "Baseline randomized parameter sampling (n=30, seeds 1000..1029).",
    },
    "evidence_influence_on_overrides_off": {
        "method": "evidence_based",
        "influence_enabled": True,
        "categorical_overrides": False,
        "strength": 1.0,
        "description": "Evidence-based with numeric deltas only (categorical overrides off).",
    },
    "evidence_deltas_only": {
        "method": "evidence_based",
        "influence_enabled": True,
        "categorical_overrides": False,
        "strength": 1.0,
        "description": "Explicit deltas-only alias for Step 19 comparison.",
    },
    "evidence_overrides_on": {
        "method": "evidence_based",
        "influence_enabled": True,
        "categorical_overrides": True,
        "strength": 1.0,
        "description": "Evidence-based with numeric deltas and categorical regime overrides on.",
    },
    "evidence_strength_0": {
        "method": "evidence_based",
        "influence_enabled": True,
        "categorical_overrides": False,
        "strength": 0.0,
        "description": "Strength sweep: strength=0.0 (zero-influence control).",
    },
    "evidence_strength_025": {
        "method": "evidence_based",
        "influence_enabled": True,
        "categorical_overrides": False,
        "strength": 0.25,
        "description": "Strength sweep: strength=0.25.",
    },
    "evidence_strength_050": {
        "method": "evidence_based",
        "influence_enabled": True,
        "categorical_overrides": False,
        "strength": 0.5,
        "description": "Strength sweep: strength=0.50.",
    },
    "evidence_strength_100": {
        "method": "evidence_based",
        "influence_enabled": True,
        "categorical_overrides": False,
        "strength": 1.0,
        "description": "Strength sweep: strength=1.0.",
    },
    "genetic": {
        "method": "genetic",
        "population_size": 6,
        "generations": 2,
        "description": "Evolutionary parameter search (pop=6, gen=2, n=30, seeds 1000..1029).",
    },
}


def validate_pinned_digest(digest: Optional[str]) -> str:
    """Validate that a model digest is present, non-empty, and not 'latest'."""
    if not digest or not isinstance(digest, str):
        raise ValueError("Refusing to run: Ollama model digest is missing.")
    cleaned = digest.strip()
    if not cleaned or cleaned.lower() == "latest":
        raise ValueError(
            f"Refusing to run: unpinned model version {digest!r} ('latest' is forbidden)."
        )
    if not (cleaned.startswith("sha256:") or len(cleaned) >= 12):
        raise ValueError(
            f"Refusing to run: model digest {digest!r} is not a valid pinned digest."
        )
    return cleaned


def fetch_ollama_model_digest(
    model_name: str,
    *,
    base_url: str = "http://localhost:11434",
    timeout: float = 10.0,
) -> str:
    """Query local Ollama /api/tags (and /api/show fallback) for the pinned model digest."""
    tags_url = f"{base_url.rstrip('/')}/api/tags"
    try:
        with urlopen(Request(tags_url, method="GET"), timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        for item in payload.get("models") or []:
            name = str(item.get("name") or item.get("model") or "")
            if name.lower() == model_name.lower() or name.lower().startswith(
                f"{model_name.lower()}:"
            ):
                digest = item.get("digest")
                if digest:
                    return validate_pinned_digest(
                        f"sha256:{digest}"
                        if not str(digest).startswith("sha256:")
                        else str(digest)
                    )
    except (URLError, OSError, ValueError):
        pass

    show_url = f"{base_url.rstrip('/')}/api/show"
    req = Request(
        show_url,
        data=json.dumps({"name": model_name}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        digest = data.get("digest") or (data.get("model_info") or {}).get(
            "general.file_type"
        )
        if not digest:
            raise ValueError(
                f"Ollama /api/show did not return a digest for {model_name!r}."
            )
        return validate_pinned_digest(str(digest))
    except (URLError, OSError) as exc:
        raise RuntimeError(
            f"Unable to reach Ollama at {base_url} to resolve digest for {model_name!r}: {exc}"
        ) from exc


def run_step19_condition(
    condition_name: str,
    *,
    db_path: Path = Path("data/oasios.db"),
    model_name: str = "Gemma3:4b",
    model_digest: Optional[str] = None,
    base_url: str = "http://localhost:11434",
    cold: bool = True,
    resume: bool = True,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Execute or dry-run one Step 19 condition with a verified pinned Ollama digest."""
    if condition_name not in STEP19_CONDITIONS:
        raise ValueError(
            f"Unknown condition {condition_name!r}. Valid: {sorted(STEP19_CONDITIONS)}"
        )

    spec = STEP19_CONDITIONS[condition_name]
    pinned_digest = (
        validate_pinned_digest(model_digest)
        if model_digest is not None
        else fetch_ollama_model_digest(model_name, base_url=base_url)
    )

    if dry_run:
        return {
            "dry_run": True,
            "condition": condition_name,
            "model_name": model_name,
            "model_version": pinned_digest,
            "cold": cold,
            "resume": resume,
            "seeds": list(STEP19_SEEDS),
            "target_scenarios": len(STEP19_SEEDS),
            "spec": spec,
        }

    db = Database(db_path)
    db.initialize()
    config = ConfigManager()
    config.set("ollama.model", model_name)
    config.set("ollama.model_version", pinned_digest)
    if cold:
        config.set("ollama.keep_alive", 0)

    logger_mgr = LoggingManager(config_manager=config)
    ollama = OllamaClient(config=config, logger_manager=logger_mgr)
    ollama.model = model_name
    ollama.model_version = pinned_digest

    exp_repo = ExperimentRepository(db)
    param_repo = ParameterRepository(db)
    scen_repo = ScenarioRepository(db)
    sig_repo = SignalRepository(db)
    evo_repo = EvolutionRepository(db)

    exp_mgr = ExperimentManager(
        database=db,
        config=config,
        logger_manager=logger_mgr,
        ollama_client=ollama,
        experiment_repository=exp_repo,
        parameter_repository=param_repo,
        scenario_repository=scen_repo,
        signal_repository=sig_repo,
        evolution_repository=evo_repo,
    )
    scen_gen = ScenarioGenerator(
        database=db,
        config=config,
        logger_manager=logger_mgr,
        ollama_client=ollama,
        scenario_repository=scen_repo,
    )

    method = spec["method"]
    if method == "evidence_based":
        config.set(
            "evidence_influence.enabled", bool(spec.get("influence_enabled", True))
        )
        config.set(
            "evidence_influence.categorical_overrides",
            bool(spec.get("categorical_overrides", False)),
        )
        config.set("evidence_influence.strength", float(spec.get("strength", 1.0)))
        param_gen: Any = EvidenceParameterGenerator(
            signal_repository=sig_repo,
            parameter_repository=param_repo,
            config=config,
            logger_manager=logger_mgr,
        )
    elif method == "genetic":
        param_gen = GeneticParameterGenerator(
            config=config,
            logger_manager=logger_mgr,
            parameter_repository=param_repo,
        )
    else:
        param_gen = SpeculativeParameterGenerator(
            config=config,
            logger_manager=logger_mgr,
            parameter_repository=param_repo,
        )

    exec_mgr = ExecutionManager(
        experiment_manager=exp_mgr,
        parameter_generator=param_gen,
        scenario_generator=scen_gen,
        signal_repository=sig_repo,
        evolution_manager=(
            EvolutionManager(config=config, logger_manager=logger_mgr)
            if method == "genetic"
            else None
        ),
    )

    exp_name = f"step19_{condition_name}_{pinned_digest[:19]}"
    existing = [e for e in exp_repo.get_all() if e.get("name") == exp_name]
    if resume and existing:
        exp_id = str(existing[0]["id"])
    else:
        exp = exp_mgr.create_experiment(
            name=exp_name,
            generation_method=method,
            random_seed=STEP19_SEEDS[0],
            configuration={
                "step19_condition": condition_name,
                "model_name": model_name,
                "model_version": pinned_digest,
                "cold": cold,
                **spec,
            },
        )
        exp_id = str(exp["id"])

    existing_seeds = {
        int(s["random_seed"])
        for s in scen_repo.get_all(include_excluded=False)
        if str(s.get("experiment_id")) == exp_id and s.get("random_seed") is not None
    }
    remaining = [s for s in STEP19_SEEDS if not (resume and s in existing_seeds)]

    completed = 0
    for seed in remaining:
        res = exec_mgr.run_experiment(
            exp_id,
            scenario_count=1,
            base_seed=seed,
            population_size=spec.get("population_size"),
            generations=spec.get("generations"),
            cold=cold,
            resume=resume,
            require_ollama=True,
        )
        completed += int(getattr(res, "validated", 0))

    # Stamp pinned digest on any newly created scenarios for this experiment
    with db.transaction():
        db.execute(
            "UPDATE scenarios SET model_version = ? WHERE experiment_id = ? AND (model_version IS NULL OR LOWER(model_version) = 'latest')",
            (pinned_digest, exp_id),
        )
    db.close()
    return {
        "dry_run": False,
        "condition": condition_name,
        "experiment_id": exp_id,
        "model_version": pinned_digest,
        "completed_new": completed,
        "skipped_existing": len(existing_seeds),
    }


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="OASIOS Step 19 digest-pinned runner.")
    parser.add_argument("--condition", default="all", help="Condition name or 'all'.")
    parser.add_argument("--db", type=Path, default=Path("data/oasios.db"))
    parser.add_argument("--model", default="Gemma3:4b")
    parser.add_argument(
        "--digest",
        default=None,
        help="Explicit sha256:... digest (otherwise queried from Ollama).",
    )
    parser.add_argument("--ollama-url", default="http://localhost:11434")
    parser.add_argument(
        "--no-cold", action="store_true", help="Disable --cold (not recommended)."
    )
    parser.add_argument(
        "--no-resume", action="store_true", help="Disable resumable seed skipping."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate digest and print plan without running Ollama.",
    )
    args = parser.parse_args(argv)

    targets = (
        list(STEP19_CONDITIONS.keys()) if args.condition == "all" else [args.condition]
    )
    out = [
        run_step19_condition(
            cond,
            db_path=args.db,
            model_name=args.model,
            model_digest=args.digest,
            base_url=args.ollama_url,
            cold=not args.no_cold,
            resume=not args.no_resume,
            dry_run=args.dry_run,
        )
        for cond in targets
    ]
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
