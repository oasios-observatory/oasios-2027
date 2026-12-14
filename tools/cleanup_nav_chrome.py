"""Audit and soft-exclude navigation-chrome signals from _PublicReportBaseConnector subclasses."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from signal_intelligence.connectors.credibility import (  # noqa: E402
    classify_nav_chrome,
    load_source_independence_config,
)
from signal_intelligence.connectors.public_reports import (  # noqa: E402
    _PublicReportBaseConnector,
)


def _discover_public_report_sources() -> tuple[list[str], list[str]]:
    sources: set[str] = set()
    index_urls: set[str] = set()
    for cls in _PublicReportBaseConnector.__subclasses__():
        sname = str(getattr(cls, "source_name", "") or "").strip().lower()
        if sname:
            sources.add(sname)
        idx_url = str(getattr(cls, "report_index_url", "") or "").strip()
        if idx_url:
            index_urls.add(idx_url)
    return sorted(sources), sorted(index_urls)


def _backup_and_verify_sqlite(src_path: Path, backup_path: Path) -> Path:
    """Create a verified SQLite backup using sqlite3.Connection.backup(), refusing overwrites."""
    if backup_path.exists():
        raise RuntimeError(f"Refusing to overwrite existing backup path: {backup_path}")
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    src_con = sqlite3.connect(str(src_path))
    dst_con = sqlite3.connect(str(backup_path))
    try:
        src_con.backup(dst_con)
        tables = [
            str(r[0])
            for r in src_con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        ]
        for tbl in tables:
            src_cnt = int(
                src_con.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0]
            )
            dst_cnt = int(
                dst_con.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0]
            )
            if src_cnt != dst_cnt:
                raise RuntimeError(
                    f"Backup verification failed for table '{tbl}': source={src_cnt}, backup={dst_cnt}"
                )
    finally:
        dst_con.close()
        src_con.close()
    return backup_path


def audit_and_cleanup_nav_chrome(
    *,
    db_path: Path | str,
    apply: bool = False,
    backup_path: Optional[Path | str] = None,
    config_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Audit all _PublicReportBaseConnector sources and optionally soft-exclude nav_chrome signals."""
    target_db = Path(db_path).resolve()
    live_db = (PROJECT_ROOT / "data" / "oasios.db").resolve()
    verified_backup: Optional[str] = None

    if not target_db.exists():
        raise FileNotFoundError(f"Database not found: {target_db}")

    if apply and target_db == live_db:
        if backup_path is None:
            raise RuntimeError(
                "Refusing to run --apply against data/oasios.db without --backup-path."
            )
        bpath = _backup_and_verify_sqlite(target_db, Path(backup_path).resolve())
        verified_backup = str(bpath)
    elif apply and backup_path is not None:
        bpath = _backup_and_verify_sqlite(target_db, Path(backup_path).resolve())
        verified_backup = str(bpath)

    cfg = load_source_independence_config(config_path=config_path)
    filter_cfg = cfg.get("public_reports_filter") or {}
    sources, index_urls = _discover_public_report_sources()

    con = sqlite3.connect(str(target_db))
    con.row_factory = sqlite3.Row
    try:
        per_source: dict[str, dict[str, Any]] = {}
        nav_ids: list[str] = []
        cat_counts: Counter[str] = Counter()
        field_counts: Counter[str] = Counter()

        for sname in sources:
            rows = [
                dict(r)
                for r in con.execute(
                    "SELECT id, title, description, content, source_name, source_url, "
                    "classification, metadata_json, excluded, excluded_reason "
                    "FROM signals WHERE LOWER(source_name) = ? ORDER BY id",
                    (sname,),
                ).fetchall()
            ]
            empty_desc = sum(
                1 for r in rows if not str(r.get("description") or "").strip()
            )
            empty_content = sum(
                1 for r in rows if not str(r.get("content") or "").strip()
            )
            title_counter = Counter(str(r.get("title") or "") for r in rows)
            src_nav: list[dict[str, Any]] = []
            for r in rows:
                is_nav, reason, field_used = classify_nav_chrome(
                    title=str(r.get("title") or ""),
                    url=str(r.get("source_url") or ""),
                    source_name=sname,
                    content=str(r.get("content") or ""),
                    description=str(r.get("description") or ""),
                    filter_cfg=filter_cfg,
                    index_urls=index_urls,
                )
                field_counts[field_used] += 1
                if is_nav:
                    src_nav.append(
                        {
                            "id": r["id"],
                            "title": r["title"],
                            "reason": reason,
                            "content_field_used": field_used,
                        }
                    )
                    nav_ids.append(str(r["id"]))
                    cat = str(r.get("classification") or "unclassified").strip()
                    cat_counts[cat] += 1

            per_source[sname] = {
                "signal_count": len(rows),
                "empty_description_count": empty_desc,
                "empty_content_count": empty_content,
                "top_repeated_titles": [
                    {"title": t, "count": c} for t, c in title_counter.most_common(5)
                ],
                "nav_chrome_count": len(src_nav),
                "nav_chrome_samples": src_nav[:10],
            }

        scenario_links: list[dict[str, Any]] = []
        parameter_set_links: list[dict[str, Any]] = []
        if nav_ids:
            placeholders = ",".join("?" for _ in nav_ids)
            for r in con.execute(
                f"SELECT ss.scenario_id, s.title AS scenario_title, ss.signal_id, ss.relationship_description "
                f"FROM scenario_signals ss LEFT JOIN scenarios s ON s.id = ss.scenario_id "
                f"WHERE ss.signal_id IN ({placeholders})",
                tuple(nav_ids),
            ).fetchall():
                scenario_links.append(dict(r))

            for r in con.execute(
                f"SELECT pss.parameter_set_id, pss.signal_id, pss.influence_weight "
                f"FROM parameter_set_signals pss "
                f"WHERE pss.signal_id IN ({placeholders})",
                tuple(nav_ids),
            ).fetchall():
                parameter_set_links.append(dict(r))

        updated_count = 0
        if apply and nav_ids:
            placeholders = ",".join("?" for _ in nav_ids)
            cur = con.execute(
                f"UPDATE signals SET excluded = 1, excluded_reason = 'nav_chrome' "
                f"WHERE id IN ({placeholders}) AND (excluded != 1 OR COALESCE(excluded_reason, '') != 'nav_chrome')",
                tuple(nav_ids),
            )
            updated_count = int(cur.rowcount or 0)
            con.commit()

        return {
            "db_path": str(target_db),
            "backup_path": verified_backup,
            "mode": "apply" if apply else "dry_run",
            "audited_sources": sources,
            "content_field_used": "content (fallback: description)",
            "content_field_counts": dict(sorted(field_counts.items())),
            "per_source": per_source,
            "total_nav_chrome": len(nav_ids),
            "nav_chrome_taxonomy_categories": dict(sorted(cat_counts.items())),
            "scenario_provenance_links": scenario_links,
            "parameter_set_provenance_links": parameter_set_links,
            "updated_count": updated_count,
        }
    finally:
        con.close()


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit _PublicReportBaseConnector sources and soft-exclude nav_chrome signals."
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=PROJECT_ROOT / "data" / "fixture_oasios.db",
        help="Target SQLite database path (default: data/fixture_oasios.db).",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        default=False,
        help="Set excluded=1, excluded_reason='nav_chrome' on matched nav-chrome signals (default is dry-run).",
    )
    parser.add_argument(
        "--backup-path",
        type=Path,
        default=None,
        help="Required backup path when --apply is used against data/oasios.db (must not already exist).",
    )
    parser.add_argument("--json", action="store_true", default=False)
    args = parser.parse_args(argv)

    try:
        report = audit_and_cleanup_nav_chrome(
            db_path=args.db_path,
            apply=bool(args.apply),
            backup_path=args.backup_path,
        )
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(
            f"Nav-chrome audit ({report['mode']}) on {report['db_path']}: "
            f"{report['total_nav_chrome']} nav-chrome signal(s) found."
        )
        print(
            f"  Text field evaluated: {report['content_field_used']} "
            f"(counts={report['content_field_counts']})"
        )
        if report.get("backup_path"):
            print(f"  Verified SQLite backup: {report['backup_path']}")
        for sname, info in report["per_source"].items():
            print(
                f"  - {sname}: total={info['signal_count']}, "
                f"empty_content={info['empty_content_count']}, "
                f"empty_desc={info['empty_description_count']}, "
                f"nav_chrome={info['nav_chrome_count']}"
            )
        print(
            f"  Taxonomy categories of nav-chrome: {report['nav_chrome_taxonomy_categories']}"
        )
        print(
            f"  Scenario provenance links: {len(report['scenario_provenance_links'])}; "
            f"Parameter-set provenance links: {len(report['parameter_set_provenance_links'])}"
        )
        if args.apply:
            print(
                f"  Updated rows (excluded=1, excluded_reason='nav_chrome'): {report['updated_count']}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
