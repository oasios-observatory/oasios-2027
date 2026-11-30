"""Inspect parameter_set_signals and optionally link scenario_signals for evidence runs."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.database import Database
from database.repositories.scenario_repository import ScenarioRepository


def inspect_and_link(db_path: Path, apply_links: bool = False) -> dict[str, object]:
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
                "SELECT signal_id, weight FROM parameter_set_signals WHERE parameter_set_id = ?",
                (p_id,),
            )
            scen_sigs = db.fetchall(
                "SELECT signal_id FROM scenario_signals WHERE scenario_id = ?",
                (s_id,),
            )

            existing_scen_ids = {r["signal_id"] for r in scen_sigs}
            missing_ids = [r["signal_id"] for r in param_sigs if r["signal_id"] not in existing_scen_ids]

            if apply_links and missing_ids:
                for sig_id in missing_ids:
                    if hasattr(repo, "add_signal"):
                        repo.add_signal(s_id, sig_id)
                        linked_count += 1
                    elif hasattr(repo, "link_signal"):
                        repo.link_signal(s_id, sig_id)
                        linked_count += 1

            findings.append(
                {
                    "scenario_id": s_id,
                    "parameter_set_id": p_id,
                    "status": row["status"],
                    "parameter_signal_count": len(param_sigs),
                    "scenario_signal_count": len(scen_sigs),
                    "missing_scenario_signal_ids": missing_ids,
                }
            )

        return {
            "database": str(db_path),
            "scenarios_checked": len(findings),
            "links_added": linked_count,
            "items": findings,
        }
    finally:
        db.close()


def main() -> None:
    apply = "--apply" in sys.argv[1:]
    positional = [Path(a) for a in sys.argv[1:] if not a.startswith("--")]
    db_path = positional[0] if positional else Path("data/oasios.db")
    print(json.dumps(inspect_and_link(db_path, apply_links=apply), indent=2))


if __name__ == "__main__":
    main()