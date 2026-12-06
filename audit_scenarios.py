#!/usr/bin/env python3
"""
OASIOS — Stored Scenario Audit
============================================================

Re-validates scenarios already stored in a database using the CURRENT
Validation System. Read-only: nothing is written, no LLM is called.

Use it after changing validation rules to find stored scenarios that
earlier rules let through (for example, a ``validated`` scenario whose
text is pasted prompt parameters).

Examples
--------
    python audit_scenarios.py --db data/calibration.db
    python audit_scenarios.py --db data/calibration.db --status validated -v
    python audit_scenarios.py --db data/calibration.db --status validated --show
    python audit_scenarios.py --db data/calibration.db --show --full   # all text
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config_manager import ConfigManager  # noqa: E402
from core.logging_manager import logging_manager  # noqa: E402
from database.database import Database  # noqa: E402
from database.repositories.scenario_repository import ScenarioRepository  # noqa: E402
from validation import ValidationManager  # noqa: E402

METADATA_KEYS = ("parameter_set_id", "generation_method", "random_seed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("Examples")[0].strip())
    parser.add_argument("--db", default=str(PROJECT_ROOT / "data" / "calibration.db"))
    parser.add_argument(
        "--status",
        choices=["draft", "validated", "rejected", "archived"],
        default=None,
        help="audit only scenarios with this stored status",
    )
    parser.add_argument(
        "-v", "--verbose", action="store_true", help="print every error message"
    )
    parser.add_argument(
        "--show",
        action="store_true",
        help="print title, summary and wildcards of every audited scenario",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="with --show, also print narrative arcs and implications",
    )
    args = parser.parse_args()

    if not Path(args.db).exists():
        print(f"Database not found: {args.db}")
        return 1

    db = Database(database_path=args.db)
    repository = ScenarioRepository(db)
    records = (
        repository.get_by_status(args.status) if args.status else repository.get_all()
    )

    manager = ValidationManager(config=ConfigManager(), logger_manager=logging_manager)

    audited = skipped = 0
    failing: list[tuple[dict, list]] = []
    code_counts: Counter = Counter()
    warned: list[tuple[dict, list]] = []
    warning_counts: Counter = Counter()
    shown: list[tuple[dict, dict, bool]] = []

    for record in records:
        scenario = (record.get("assembled_data") or {}).get("scenario")
        if not isinstance(scenario, dict):
            skipped += 1
            continue

        metadata = {key: scenario.get(key) for key in METADATA_KEYS}
        payload = {k: v for k, v in scenario.items() if k not in METADATA_KEYS}

        report = manager.validate(
            payload,
            parameters=record.get("structured_data") or None,
            metadata=metadata,
        )
        audited += 1
        shown.append((record, payload, bool(report.errors)))

        if report.errors:
            failing.append((record, report.errors))
            code_counts.update({issue.code for issue in report.errors})
        if report.warnings:
            warned.append((record, report.warnings))
            warning_counts.update({issue.code for issue in report.warnings})

    print(
        f"audited {audited} scenario(s)"
        + (f", skipped {skipped} without stored scenario data" if skipped else "")
    )
    print(f"  pass current rules: {audited - len(failing)}")
    print(f"  fail current rules: {len(failing)}")

    if failing:
        print("\nscenarios affected per error code:")
        for code, count in code_counts.most_common():
            print(f"  {code:<22} {count}")

        print("\nfailing scenarios:")
        for record, errors in failing:
            codes = ", ".join(sorted({e.code for e in errors}))
            seed = (
                (record.get("assembled_data") or {})
                .get("scenario", {})
                .get("random_seed")
            )
            print(
                f"  {record['id']}  stored_status={record['status']:<9} seed={seed}  {codes}"
            )
            if args.verbose:
                for issue in errors:
                    print(f"      {issue.format()}")

    if warned:
        print(f"\nscenarios with warnings (non-blocking): {len(warned)}")
        for code, count in warning_counts.most_common():
            print(f"  {code:<22} {count}")
        if args.verbose:
            for record, warnings in warned:
                print(f"  {record['id']}")
                for issue in warnings:
                    print(f"      {issue.format()}")

    if args.show:
        print("\n" + "=" * 72)
        for record, payload, failed in shown:
            seed = payload.get(
                "random_seed",
                (record.get("assembled_data") or {})
                .get("scenario", {})
                .get("random_seed"),
            )
            print(
                f"\n--- {record['id']}  stored_status={record['status']}  "
                f"{'FAILS current rules' if failed else 'passes'}"
            )
            print(f"title:   {payload.get('title')}")
            print(f"summary: {payload.get('executive_summary')}")
            print("wildcards:")
            for item in payload.get("wildcards") or []:
                print(f"  - {item}")
            if args.full:
                for group in ("narrative_arcs", "implications"):
                    print(f"{group}:")
                    for key, value in (payload.get(group) or {}).items():
                        print(f"  {key}: {value}")

    db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
