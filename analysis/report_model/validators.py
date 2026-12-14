"""Model-level layout and consistency validators (report-only in Stage B)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from analysis.report_model.models import ReportModel, Section


@dataclass(frozen=True)
class ValidationViolation:
    code: str
    location: str
    message: str


def _iter_all_sections(model: ReportModel) -> list[Section]:
    return [*model.sections, *model.appendices]


def validate_report_model(model: ReportModel) -> list[ValidationViolation]:
    """Validate structural, statistical, and layout invariants on a built ReportModel."""
    violations: list[ValidationViolation] = []

    # 1. Central figure numbering: sequential 1..N across non-suppressed figures
    fig_numbers: list[tuple[str, int]] = []
    for sec in _iter_all_sections(model):
        for fig in sec.figures:
            if not fig.suppressed:
                if fig.number is None:
                    violations.append(
                        ValidationViolation(
                            "missing_figure_number",
                            f"{sec.id}:{fig.title}",
                            "Non-suppressed figure has no assigned number.",
                        )
                    )
                else:
                    fig_numbers.append((f"{sec.id}:{fig.title}", fig.number))
            # 2. n present on figures
            if fig.n < 0:
                violations.append(
                    ValidationViolation(
                        "invalid_figure_n",
                        f"{sec.id}:{fig.title}",
                        f"Figure has negative n={fig.n}.",
                    )
                )

    expected_nums = list(range(1, len(fig_numbers) + 1))
    actual_nums = [num for _, num in fig_numbers]
    if actual_nums != expected_nums:
        violations.append(
            ValidationViolation(
                "non_sequential_figure_numbers",
                "report",
                f"Expected sequential figure numbers {expected_nums}, got {actual_nums}.",
            )
        )

    # 3 & 4. Tables: n present, rows <= max_rows, identical-except-key-column rows
    for sec in _iter_all_sections(model):
        is_appendix = sec in model.appendices
        for tbl in sec.tables:
            loc = f"{sec.id}:{tbl.title}"
            if tbl.n < 0:
                violations.append(
                    ValidationViolation(
                        "invalid_table_n", loc, f"Table has negative n={tbl.n}."
                    )
                )
            rows = tbl.rows or tbl.display_rows
            if not is_appendix and len(rows) > tbl.max_rows:
                violations.append(
                    ValidationViolation(
                        "table_exceeds_max_rows",
                        loc,
                        f"Body table has {len(rows)} rows (> max_rows={tbl.max_rows}).",
                    )
                )
            if len(rows) >= 2 and len(rows[0]) >= 2:
                tail_groups: dict[tuple[Any, ...], int] = {}
                for r in rows:
                    tail = tuple(str(c) for c in r[1:])
                    tail_groups[tail] = tail_groups.get(tail, 0) + 1
                dup_count = sum(1 for cnt in tail_groups.values() if cnt > 1)
                if dup_count > 0:
                    violations.append(
                        ValidationViolation(
                            "identical_non_key_rows",
                            loc,
                            f"Table has {dup_count} group(s) of rows identical except the key column.",
                        )
                    )

        # 7. Empty section with content (or vice versa)
        has_content = bool(
            sec.kpis
            or any(bool(t.rows or t.display_rows) for t in sec.tables)
            or any(not f.suppressed for f in sec.figures)
            or sec.cards
        )
        if sec.is_empty and has_content:
            violations.append(
                ValidationViolation(
                    "empty_section_with_content",
                    sec.id,
                    "Section is marked is_empty=True despite having content.",
                )
            )

    # 5. Same named quantity with different values across KPIs
    seen_kpis: dict[str, tuple[str, Any]] = {}
    all_kpis = list(model.kpis) + [k for s in _iter_all_sections(model) for k in s.kpis]
    for k in all_kpis:
        val_sig = (k.value, k.display)
        if k.id in seen_kpis and seen_kpis[k.id][1] != val_sig:
            violations.append(
                ValidationViolation(
                    "conflicting_kpi_value",
                    k.id,
                    f"KPI '{k.id}' has conflicting values: {seen_kpis[k.id][1]} vs {val_sig}.",
                )
            )
        else:
            seen_kpis[k.id] = (k.label, val_sig)

    # 6. CI bounds: ci_lo <= estimate <= ci_hi
    for f in model.findings:
        if (
            f.ci_lo is not None
            and f.ci_hi is not None
            and isinstance(f.value, (int, float))
        ):
            if not (f.ci_lo <= float(f.value) <= f.ci_hi):
                violations.append(
                    ValidationViolation(
                        "ci_bounds_invalid",
                        f"finding:{f.id}",
                        f"Estimate {f.value} outside CI [{f.ci_lo}, {f.ci_hi}].",
                    )
                )

    return violations
