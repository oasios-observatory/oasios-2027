"""PDF report parity harness for Stage B ReportModel extraction.

Generates a full PDF report from a copied DB (never mutating the input DB),
extracts per-page text via pdfplumber, normalizes timestamps, git state,
hashes, and live Process RSS, and diffs against a stored baseline.
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.pdf_report import generate_pdf_report  # noqa: E402

DEFAULT_DB = ROOT / "data" / "fixture_oasios.db"
DEFAULT_BASELINE = ROOT / "tools" / "parity_baselines" / "fixture_full.json"

_RE_ISO_TS = re.compile(
    r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?)?(?:\s*UTC|Z|[+-]\d{2}:?\d{2})?"
)
_RE_GIT_COMMIT = re.compile(r"Git Commit\s+\S+(?:\s+\(dirty\))?")
_RE_DB_SHA = re.compile(r"(Database SHA-256\s+\S+\s+)\([0-9a-f]{6,64}\)")
_RE_HEX_ID = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b"
)
_RE_RSS = re.compile(r"(Process RSS \(MB\)\s+)\d+(?:\.\d+)?")
_RE_SNAP_HASH = re.compile(r"(Snapshot(?:\s+Hash)?[:\s]+)[0-9a-f]{7,64}", re.IGNORECASE)


def normalize_page_text(text: str) -> str:
    """Normalize nondeterministic fields (timestamps, git state, hashes, RSS)."""
    out = _RE_ISO_TS.sub("<TIMESTAMP>", text)
    out = _RE_GIT_COMMIT.sub("Git Commit <GIT>", out)
    out = _RE_DB_SHA.sub(r"\1(<SHA256>)", out)
    out = _RE_SNAP_HASH.sub(r"\1<HASH>", out)
    out = _RE_HEX_ID.sub("<UUID>", out)
    out = _RE_RSS.sub(r"\1<RSS>", out)
    return out


def extract_normalized_pages(
    db_path: Path,
    *,
    report_type: str = "full",
    reviewed_only: bool = True,
) -> list[str]:
    """Generate report against a temporary copy of db_path and return normalized page texts."""
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        db_copy = td_path / db_path.name
        shutil.copy2(db_path, db_copy)
        out_pdf = td_path / "report.pdf"
        generate_pdf_report(
            db_path=str(db_copy),
            output_path=out_pdf,
            report_type=report_type,
            reviewed_only=reviewed_only,
            allow_dirty=True,
        )
        try:
            import pdfplumber  # type: ignore[import-not-found]

            with pdfplumber.open(str(out_pdf)) as pdf:
                return [normalize_page_text(p.extract_text() or "") for p in pdf.pages]
        except ModuleNotFoundError:
            from pypdf import PdfReader

            reader = PdfReader(str(out_pdf))
            return [normalize_page_text(p.extract_text() or "") for p in reader.pages]


def _run_model_validator_warnings(db_path: Path, report_type: str) -> list[str]:
    try:
        from analysis.report_model.assemble import assemble_report_model
        from analysis.report_model.validators import validate_report_model
        from interface import open_services
    except ImportError:
        return []

    ctx = open_services(str(db_path))
    try:
        model = assemble_report_model(ctx, report_type=report_type)
    finally:
        ctx.close()
    violations = validate_report_model(model)
    return [f"WARNING [{v.code}] {v.location}: {v.message}" for v in violations]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PDF report parity harness.")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB)
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    parser.add_argument("--report-type", default="full")
    parser.add_argument("--include-unreviewed", action="store_true")
    parser.add_argument("--update-baseline", action="store_true")
    parser.add_argument("--check-determinism", action="store_true")
    args = parser.parse_args(argv)

    reviewed_only = not args.include_unreviewed
    pages = extract_normalized_pages(
        args.db_path, report_type=args.report_type, reviewed_only=reviewed_only
    )

    for warn in _run_model_validator_warnings(args.db_path, args.report_type):
        print(warn)

    if args.check_determinism:
        pages_2 = extract_normalized_pages(
            args.db_path, report_type=args.report_type, reviewed_only=reviewed_only
        )
        if pages != pages_2:
            print("PARITY NONDETERMINISM DETECTED between two back-to-back runs!")
            for idx, (a, b) in enumerate(zip(pages, pages_2), 1):
                if a != b:
                    for line in difflib.unified_diff(
                        a.splitlines(),
                        b.splitlines(),
                        fromfile=f"run1_p{idx}",
                        tofile=f"run2_p{idx}",
                        lineterm="",
                    ):
                        print(line)
            return 2

    payload: dict[str, Any] = {
        "db_name": args.db_path.name,
        "report_type": args.report_type,
        "reviewed_only": reviewed_only,
        "page_count": len(pages),
        "pages": pages,
    }

    if args.update_baseline:
        args.baseline.parent.mkdir(parents=True, exist_ok=True)
        args.baseline.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(f"Baseline written: {args.baseline} ({len(pages)} pages)")
        return 0

    if not args.baseline.is_file():
        print(
            f"ERROR: Baseline not found: {args.baseline}. Run with --update-baseline first."
        )
        return 1

    baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
    base_pages: list[str] = baseline["pages"]
    if pages == base_pages:
        print(f"PARITY PASS: {len(pages)} pages match {args.baseline}")
        return 0

    print(f"PARITY FAIL: got {len(pages)} pages vs baseline {len(base_pages)} pages")
    max_p = max(len(pages), len(base_pages))
    for i in range(max_p):
        a = base_pages[i] if i < len(base_pages) else ""
        b = pages[i] if i < len(pages) else ""
        if a != b:
            for line in difflib.unified_diff(
                a.splitlines(),
                b.splitlines(),
                fromfile=f"baseline_p{i + 1}",
                tofile=f"current_p{i + 1}",
                lineterm="",
            ):
                print(line)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
