"""Main ProjectInspector — thin orchestrator."""

from __future__ import annotations

import json
import tokenize
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from . import analysis
from .constants import MAX_SOURCE_SIZE, VERSION
from .deps import (
    analyze_dependencies,
    detect_cycles,
    path_to_module,
)
from .reports import (
    write_ai_context,
    write_inventory_json,
    write_project_status,
    write_state_json,
)
from .scan import scan_filesystem


class ProjectInspector:
    """
    Lightweight, universal Python project inspector.

    Produces AI-oriented context without importing or executing
    any project code.
    """

    def __init__(
        self,
        root: Path,
        output: Path | None = None,
        include_hidden: bool = False,
        write_full_json: bool = False,
    ) -> None:
        self.root = root.resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError("Project root must be a directory.")

        self.output = output.resolve() if output is not None else self.root / ".pyactx"
        if self.output == self.root:
            raise ValueError("Output directory cannot equal project root.")

        self.include_hidden = include_hidden
        self.write_full_json = write_full_json
        self.previous_path = self.output / "PROJECT_STATE.json"
        self.previous = self._load_previous()

        self.inventory: dict[str, Any] = {
            "metadata": {
                "tool": "pyactx",
                "version": VERSION,
                "generated_at": datetime.now().astimezone().isoformat(),
                "project_root": str(self.root),
            },
            "statistics": {},
            "directories": [],
            "files": [],
            "python_modules": [],
            "dependencies": [],
            "circular_dependencies": [],
            "changes": {},
            "issues": [],
            "implementation": {},
        }
        self.module_paths: dict[str, str] = {}

    def _load_previous(self) -> dict[str, Any]:
        try:
            if not self.previous_path.is_file():
                return {}
            data = json.loads(self.previous_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def add_issue(self, category: str, path: str, message: str) -> None:
        self.inventory["issues"].append(
            {
                "category": category,
                "path": path,
                "message": message,
            }
        )

    # ------------------------------------------------------------------
    def run(self) -> None:
        print(f"pyactx {VERSION}")
        print(f"Root:   {self.root}")
        print(f"Output: {self.output}")
        print()

        print("[1/6] Scanning filesystem...")
        files, directories = scan_filesystem(
            self.root,
            self.output,
            self.include_hidden,
            add_issue=self.add_issue,
        )
        self.inventory["files"] = files
        self.inventory["directories"] = directories

        print("[2/6] Analyzing Python modules...")
        self._analyze_python()

        print("[3/6] Building dependency graph...")
        self._analyze_deps()

        print("[4/6] Detecting changes...")
        self._analyze_changes()

        print("[5/6] Computing statistics...")
        self._compute_stats()

        print("[6/6] Writing reports...")
        self.output.mkdir(parents=True, exist_ok=True)

        write_ai_context(self.inventory, self.output)
        write_project_status(self.inventory, self.output)
        write_state_json(self.inventory, self.output)

        if self.write_full_json:
            write_inventory_json(self.inventory, self.output)

        self._print_summary()

    # ------------------------------------------------------------------
    def _analyze_python(self) -> None:
        py_files = [
            self.root / f["path"]
            for f in self.inventory["files"]
            if f["extension"] == ".py"
        ]

        for path in py_files:
            rel = path.relative_to(self.root).as_posix()
            self.module_paths[path_to_module(rel)] = rel

        for path in py_files:
            rel = path.relative_to(self.root).as_posix()
            mod_name = path_to_module(rel)

            try:
                if path.stat().st_size > MAX_SOURCE_SIZE:
                    self.add_issue(
                        "size_limit",
                        rel,
                        "File exceeds analysis size limit.",
                    )
                    self._update_file_status(
                        rel,
                        "UNKNOWN",
                        "File exceeds analysis size limit.",
                        "NONE",
                    )
                    continue

                with tokenize.open(path) as fh:
                    source = fh.read()

                if not source.strip():
                    module = analysis.empty_module(rel, mod_name)
                else:
                    tree = ast_parse(source, rel)
                    module = analysis.analyze_module(
                        tree,
                        source,
                        rel,
                        mod_name,
                    )

                self.inventory["python_modules"].append(module)
                self._update_file_status(
                    rel,
                    module["implementation_status"],
                    module["classification_reason"],
                    module["confidence"],
                )

            except SyntaxError as exc:
                reason = f"Syntax error line {exc.lineno}: {exc.msg}"
                self.add_issue("syntax_error", rel, reason)
                self._update_file_status(rel, "INVALID", reason, "HIGH")
            except Exception as exc:
                self.add_issue("source_error", rel, str(exc))
                self._update_file_status(
                    rel,
                    "UNKNOWN",
                    f"Read failed: {exc}",
                    "NONE",
                )

        self.inventory["python_modules"].sort(key=lambda m: m["path"])

    def _update_file_status(
        self,
        path: str,
        status: str,
        reason: str,
        confidence: str,
    ) -> None:
        for item in self.inventory["files"]:
            if item["path"] == path:
                item["implementation_status"] = status
                item["classification_reason"] = reason
                item["confidence"] = confidence
                item["is_empty"] = status == "EMPTY"
                item["is_placeholder"] = status in {"EMPTY", "SCAFFOLD"}
                return

    def _analyze_deps(self) -> None:
        deps = analyze_dependencies(
            self.inventory["python_modules"],
            self.module_paths,
        )
        self.inventory["dependencies"] = deps

        all_paths = [m["path"] for m in self.inventory["python_modules"]]
        self.inventory["circular_dependencies"] = detect_cycles(
            deps,
            all_paths,
        )

    def _analyze_changes(self) -> None:
        prev_files = {
            item["path"]: item
            for item in self.previous.get("files", [])
            if isinstance(item, dict) and "path" in item
        }
        curr = {f["path"]: f for f in self.inventory["files"]}

        added, modified, unchanged, unverified = [], [], [], []

        for path, cur in curr.items():
            old = prev_files.get(path)
            if old is None:
                added.append(path)
            elif cur.get("sha256") is None or old.get("sha256") is None:
                unverified.append(path)
            elif old.get("sha256") != cur.get("sha256"):
                modified.append(path)
            else:
                unchanged.append(path)

        removed = sorted(set(prev_files) - set(curr))

        self.inventory["changes"] = {
            "added": sorted(added),
            "modified": sorted(modified),
            "removed": removed,
            "unverified": sorted(unverified),
            "added_count": len(added),
            "modified_count": len(modified),
            "removed_count": len(removed),
            "unverified_count": len(unverified),
            "unchanged_count": len(unchanged),
        }

    def _compute_stats(self) -> None:
        modules = self.inventory["python_modules"]
        files = self.inventory["files"]
        py_files = [f for f in files if f["extension"] == ".py"]

        statuses = Counter(f["implementation_status"] for f in py_files)
        total_py = len(py_files)
        implemented = statuses["IMPLEMENTED"] + statuses["PARTIAL"]
        ratio = round(implemented / total_py * 100, 2) if total_py else 0.0

        self.inventory["implementation"] = {
            "python_files": total_py,
            "empty_python_files": statuses["EMPTY"],
            "scaffold_files": statuses["SCAFFOLD"],
            "documented_files": statuses["DOCUMENTED"],
            "partial_files": statuses["PARTIAL"],
            "implemented_files": statuses["IMPLEMENTED"],
            "invalid_files": statuses["INVALID"],
            "unknown_files": statuses["UNKNOWN"],
            "python_implementation_ratio_percent": ratio,
        }

        self.inventory["statistics"] = {
            "file_count": len(files),
            "directory_count": len(self.inventory["directories"]),
            "python_file_count": len(modules),
            "class_count": sum(m["class_count"] for m in modules),
            "function_count": sum(m["function_count"] for m in modules),
            "method_count": sum(m["method_count"] for m in modules),
            "stub_function_count": sum(m["stub_function_count"] for m in modules),
            "total_function_definitions": sum(
                m["total_function_definitions"] for m in modules
            ),
            "dependency_count": len(self.inventory["dependencies"]),
            "circular_dependency_count": len(self.inventory["circular_dependencies"]),
            "todo_marker_count": sum(len(m["todo_markers"]) for m in modules),
        }

    def _print_summary(self) -> None:
        s = self.inventory["statistics"]
        i = self.inventory["implementation"]
        c = self.inventory["changes"]

        print()
        print("=" * 50)
        print("Done")
        print("=" * 50)

        print(f"Python modules:     {s['python_file_count']}")
        print(f"Classes:            {s['class_count']}")
        print(f"Functions/methods:  {s['total_function_definitions']}")
        print(f"Stubs:              {s['stub_function_count']}")
        print(f"Dependencies:       {s['dependency_count']}")
        print(f"Cycles:             {s['circular_dependency_count']}")

        print()
        print(f"Implemented:        {i['implemented_files']}")
        print(f"Partial:             {i['partial_files']}")
        print(f"Scaffold:            {i['scaffold_files']}")
        print(f"Documented:          {i['documented_files']}")
        print(f"Ratio:               {i['python_implementation_ratio_percent']}%")

        print()
        print(
            f"Added: {c['added_count']}  "
            f"Modified: {c['modified_count']}  "
            f"Removed: {c['removed_count']}"
        )

        print()
        print(f"Reports written to: {self.output}")
        print("  -> AI_CONTEXT.md")
        print("  -> PROJECT_STATUS.md")
        print("  -> PROJECT_STATE.json")

        if self.write_full_json:
            print("  -> PROJECT_INVENTORY.json")

        print()


def ast_parse(source: str, filename: str):
    import ast

    return ast.parse(source, filename=filename, type_comments=True)
