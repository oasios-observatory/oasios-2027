"""PDF report parity harness for Stage B ReportModel extraction.

Generates a full PDF report from a copied DB (never mutating the input DB),
extracts per-page text via pdfplumber (or pypdf fallback), normalizes timestamps,
git state, hashes, and live Process RSS, and diffs against a stored baseline.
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


def _ensure_root_first_on_sys_path(root: Path) -> None:
    root_str = str(root)
    root_resolved = str(root.resolve())
    sys.path[:] = [
        p for p in sys.path if p != root_str and p != root_resolved
    ]
    sys.path.insert(0, root_str)


def _extract_finder_paths(finder: Any, mod_name: str) -> list[Path]:
    paths: list[Path] = []
    candidates: list[Any] = [finder]
    mod = sys.modules.get(mod_name)
    if mod is not None:
        candidates.append(mod)
    for obj in candidates:
        for attr in ("MAPPING", "mapping", "_mapping", "PATHS", "paths", "_paths"):
            val = getattr(obj, attr, None)
            if isinstance(val, dict):
                for entry in val.values():
                    if isinstance(entry, (list, tuple, set)):
                        for item in entry:
                            if isinstance(item, (str, Path)):
                                paths.append(Path(item))
                    elif isinstance(entry, (str, Path)):
                        paths.append(Path(entry))
    return paths


def _strip_editable_finders(root: Path) -> list[str]:
    """Remove editable sys.meta_path finders whose mapping points outside root."""
    resolved_root = root.resolve()
    removed: list[str] = []
    kept: list[Any] = []
    for finder in list(sys.meta_path):
        cls = finder if isinstance(finder, type) else type(finder)
        cls_name = getattr(cls, "__name__", "")
        mod_name = getattr(cls, "__module__", "")
        is_editable = (
            "editable" in mod_name.lower() or "editable" in cls_name.lower()
        )
        if is_editable:
            mapped_paths = _extract_finder_paths(finder, mod_name)
            points_outside = any(
                not p.resolve().is_relative_to(resolved_root)
                for p in mapped_paths
            )
            if points_outside:
                removed.append(f"{mod_name}.{cls_name}")
                continue
        kept.append(finder)
    sys.meta_path[:] = kept
    return removed


_ensure_root_first_on_sys_path(ROOT)
_REMOVED_EDITABLE_FINDERS = _strip_editable_finders(ROOT)
print(
    "Editable finders removed from sys.meta_path: "
    + (", ".join(_REMOVED_EDITABLE_FINDERS) if _REMOVED_EDITABLE_FINDERS else "none")
)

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
_RE_SNAP_HASH = re.compile(
    r"(Snapshot(?:\s+Hash)?[:\s]+)[0-9a-f]{7,64}", re.IGNORECASE
)


def _discover_first_party_names(root: Path) -> set[str]:
    resolved_root = root.resolve()
    names: set[str] = set()
    for entry in resolved_root.iterdir():
        if entry.name.startswith(".") or entry.name == "__pycache__":
            continue
        if entry.is_dir() and (entry / "__init__.py").is_file():
            names.add(entry.name)
        elif entry.is_file() and entry.suffix == ".py":
            names.add(entry.stem)
    return names


def assert_import_isolation(root: Path) -> list[str]:
    """Return one message per loaded first-party module resolving outside root."""
    resolved_root = root.resolve()
    first_party = _discover_first_party_names(resolved_root)
    offenders: list[str] = []
    for mod_name, mod in list(sys.modules.items()):
        if mod is None:
            continue
        top_level = mod_name.split(".", 1)[0]
        if top_level not in first_party:
            continue
        mod_file = getattr(mod, "__file__", None)
        if mod_file is None:
            continue
        resolved_file = Path(mod_file).resolve()
        if not resolved_file.is_relative_to(resolved_root):
            offenders.append(
                f"{mod_name}: {resolved_file} is outside {resolved_root}"
            )
            continue
        mod_path = getattr(mod, "__path__", None)
        if mod_path is not None:
            for p_entry in mod_path:
                resolved_p = Path(p_entry).resolve()
                if not resolved_p.is_relative_to(resolved_root):
                    offenders.append(
                        f"{mod_name}: __path__ entry {resolved_p} is outside {resolved_root}"
                    )
                    break
    return offenders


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
    extractor: str = "auto",
) -> tuple[list[str], str]:
    """Generate report against a temp copy of db_path and return (normalized pages, extractor used)."""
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
        use_plumber = extractor == "pdfplumber"
        if extractor == "auto":
            try:
                import pdfplumber  # type: ignore[import-not-found] # noqa: F401

                use_plumber = True
            except ModuleNotFoundError:
                use_plumber = False

        if use_plumber:
            import pdfplumber  # type: ignore[import-not-found]

            with pdfplumber.open(str(out_pdf)) as pdf:
                return [
                    normalize_page_text(p.extract_text() or "") for p in pdf.pages
                ], "pdfplumber"

        from pypdf import PdfReader

        reader = PdfReader(str(out_pdf))
        return [
            normalize_page_text(p.extract_text() or "") for p in reader.pages
        ], "pypdf"


def _run_model_validator_warnings(db_path: Path, report_type: str) -> list[str]:
    from analysis.report_model.assemble import assemble_report_model
    from analysis.report_model.validators import validate_report_model
    from interface import open_services

    ctx = open_services(str(db_path))
    try:
        model = assemble_report_model(ctx, report_type=report_type)
    finally:
        ctx.close()
    violations = validate_report_model(model)
    return [f"WARNING [{v.code}] {v.location}: {v.message}" for v in violations]


def compare_against_baseline(
    pages: list[str],
    extractor_used: str,
    baseline_path: Path,
) -> tuple[int, list[str]]:
    """Compare extracted pages against baseline, refusing cross-extractor comparison."""
    if not baseline_path.is_file():
        return 1, [
            f"ERROR: Baseline not found: {baseline_path}. Run with --update-baseline first."
        ]

    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    base_extractor = baseline.get("extractor")
    if base_extractor != extractor_used:
        return 3, [
            f"ERROR: Extractor mismatch: baseline uses {base_extractor!r} "
            f"but current run used {extractor_used!r}. Refusing cross-extractor comparison."
        ]

    base_pages: list[str] = baseline["pages"]
    if pages == base_pages:
        return 0, [
            f"PARITY PASS: {len(pages)} pages match {baseline_path} (extractor={extractor_used})"
        ]

    msgs = [f"PARITY FAIL: got {len(pages)} pages vs baseline {len(base_pages)} pages"]
    max_p = max(len(pages), len(base_pages))
    for i in range(max_p):
        a = base_pages[i] if i < len(base_pages) else ""
        b = pages[i] if i < len(pages) else ""
        if a != b:
            msgs.extend(
                difflib.unified_diff(
                    a.splitlines(),
                    b.splitlines(),
                    fromfile=f"baseline_p{i + 1}",
                    tofile=f"current_p{i + 1}",
                    lineterm="",
                )
            )
    return 1, msgs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PDF report parity harness.")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB)
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    parser.add_argument("--report-type", default="full")
    parser.add_argument("--include-unreviewed", action="store_true")
    parser.add_argument("--update-baseline", action="store_true")
    parser.add_argument("--check-determinism", action="store_true")
    parser.add_argument(
        "--extractor",
        choices=["auto", "pdfplumber", "pypdf"],
        default="auto",
        help="PDF text extractor to use (default: auto = pdfplumber if installed, else pypdf).",
    )
    parser.add_argument(
        "--skip-model-checks",
        action="store_true",
        help="Skip importing/validating analysis.report_model (for pre-Stage-B trees).",
    )
    parser.add_argument(
        "--no-isolation-check",
        action="store_true",
        help="Disable post-run import isolation check.",
    )
    args = parser.parse_args(argv)

    if args.no_isolation_check:
        print("WARNING: Import isolation check disabled via --no-isolation-check.")

    reviewed_only = not args.include_unreviewed
    pages, extractor_used = extract_normalized_pages(
        args.db_path,
        report_type=args.report_type,
        reviewed_only=reviewed_only,
        extractor=args.extractor,
    )

    if not args.no_isolation_check:
        offenders = assert_import_isolation(ROOT)
        if offenders:
            for msg in offenders:
                print(f"ISOLATION ERROR: {msg}")
            return 4

    if not args.skip_model_checks:
        warns = _run_model_validator_warnings(args.db_path, args.report_type)
        if warns:
            for w in warns:
                print(w)
        else:
            print("Model validation: 0 violation(s)")

    if args.check_determinism:
        pages_2, _ = extract_normalized_pages(
            args.db_path,
            report_type=args.report_type,
            reviewed_only=reviewed_only,
            extractor=args.extractor,
        )
        if not args.no_isolation_check:
            offenders = assert_import_isolation(ROOT)
            if offenders:
                for msg in offenders:
                    print(f"ISOLATION ERROR: {msg}")
                return 4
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
        "extractor": extractor_used,
        "root": str(ROOT.resolve()),
        "isolation_checked": not args.no_isolation_check,
        "page_count": len(pages),
        "pages": pages,
    }

    if args.update_baseline:
        args.baseline.parent.mkdir(parents=True, exist_ok=True)
        args.baseline.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(
            f"Baseline written: {args.baseline} ({len(pages)} pages, extractor={extractor_used})"
        )
        return 0

    code, msgs = compare_against_baseline(pages, extractor_used, args.baseline)
    for m in msgs:
        print(m)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
