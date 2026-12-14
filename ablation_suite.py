"""
OASIOS Empirical Ablation & Evaluation Menu Runner.

Provides an interactive menu to run compact `--cold` evidence-based signal
sensitivity ablations via `run_experiment.py` and print structured results
with analytical commentary on provenance links, scenario depth, and timing.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_DB = Path("data/oasios.db")
RUNNER_SCRIPT = Path("run_experiment.py")


@dataclass(frozen=True)
class AblationCell:
    key: str
    label: str
    name_prefix: str
    extra_args: tuple[str, ...]
    rationale: str


CELLS: list[AblationCell] = [
    AblationCell(
        key="base",
        label="Cold Baseline (evidence_based, default signal selection)",
        name_prefix="ablate_cold_base",
        extra_args=("--method", "evidence_based", "--cold"),
        rationale="Establishes a cold-start evidence_based reference point with default signal filtering.",
    ),
    AblationCell(
        key="minrel",
        label="High Relevance Filter (--min-relevance 0.45, --cold)",
        name_prefix="ablate_cold_minrel_045",
        extra_args=("--method", "evidence_based", "--min-relevance", "0.45", "--cold"),
        rationale="Tests whether excluding lower-relevance signals narrows provenance links and shifts parameters.",
    ),
    AblationCell(
        key="maxsig",
        label="Signal Cap (--max-signals 1, --cold)",
        name_prefix="ablate_cold_maxsig_1",
        extra_args=("--method", "evidence_based", "--max-signals", "1", "--cold"),
        rationale="Tests whether capping linked signals to 1 attenuates parameter shifts compared to multi-signal runs.",
    ),
    AblationCell(
        key="cap_cls",
        label="Classification Filter (--signal-classification ai_capability, --cold)",
        name_prefix="ablate_cold_cap",
        extra_args=(
            "--method",
            "evidence_based",
            "--signal-classification",
            "capability_scaling",
            "--cold",
        ),
        rationale="Isolates ai_capability signals to see if domain focus changes linked signal count or narrative depth.",
    ),
]


def _connect_readonly(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def fetch_signal_pool(db_path: Path) -> list[dict[str, Any]]:
    with _connect_readonly(db_path) as conn:
        rows = conn.execute("""
            SELECT
                COALESCE(classification, '<none>') AS classification,
                COUNT(*) AS signal_count,
                ROUND(MIN(relevance_score), 3) AS min_relevance,
                ROUND(AVG(relevance_score), 3) AS avg_relevance,
                ROUND(MAX(relevance_score), 3) AS max_relevance
            FROM signals
            WHERE COALESCE(excluded, 0) = 0
            GROUP BY COALESCE(classification, '<none>')
            ORDER BY signal_count DESC, classification ASC
            """).fetchall()
    return [dict(r) for r in rows]


def fetch_experiment_rows(
    db_path: Path, exp_names: list[str] | None = None
) -> list[dict[str, Any]]:
    with _connect_readonly(db_path) as conn:
        where_sql = ""
        params: tuple[Any, ...] = ()
        if exp_names:
            placeholders = ", ".join("?" for _ in exp_names)
            where_sql = f"WHERE e.name IN ({placeholders})"
            params = tuple(exp_names)

        rows = conn.execute(
            f"""
            SELECT
                e.id,
                e.name,
                e.generation_method,
                e.status,
                e.random_seed,
                e.created_at,
                (SELECT COUNT(*) FROM parameter_sets ps WHERE ps.experiment_id = e.id) AS param_sets,
                (SELECT COUNT(*) FROM scenarios s WHERE s.experiment_id = e.id) AS scenarios,
                (SELECT COUNT(*) FROM scenarios s WHERE s.experiment_id = e.id AND s.status = 'validated') AS validated_scenarios,
                (SELECT COUNT(*) FROM parameter_set_signals pss
                 WHERE pss.parameter_set_id IN (SELECT id FROM parameter_sets WHERE experiment_id = e.id)) AS pss_links,
                (SELECT COUNT(*) FROM scenario_signals ss
                 WHERE ss.scenario_id IN (SELECT id FROM scenarios WHERE experiment_id = e.id)) AS ss_links,
                ROUND(AVG(LENGTH(COALESCE(s.narrative, ''))), 1) AS avg_narrative_chars,
                ROUND(AVG(LENGTH(COALESCE(s.summary, ''))), 1) AS avg_summary_chars,
                (SELECT s2.model_name FROM scenarios s2 WHERE s2.experiment_id = e.id LIMIT 1) AS model_name
            FROM experiments e
            LEFT JOIN scenarios s ON s.experiment_id = e.id
            {where_sql}
            GROUP BY e.id
            ORDER BY e.created_at DESC
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def comment_on_results(
    rows: list[dict[str, Any]], pool: list[dict[str, Any]]
) -> list[str]:
    notes: list[str] = []
    if not rows:
        notes.append("No matching experiments found yet in the database.")
        return notes

    total_signals = sum(int(p["signal_count"]) for p in pool)
    if total_signals <= 5:
        notes.append(
            f"Signal pool is small ({total_signals} signals total): thresholds like --min-relevance 0.45 "
            "or --max-signals 1 will produce sharp step changes or zero out sparse buckets."
        )

    for r in rows:
        method = r["generation_method"]
        pss = int(r["pss_links"] or 0)
        ss = int(r["ss_links"] or 0)
        scen = int(r["scenarios"] or 0)
        val = int(r["validated_scenarios"] or 0)
        nar = r["avg_narrative_chars"]

        if method == "evidence_based" and scen > 0 and (pss == 0 or ss == 0):
            notes.append(
                f"[{r['name']}] Warning: evidence_based run has {scen} scenarios but pss_links={pss}, ss_links={ss} "
                "(provenance links missing or not propagated)."
            )
        elif method == "evidence_based" and pss > 0 and pss == ss:
            notes.append(
                f"[{r['name']}] Provenance intact: {pss} parameter_set_signals linked and propagated 1:1 to scenario_signals "
                f"({val}/{scen} validated, model={r['model_name']}, avg_narrative={nar} chars)."
            )
        elif method == "speculative":
            notes.append(
                f"[{r['name']}] Speculative baseline: pss_links={pss}, ss_links={ss} "
                f"({val}/{scen} validated, model={r['model_name']}, avg_narrative={nar} chars)."
            )
    return notes


def run_cell(
    cell: AblationCell,
    *,
    db_path: Path = DEFAULT_DB,
    seed: int = 200,
    count: int = 1,
    model: str | None = None,
) -> None:
    exp_name = f"{cell.name_prefix}_s{seed}"
    cmd = [
        sys.executable,
        str(RUNNER_SCRIPT),
        "--name",
        exp_name,
        "--count",
        str(count),
        "--seed",
        str(seed),
        "--db",
        str(db_path),
        *cell.extra_args,
    ]
    if model:
        cmd.extend(["--model", model])

    print(f"\n=== Running Cell: {cell.label} ===")
    print(f"Rationale: {cell.rationale}")
    print("Command:", " ".join(cmd))

    t0 = time.perf_counter()
    proc = subprocess.run(cmd, text=True)
    elapsed = time.perf_counter() - t0

    print(f"\nExit code: {proc.returncode} | Elapsed: {elapsed:.2f}s")
    if proc.returncode != 0:
        print(
            "Commentary: Experiment runner exited non-zero; check logs above before comparing results."
        )
        return

    pool = fetch_signal_pool(db_path)
    rows = fetch_experiment_rows(db_path, [exp_name, "comp_ev_s200", "comp_spec_s200"])
    target_rows = [r for r in rows if r["name"] == exp_name]
    print("\n--- Run Metrics ---")
    print(json.dumps(target_rows, indent=2))

    print("\n--- Commentary ---")
    for note in comment_on_results(target_rows, pool):
        print(" *", note)


def inspect_suite(db_path: Path = DEFAULT_DB) -> None:
    pool = fetch_signal_pool(db_path)
    names = [f"{c.name_prefix}_s200" for c in CELLS] + [
        "comp_ev_s200",
        "comp_spec_s200",
        "ev_provenance_check",
    ]
    rows = fetch_experiment_rows(db_path, names)
    # Deduplicate by name preserving order
    seen: set[str] = set()
    filtered: list[dict[str, Any]] = []
    for r in rows:
        if r["name"] not in seen:
            seen.add(r["name"])
            filtered.append(r)

    print("\n=== Signal Pool Summary ===")
    print(json.dumps(pool, indent=2))

    print("\n=== Ablation & Reference Runs ===")
    print(json.dumps(filtered, indent=2))

    print("\n=== Commentary ===")
    for note in comment_on_results(filtered, pool):
        print(" *", note)


def interactive_menu(
    db_path: Path, default_seed: int, default_count: int, default_model: str | None
) -> None:
    seed = default_seed
    count = default_count
    model = default_model

    while True:
        print("\n========================================================")
        print(
            f"OASIOS Ablation Suite | DB={db_path} | seed={seed} | count={count} | model={model or 'config'}"
        )
        print("========================================================")
        for idx, cell in enumerate(CELLS, 1):
            print(f"  {idx}) {cell.label}")
        print("  5) Run ALL 4 cold ablation cells sequentially")
        print("  6) Inspect database summary & commentary (read-only)")
        print("  7) Change seed / scenario count / model override")
        print("  q) Quit")

        choice = input("\nSelect an option: ").strip().lower()
        if choice == "q":
            break
        if choice in {"1", "2", "3", "4"}:
            run_cell(
                CELLS[int(choice) - 1],
                db_path=db_path,
                seed=seed,
                count=count,
                model=model,
            )
        elif choice == "5":
            for cell in CELLS:
                run_cell(cell, db_path=db_path, seed=seed, count=count, model=model)
            inspect_suite(db_path)
        elif choice == "6":
            inspect_suite(db_path)
        elif choice == "7":
            raw_seed = input(f"Seed [{seed}]: ").strip()
            raw_count = input(f"Scenario count [{count}]: ").strip()
            raw_model = input(
                f"Model override [current={model or 'none'}, '-' to clear]: "
            ).strip()
            if raw_seed:
                seed = int(raw_seed)
            if raw_count:
                count = max(1, int(raw_count))
            if raw_model == "-":
                model = None
            elif raw_model:
                model = raw_model
        else:
            print("Invalid selection.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="OASIOS --cold signal sensitivity ablation menu & runner"
    )
    parser.add_argument(
        "--db", type=Path, default=DEFAULT_DB, help="Path to SQLite database"
    )
    parser.add_argument(
        "--seed", type=int, default=200, help="Base random seed (default: 200)"
    )
    parser.add_argument(
        "--count",
        type=int,
        default=1,
        help="Scenarios per run (default: 1 for CPU cold runs)",
    )
    parser.add_argument(
        "--model", type=str, default=None, help="Optional Ollama model override"
    )
    parser.add_argument(
        "--cell",
        choices=[c.key for c in CELLS] + ["all", "inspect"],
        default=None,
        help="Optional non-interactive action",
    )
    args = parser.parse_args()

    if args.cell == "inspect":
        inspect_suite(args.db)
        return
    if args.cell == "all":
        for cell in CELLS:
            run_cell(
                cell,
                db_path=args.db,
                seed=args.seed,
                count=args.count,
                model=args.model,
            )
        inspect_suite(args.db)
        return
    if args.cell:
        selected = next(c for c in CELLS if c.key == args.cell)
        run_cell(
            selected,
            db_path=args.db,
            seed=args.seed,
            count=args.count,
            model=args.model,
        )
        return

    interactive_menu(args.db, args.seed, args.count, args.model)


if __name__ == "__main__":
    main()
