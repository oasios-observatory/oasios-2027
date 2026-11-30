"""JSON inventory and short human summary."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..constants import VERSION
from .base import write_json, write_text


def write_inventory_json(inventory: dict[str, Any], output_dir: Path) -> Path:
    """Full detailed inventory — can be large. Only write when requested."""
    path = output_dir / "PROJECT_INVENTORY.json"
    write_json(path, inventory)
    return path


def write_state_json(inventory: dict[str, Any], output_dir: Path) -> Path:
    """
    Compact state for change detection.
    Only paths, hashes, and status — stays small.
    """
    files = [
        {
            "path": f["path"],
            "sha256": f.get("sha256"),
            "implementation_status": f.get("implementation_status"),
            "size_bytes": f.get("size_bytes"),
        }
        for f in inventory.get("files", [])
    ]
    data = {
        "metadata": inventory.get("metadata", {}),
        "files": files,
        "statistics": inventory.get("statistics", {}),
        "implementation": inventory.get("implementation", {}),
    }
    path = output_dir / "PROJECT_STATE.json"
    write_json(path, data)
    return path


def write_summary(inventory: dict[str, Any], output_dir: Path) -> Path:
    stats = inventory.get("statistics", {})
    impl = inventory.get("implementation", {})
    changes = inventory.get("changes", {})

    lines = [
        f"# pyactx Summary (v{VERSION})",
        "",
        f"Generated: {inventory['metadata']['generated_at']}",
        "",
        "## Codebase",
        f"- Files: {stats.get('file_count', 0)}",
        f"- Python modules: {stats.get('python_file_count', 0)}",
        f"- Classes: {stats.get('class_count', 0)}",
        f"- Functions + methods: {stats.get('total_function_definitions', 0)}",
        f"- Stubs: {stats.get('stub_function_count', 0)}",
        f"- Dependencies: {stats.get('dependency_count', 0)}",
        f"- Cycles: {stats.get('circular_dependency_count', 0)}",
        "",
        "## Implementation",
        f"- Implemented: {impl.get('implemented_files', 0)}",
        f"- Partial: {impl.get('partial_files', 0)}",
        f"- Scaffold: {impl.get('scaffold_files', 0)}",
        f"- Empty: {impl.get('empty_python_files', 0)}",
        f"- Ratio: {impl.get('python_implementation_ratio_percent', 0)}%",
        "",
        "## Changes",
        f"- Added: {changes.get('added_count', 0)}",
        f"- Modified: {changes.get('modified_count', 0)}",
        f"- Removed: {changes.get('removed_count', 0)}",
        "",
        "Primary AI context: AI_CONTEXT.md",
    ]

    path = output_dir / "SUMMARY.md"
    write_text(path, "\n".join(lines))
    return path
