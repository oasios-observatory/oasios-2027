"""Inspect parameter_set_signals and optionally link scenario_signals for evidence runs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.database import Database
from database.repositories.scenario_repository import ScenarioRepository


def inspect_and_link(
    db_path: Path,
    apply_links: bool = False,
    only_linked: bool = False,
    verbose: bool = False,
) -> dict[str, object]:
    db = Database(database_path=str(db_path))
    try:
        scenario_rows = db.fetchall(
            """
            SELECT id AS scenario_id, experiment_id, parameter_set_id, status
            FROM scenarios
            WHERE parameter_set_id IS NOT NULL
            ORDER BY rowid ASC
            """
        )

        findings: list[dict[str, object]] = []
        linked_count = 0
        repo = ScenarioRepository(db)

        for row in scenario_rows:
            s_id = row["scenario_id"]
            p_id = row["parameter_set_id"]

            param_sigs = db.fetchall(
                "SELECT signal_id, influence_weight FROM parameter_set_signals WHERE parameter_set_id = ?",
                (p_id,),
            )
            scen_sigs = db.fetchall(
                "SELECT signal_id FROM scenario_signals WHERE scenario_id = ?",
                (s_id,),
            )

            existing_scen_ids = {r["signal_id"] for r in scen_sigs}
            missing_ids = [
                r["signal_id"]
                for r in param_sigs
                if r["signal_id"] not in existing_scen_ids
            ]

            if apply_links and missing_ids:
                for sig_id in missing_ids:
                    if hasattr(repo, "add_signal"):
                        repo.add_signal(s_id, sig_id)
                        linked_count += 1
                    elif hasattr(repo, "link_signal"):
                        repo.link_signal(s_id, sig_id)
                        linked_count += 1

            if only_linked and not param_sigs and not scen_sigs:
                continue

            item: dict[str, object] = {
                "scenario_id": s_id,
                "parameter_set_id": p_id,
                "status": row["status"],
                "parameter_signal_count": len(param_sigs),
                "scenario_signal_count": len(scen_sigs),
                "missing_count": len(missing_ids),
            }
            if verbose:
                item["signal_weights"] = [
                    {
                        "signal_id": r["signal_id"],
                        "influence_weight": r["influence_weight"],
                    }
                    for r in param_sigs
                ]
                item["missing_scenario_signal_ids"] = missing_ids

            findings.append(item)

        return {
            "database": str(db_path),
            "scenarios_checked": len(scenario_rows),
            "items_shown": len(findings),
            "links_added": linked_count,
            "items": findings,
        }
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inspect evidence signal provenance links."
    )
    parser.add_argument("positional_db", nargs="?", default=None)
    parser.add_argument("--db-path", default=None)
    parser.add_argument("--apply", action="store_true", default=False)
    parser.add_argument("--only-linked", action="store_true", default=False)
    parser.add_argument("--verbose", action="store_true", default=False)
    args = parser.parse_args()

    raw_path = args.db_path or args.positional_db or "data/oasios.db"
    print(
        json.dumps(
            inspect_and_link(
                Path(raw_path),
                apply_links=args.apply,
                only_linked=args.only_linked,
                verbose=args.verbose,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
