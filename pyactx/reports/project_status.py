"""Implementation status and architectural risk report."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

from .base import write_text


def write_project_status(
    inventory: dict[str, Any],
    output_dir: Path,
    filename: str = "PROJECT_STATUS.md",
) -> Path:
    stats = inventory.get("statistics", {})
    impl = inventory.get("implementation", {})
    changes = inventory.get("changes", {})
    modules = inventory.get("python_modules", [])
    dependencies = inventory.get("dependencies", [])
    cycles = inventory.get("circular_dependencies", [])

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for module in modules:
        grouped[module.get("implementation_status", "UNKNOWN")].append(module)

    status_order = [
        "PARTIAL",
        "SCAFFOLD",
        "DOCUMENTED",
        "EMPTY",
        "INVALID",
        "UNKNOWN",
        "IMPLEMENTED",
    ]

    lines = [
        "# Project Status",
        "",
        f"Generated: {inventory.get('metadata', {}).get('generated_at', '')}",
        "",
        "## Overview",
        "",
        f"- Python modules: {stats.get('python_file_count', 0)}",
        f"- Implemented: {impl.get('implemented_files', 0)}",
        f"- Partial: {impl.get('partial_files', 0)}",
        f"- Scaffold: {impl.get('scaffold_files', 0)}",
        f"- Documented only: {impl.get('documented_files', 0)}",
        f"- Empty: {impl.get('empty_python_files', 0)}",
        f"- Invalid: {impl.get('invalid_files', 0)}",
        f"- Unknown: {impl.get('unknown_files', 0)}",
        f"- Implementation ratio: "
        f"{impl.get('python_implementation_ratio_percent', 0)}%",
        "",
        "> These classifications are based on static structure. "
        "They do not establish correctness or test coverage.",
        "",
        "## Implementation Status by Module",
        "",
    ]

    for status in status_order:
        entries = sorted(
            grouped.get(status, []),
            key=lambda module: module.get("path", ""),
        )

        if not entries:
            continue

        lines.extend(
            [
                f"### {status} ({len(entries)})",
                "",
            ]
        )

        for module in entries:
            path = module.get("path", "")
            reason = module.get("classification_reason", "")
            confidence = module.get("confidence", "")

            lines.append(f"- `{path}`")

            if reason:
                lines.append(f"  - Reason: {reason}")

            if confidence:
                lines.append(f"  - Confidence: {confidence}")

        lines.append("")

    # Incomplete classes and methods.
    lines.extend(
        [
            "## Incomplete Classes and Methods",
            "",
        ]
    )

    incomplete_found = False

    for module in sorted(modules, key=lambda m: m.get("path", "")):
        incomplete_classes = [
            cls
            for cls in module.get("classes", [])
            if cls.get("completeness") in {"PARTIAL", "SCAFFOLD"}
        ]

        if not incomplete_classes:
            continue

        incomplete_found = True

        lines.extend(
            [
                f"### `{module.get('path', '')}`",
                "",
            ]
        )

        for cls in incomplete_classes:
            lines.append(
                f"- **{cls.get('name', 'Unknown')}** — "
                f"{cls.get('completeness', 'UNKNOWN')}"
            )

            for method in cls.get("methods", []):
                method_status = method.get("status", "IMPLEMENTED")

                if method_status != "IMPLEMENTED":
                    signature = method.get("signature", "")
                    lines.append(
                        f"  - `{method.get('name', '')}{signature}` "
                        f"— {method_status}"
                    )

        lines.append("")

    if not incomplete_found:
        lines.extend(
            [
                "No incomplete classes detected.",
                "",
            ]
        )

    # Placeholder and TODO markers.
    lines.extend(
        [
            "## TODO and Placeholder Markers",
            "",
        ]
    )

    markers_found = False

    for module in sorted(modules, key=lambda m: m.get("path", "")):
        markers = module.get("todo_markers", [])

        if not markers:
            continue

        markers_found = True
        lines.append(f"### `{module.get('path', '')}`")
        lines.append("")

        for marker in markers:
            if isinstance(marker, dict):
                description = marker.get("text", marker.get("marker", str(marker)))
                line_number = marker.get("line")

                if line_number is not None:
                    lines.append(f"- Line {line_number}: {description}")
                else:
                    lines.append(f"- {description}")
            else:
                lines.append(f"- {marker}")

        lines.append("")

    if not markers_found:
        lines.extend(
            [
                "No TODO or placeholder markers detected.",
                "",
            ]
        )

    # Dependencies.
    lines.extend(
        [
            "## Dependency Overview",
            "",
            f"- Internal dependencies: {len(dependencies)}",
            f"- Circular dependencies: {len(cycles)}",
            "",
        ]
    )

    if cycles:
        lines.append("### Circular Dependencies")
        lines.append("")

        for cycle in cycles:
            modules_in_cycle = cycle.get("modules", [])
            lines.append(f"- {' → '.join(modules_in_cycle)}")

        lines.append("")

    else:
        lines.extend(
            [
                "No circular dependencies detected.",
                "",
            ]
        )

    # Issues detected during analysis.
    issues = inventory.get("issues", [])

    lines.extend(
        [
            "## Analysis Issues",
            "",
            f"Total issues: {len(issues)}",
            "",
        ]
    )

    if issues:
        for issue in issues:
            lines.append(
                f"- **{issue.get('category', 'unknown')}** "
                f"`{issue.get('path', '')}`: "
                f"{issue.get('message', '')}"
            )
    else:
        lines.append("No analysis issues detected.")

    lines.append("")

    # Changes.
    lines.extend(
        [
            "## Recent Changes",
            "",
            f"- Added: {changes.get('added_count', 0)}",
            f"- Modified: {changes.get('modified_count', 0)}",
            f"- Removed: {changes.get('removed_count', 0)}",
            f"- Unverified: {changes.get('unverified_count', 0)}",
            "",
        ]
    )

    for category in ("added", "modified", "removed"):
        paths = changes.get(category, [])

        if not paths:
            continue

        lines.append(f"### {category.capitalize()} Files")
        lines.append("")

        for path in paths:
            lines.append(f"- `{path}`")

        lines.append("")

    lines.extend(
        [
            "## Interpretation",
            "",
            "- IMPLEMENTED means executable implementation structures "
            "were detected; it does not mean functionality is verified.",
            "- PARTIAL indicates a mixture of implementation and "
            "placeholder structures.",
            "- SCAFFOLD indicates structural declarations without "
            "substantial implementation.",
            "- DOCUMENTED indicates documentation without detected " "implementation.",
            "- EMPTY indicates an empty source file.",
            "- INVALID indicates a syntax error.",
            "- UNKNOWN indicates that classification was not possible.",
            "",
        ]
    )

    path = output_dir / filename
    write_text(path, "\n".join(lines))
    return path
