"""
OASIOS PROJECT INSPECTOR
Version: 0.8.1

Purpose:
    Inspect the OASIOS project filesystem and Python source code.
    Generate architectural documentation and AI-readable context.

Features:
    - Filesystem inventory
    - Empty-file and placeholder detection
    - Python AST analysis
    - Class, method and function extraction
    - Nested definition extraction
    - Improved stub detection
    - Function and method statistics
    - Import and dependency analysis
    - Circular dependency detection
    - Package detection
    - Test inventory
    - TODO/FIXME detection
    - JSON and TOML validation
    - Documentation reference audit
    - Implementation classification
    - Classification explanations and confidence
    - Cyclomatic complexity metrics
    - Change detection
    - Component registry
    - Architecture documentation
    - Subsystem context generation
    - AI_CONTEXT.md generation
    - Development snapshot
    - Structured inspection diagnostics

Safety:
    - Does not import project modules.
    - Does not execute project code.
    - Does not modify project source files.
    - Does not follow symbolic links outside the project.
    - Generates reports separately from source files.

Python: 3.10+
Dependencies: Python standard library.
Optional: tomli for TOML validation on Python 3.10.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import sys
import tokenize

from collections import Counter, defaultdict
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, TypedDict


VERSION = "0.8.1"

MAX_SOURCE_SIZE = 2 * 1024 * 1024
MAX_HASH_SIZE = 100 * 1024 * 1024
MAX_CONTEXT_MODULES = 250

PROJECT_DOCUMENTS = (
    "OASIOS_PROJECT_CONTEXT.md",
    "OASIOS_PROJECT_STRUCTURE.md",
    "OASIOS_IMPLEMENTATION_STATUS.md",
)

SOURCE_EXTENSIONS = {
    ".py", ".json", ".sql", ".md", ".txt",
    ".toml", ".yaml", ".yml", ".ini", ".cfg",
}

EXCLUDED_DIRECTORIES = {
    ".git", ".idea", ".vscode", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".venv", "venv", "env", "node_modules",
    "site-packages", "build", "dist", "backups",
}

EXCLUDED_FILES = {
    ".env",
    "oasios.db",
}

PLACEHOLDER_PATTERN = re.compile(
    r"\b(TODO|FIXME|XXX|HACK|IMPLEMENT|NOT IMPLEMENTED|"
    r"PLACEHOLDER|COMING SOON)\b",
    re.IGNORECASE,
)

TEST_FILE_PATTERN = re.compile(
    r"(^test_.*\.py$|.*_test\.py$)"
)


class ImportRecord(TypedDict, total=False):
    module: str
    type: str
    line: int
    level: int
    names: list[str]
    scope: str


class IssueRecord(TypedDict):
    category: str
    path: str
    message: str


TomlParser = Callable[[str], Any]


# =============================================================
# AST HELPERS
# =============================================================

def expression_name(node: ast.AST) -> str:
    """Return a readable AST expression."""

    try:
        return ast.unparse(node)
    except (AttributeError, TypeError, ValueError):
        return type(node).__name__


def is_docstring_statement(node: ast.stmt) -> bool:
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


def definition_nodes(node: ast.AST) -> bool:
    return isinstance(
        node,
        (
            ast.FunctionDef,
            ast.AsyncFunctionDef,
            ast.ClassDef,
        ),
    )


# =============================================================
# COMPLEXITY ANALYSIS
# =============================================================

class ComplexityVisitor(ast.NodeVisitor):
    """
    Approximate cyclomatic complexity.

    Nested definitions are inspected independently and are
    excluded from the complexity of their enclosing definition.
    """

    def __init__(self) -> None:
        self.complexity = 1

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        for statement in node.body:
            self.visit(statement)

    def visit_AsyncFunctionDef(
        self,
        node: ast.AsyncFunctionDef,
    ) -> None:
        for statement in node.body:
            self.visit(statement)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        for statement in node.body:
            self.visit(statement)

    def visit_If(self, node: ast.If) -> None:
        self.complexity += 1
        self.generic_visit(node)

    def visit_For(self, node: ast.For) -> None:
        self.complexity += 1
        self.generic_visit(node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        self.complexity += 1
        self.generic_visit(node)

    def visit_While(self, node: ast.While) -> None:
        self.complexity += 1
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        self.complexity += 1
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        self.complexity += len(node.values) - 1
        self.generic_visit(node)

    def visit_IfExp(self, node: ast.IfExp) -> None:
        self.complexity += 1
        self.generic_visit(node)

    def visit_Match(self, node: ast.Match) -> None:
        self.complexity += sum(
            1 for case in node.cases
            if not isinstance(case.pattern, ast.MatchAs)
            or case.pattern.pattern is not None
        )
        self.generic_visit(node)

    def visit_comprehension(self, node: ast.comprehension) -> None:
        self.complexity += 1 if node.ifs else 0
        self.generic_visit(node)


def calculate_complexity(node: ast.AST) -> int:
    visitor = ComplexityVisitor()
    visitor.visit(node)
    return visitor.complexity


# =============================================================
# STUB DETECTION
# =============================================================

def is_stub_function(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> bool:
    """Detect functions containing only unimplemented statements."""

    body = list(node.body)

    if body and is_docstring_statement(body[0]):
        body.pop(0)

    if not body:
        return True

    for statement in body:

        if isinstance(statement, (ast.Pass,)):
            continue

        if (
            isinstance(statement, ast.Expr)
            and isinstance(statement.value, ast.Constant)
            and statement.value.value is Ellipsis
        ):
            continue

        if isinstance(statement, ast.Raise):

            exception = statement.exc

            if isinstance(exception, ast.Call):
                exception = exception.func

            if isinstance(exception, ast.Name):
                if exception.id == "NotImplementedError":
                    continue

            if isinstance(exception, ast.Attribute):
                if exception.attr == "NotImplementedError":
                    continue

        return False

    return True


# =============================================================
# FUNCTION INVENTORY
# =============================================================

class FunctionInventoryVisitor(ast.NodeVisitor):

    def __init__(self) -> None:
        self.total = 0
        self.stubs = 0
        self.top_level_functions = 0
        self.methods = 0
        self.nested_functions = 0

        self._class_depth = 0
        self._function_depth = 0

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._class_depth += 1

        for child in node.body:
            self.visit(child)

        self._class_depth -= 1

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.record(node)

    def visit_AsyncFunctionDef(
        self,
        node: ast.AsyncFunctionDef,
    ) -> None:
        self.record(node)

    def record(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
    ) -> None:

        self.total += 1

        if is_stub_function(node):
            self.stubs += 1

        if self._function_depth:
            self.nested_functions += 1

        elif self._class_depth:
            self.methods += 1

        else:
            self.top_level_functions += 1

        self._function_depth += 1

        for child in node.body:
            self.visit(child)

        self._function_depth -= 1


# =============================================================
# CLASS INVENTORY
# =============================================================

class ClassInventoryVisitor(ast.NodeVisitor):

    def __init__(self) -> None:
        self.total = 0
        self.top_level = 0
        self.nested = 0
        self._scope_depth = 0

    def visit_ClassDef(self, node: ast.ClassDef) -> None:

        self.total += 1

        if self._scope_depth:
            self.nested += 1
        else:
            self.top_level += 1

        self._scope_depth += 1

        for child in node.body:
            self.visit(child)

        self._scope_depth -= 1

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._scope_depth += 1

        for child in node.body:
            self.visit(child)

        self._scope_depth -= 1

    def visit_AsyncFunctionDef(
        self,
        node: ast.AsyncFunctionDef,
    ) -> None:
        self._scope_depth += 1

        for child in node.body:
            self.visit(child)

        self._scope_depth -= 1


# =============================================================
# IMPORT EXTRACTION
# =============================================================

class ImportVisitor(ast.NodeVisitor):
    """Extract imports and preserve lexical scope."""

    def __init__(self) -> None:
        self.imports: list[ImportRecord] = []
        self.scope: list[str] = []

    def visit_Import(self, node: ast.Import) -> None:

        for alias in node.names:
            self.imports.append({
                "module": alias.name,
                "type": "import",
                "line": node.lineno,
                "level": 0,
                "names": [alias.name],
                "scope": ".".join(self.scope),
            })

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:

        self.imports.append({
            "module": node.module or "",
            "type": "from_import",
            "line": node.lineno,
            "level": node.level,
            "names": [alias.name for alias in node.names],
            "scope": ".".join(self.scope),
        })

    def visit_ClassDef(self, node: ast.ClassDef) -> None:

        self.visit_definition_expressions(node)

        self.scope.append(node.name)

        for child in node.body:
            self.visit(child)

        self.scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.visit_function(node)

    def visit_AsyncFunctionDef(
        self,
        node: ast.AsyncFunctionDef,
    ) -> None:
        self.visit_function(node)

    def visit_function(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
    ) -> None:

        self.visit_definition_expressions(node)

        self.scope.append(node.name)

        for child in node.body:
            self.visit(child)

        self.scope.pop()

    def visit_definition_expressions(self, node: ast.AST) -> None:
        """Inspect expressions evaluated during definition creation."""

        if isinstance(node, ast.ClassDef):

            for base in node.bases:
                self.visit(base)

            for keyword in node.keywords:
                self.visit(keyword.value)

            for decorator in node.decorator_list:
                self.visit(decorator)

        elif isinstance(
            node,
            (ast.FunctionDef, ast.AsyncFunctionDef),
        ):

            for decorator in node.decorator_list:
                self.visit(decorator)

            args = node.args

            for default in args.defaults:
                self.visit(default)

            for default in args.kw_defaults:
                if default is not None:
                    self.visit(default)

            for annotation in (
                list(args.posonlyargs)
                + list(args.args)
                + list(args.kwonlyargs)
            ):

                if annotation.annotation is not None:
                    self.visit(annotation.annotation)

            if args.vararg and args.vararg.annotation:
                self.visit(args.vararg.annotation)

            if args.kwarg and args.kwarg.annotation:
                self.visit(args.kwarg.annotation)

            if node.returns is not None:
                self.visit(node.returns)


# =============================================================
# NESTED DEFINITIONS
# =============================================================

class DefinitionVisitor(ast.NodeVisitor):

    def __init__(self) -> None:
        self.nested_functions = []
        self.nested_methods = []
        self.nested_classes = []
        self.scope: list[str] = []
        self.class_depth = 0
        self.function_depth = 0

    def visit_ClassDef(self, node: ast.ClassDef) -> None:

        qualified = ".".join(self.scope + [node.name])

        if self.scope:
            self.nested_classes.append({
                "name": node.name,
                "qualified_name": qualified,
                "line": node.lineno,
            })

        self.scope.append(node.name)
        self.class_depth += 1

        for child in node.body:
            self.visit(child)

        self.class_depth -= 1
        self.scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.record_function(node)

    def visit_AsyncFunctionDef(
        self,
        node: ast.AsyncFunctionDef,
    ) -> None:
        self.record_function(node)

    def record_function(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
    ) -> None:

        qualified = ".".join(self.scope + [node.name])

        if self.function_depth:
            self.nested_functions.append({
                "name": node.name,
                "qualified_name": qualified,
                "line": node.lineno,
                "async": isinstance(node, ast.AsyncFunctionDef),
            })

        elif self.class_depth:
            self.nested_methods.append({
                "name": node.name,
                "qualified_name": qualified,
                "line": node.lineno,
                "async": isinstance(node, ast.AsyncFunctionDef),
            })

        self.scope.append(node.name)
        self.function_depth += 1

        for child in node.body:
            self.visit(child)

        self.function_depth -= 1
        self.scope.pop()


# =============================================================
# PROJECT INSPECTOR
# =============================================================

class ProjectInspector:

    def __init__(
        self,
        root: Path,
        output: Path | None = None,
        include_hidden: bool = False,
    ) -> None:

        self.root = root.resolve(strict=True)

        if not self.root.is_dir():
            raise ValueError("Project root must be a directory.")

        self.output = (
            output.resolve()
            if output is not None
            else self.root / "reports"
        )

        if self.output == self.root:
            raise ValueError(
                "Output directory cannot equal project root."
            )

        self.include_hidden = include_hidden

        self.previous_inventory_path = (
            self.output / "PROJECT_INVENTORY.json"
        )

        self.previous_inventory = self.load_previous_inventory()

        self.inventory: dict[str, Any] = {
            "metadata": {
                "tool": "OASIOS Project Inspector",
                "version": VERSION,
                "generated_at": datetime.now().astimezone().isoformat(),
                "project_root": str(self.root),
            },
            "statistics": {},
            "directories": [],
            "files": [],
            "python_modules": [],
            "packages": [],
            "tests": [],
            "dependencies": [],
            "circular_dependencies": [],
            "changes": {},
            "issues": [],
            "implementation": {},
            "documentation_audit": {},
            "classification_diagnostics": {},
        }

        self.python_module_paths: dict[str, str] = {}
        self.package_names: set[str] = set()

    # =====================================================
    # PREVIOUS INVENTORY
    # =====================================================

    def load_previous_inventory(self) -> dict[str, Any]:

        try:

            if not self.previous_inventory_path.is_file():
                return {}

            data = json.loads(
                self.previous_inventory_path.read_text(
                    encoding="utf-8"
                )
            )

            if not isinstance(data, dict):
                return {}

            if not isinstance(data.get("files", []), list):
                return {}

            return data

        except (
            OSError,
            UnicodeError,
            json.JSONDecodeError,
            TypeError,
        ):
            return {}

    # =====================================================
    # ISSUES
    # =====================================================

    def add_issue(
        self,
        category: str,
        path: str,
        message: str,
    ) -> None:

        self.inventory["issues"].append({
            "category": category,
            "path": path,
            "message": message,
        })

    # =====================================================
    # FILESYSTEM
    # =====================================================

    def should_exclude_directory(self, name: str) -> bool:

        if name in EXCLUDED_DIRECTORIES:
            return True

        return (
            not self.include_hidden
            and name.startswith(".")
        )

    def is_inside_output(self, path: Path) -> bool:

        try:
            path.resolve().relative_to(self.output)
            return True
        except ValueError:
            return False

    def is_inside_root(self, path: Path) -> bool:

        try:
            path.resolve().relative_to(self.root)
            return True
        except ValueError:
            return False

    @staticmethod
    def calculate_hash(path: Path) -> str:

        digest = hashlib.sha256()

        with path.open("rb") as file:

            for chunk in iter(
                lambda: file.read(65536),
                b"",
            ):
                digest.update(chunk)

        return digest.hexdigest()

    def scan_filesystem(self) -> None:

        print("[1/10] Scanning project filesystem...")

        for current_root, directories, filenames in os.walk(
            self.root,
            followlinks=False,
        ):

            current_path = Path(current_root)

            filtered = []

            for directory in directories:

                candidate = current_path / directory

                if self.should_exclude_directory(directory):
                    continue

                if candidate.is_symlink():
                    self.add_issue(
                        "symlink_directory",
                        str(candidate),
                        "Symbolic-link directory was not traversed.",
                    )
                    continue

                if self.is_inside_output(candidate):
                    continue

                filtered.append(directory)

            directories[:] = filtered

            relative_directory = current_path.relative_to(
                self.root
            )

            self.inventory["directories"].append(
                relative_directory.as_posix()
            )

            for filename in sorted(filenames):

                if filename in EXCLUDED_FILES:
                    continue

                if (
                    not self.include_hidden
                    and filename.startswith(".")
                ):
                    continue

                file_path = current_path / filename

                if file_path.suffix.lower() not in SOURCE_EXTENSIONS:
                    continue

                relative_path = file_path.relative_to(
                    self.root
                ).as_posix()

                try:

                    if file_path.is_symlink():

                        self.add_issue(
                            "symlink_file",
                            relative_path,
                            "Symbolic-link file was not read.",
                        )
                        continue

                    stat = file_path.stat()

                    record: dict[str, Any] = {
                        "path": relative_path,
                        "name": filename,
                        "extension": file_path.suffix.lower(),
                        "size_bytes": stat.st_size,
                        "modified": datetime.fromtimestamp(
                            stat.st_mtime
                        ).astimezone().isoformat(),
                        "lines": None,
                        "sha256": None,
                        "hash_status": "PENDING",
                        "implementation_status": "UNKNOWN",
                        "classification_reason": "Not yet analyzed.",
                        "confidence": "NONE",
                        "is_empty": stat.st_size == 0,
                        "is_placeholder": False,
                    }

                    if stat.st_size == 0:

                        record.update({
                            "implementation_status": "EMPTY",
                            "classification_reason": "File contains zero bytes.",
                            "confidence": "HIGH",
                            "is_placeholder": True,
                            "hash_status": "EMPTY",
                        })

                    else:

                        if stat.st_size <= MAX_SOURCE_SIZE:

                            try:

                                content = file_path.read_text(
                                    encoding="utf-8"
                                )

                                record["lines"] = len(
                                    content.splitlines()
                                )

                                record["is_placeholder"] = bool(
                                    PLACEHOLDER_PATTERN.search(content)
                                )

                            except (OSError, UnicodeError) as exc:

                                self.add_issue(
                                    "read_error",
                                    relative_path,
                                    str(exc),
                                )

                        if stat.st_size <= MAX_HASH_SIZE:

                            record["sha256"] = self.calculate_hash(
                                file_path
                            )

                            record["hash_status"] = "COMPLETED"

                        else:

                            record["hash_status"] = "SKIPPED_SIZE_LIMIT"

                            self.add_issue(
                                "hash_size_limit",
                                relative_path,
                                "File exceeds maximum hashing size.",
                            )

                    self.inventory["files"].append(record)

                except OSError as exc:

                    self.add_issue(
                        "filesystem",
                        relative_path,
                        str(exc),
                    )

        self.inventory["files"].sort(
            key=lambda item: item["path"]
        )

        self.inventory["directories"].sort()

    # =====================================================
    # MODULE NAMING
    # =====================================================

    @staticmethod
    def path_to_module(path: str) -> str:

        parts = list(Path(path).with_suffix("").parts)

        if parts and parts[-1] == "__init__":
            parts.pop()

        return ".".join(parts)

    # =====================================================
    # FILE STATUS
    # =====================================================

    def update_file_status(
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
                item["is_placeholder"] = status in {
                    "EMPTY", "SCAFFOLD"
                }

                return

    # =====================================================
    # PYTHON ANALYSIS
    # =====================================================

    def analyze_python(self) -> None:

        print("[2/10] Analyzing Python modules...")

        python_files = [
            self.root / item["path"]
            for item in self.inventory["files"]
            if item["extension"] == ".py"
        ]

        for file_path in python_files:

            relative = file_path.relative_to(
                self.root
            ).as_posix()

            module_name = self.path_to_module(relative)

            self.python_module_paths[module_name] = relative

        for file_path in python_files:

            relative = file_path.relative_to(
                self.root
            ).as_posix()

            try:

                if file_path.stat().st_size > MAX_SOURCE_SIZE:

                    self.add_issue(
                        "size_limit",
                        relative,
                        "Python file exceeds analysis size limit.",
                    )

                    self.update_file_status(
                        relative,
                        "UNKNOWN",
                        "File exceeds analysis size limit.",
                        "NONE",
                    )

                    continue

                with tokenize.open(file_path) as source_file:
                    source = source_file.read()

                if not source.strip():

                    module = self.empty_module(relative)

                else:

                    tree = ast.parse(
                        source,
                        filename=relative,
                        type_comments=True,
                    )

                    module = self.analyze_module(
                        tree,
                        source,
                        relative,
                    )

                self.inventory["python_modules"].append(module)

                self.update_file_status(
                    relative,
                    module["implementation_status"],
                    module["classification_reason"],
                    module["confidence"],
                )

            except SyntaxError as exc:

                reason = (
                    f"Python syntax error at line "
                    f"{exc.lineno}: {exc.msg}"
                )

                self.add_issue(
                    "syntax_error",
                    relative,
                    reason,
                )

                self.update_file_status(
                    relative,
                    "INVALID",
                    reason,
                    "HIGH",
                )

            except (OSError, UnicodeError, ValueError) as exc:

                self.add_issue(
                    "source_error",
                    relative,
                    str(exc),
                )

                self.update_file_status(
                    relative,
                    "UNKNOWN",
                    f"Source reading failed: {exc}",
                    "NONE",
                )

        self.inventory["python_modules"].sort(
            key=lambda item: item["path"]
        )

    # =====================================================
    # EMPTY MODULE
    # =====================================================

    def empty_module(self, path: str) -> dict[str, Any]:

        return {
            "path": path,
            "module": self.path_to_module(path),
            "docstring": None,
            "lines": 0,
            "classes": [],
            "functions": [],
            "nested_functions": [],
            "nested_methods": [],
            "nested_classes": [],
            "imports": [],
            "test_functions": [],
            "todo_markers": [],
            "constants": [],
            "class_count": 0,
            "total_class_definitions": 0,
            "nested_class_count": 0,
            "function_count": 0,
            "method_count": 0,
            "nested_function_count": 0,
            "stub_function_count": 0,
            "total_function_definitions": 0,
            "complexity": 0,
            "summary": "Empty architectural placeholder.",
            "implementation_status": "EMPTY",
            "classification_reason": "File contains zero bytes.",
            "confidence": "HIGH",
        }

    # =====================================================
    # MODULE ANALYSIS
    # =====================================================

    def analyze_module(
        self,
        tree: ast.Module,
        source: str,
        relative_path: str,
    ) -> dict[str, Any]:

        classes = [
            self.describe_class(node)
            for node in tree.body
            if isinstance(node, ast.ClassDef)
        ]

        functions = [
            self.describe_function(node)
            for node in tree.body
            if isinstance(
                node,
                (ast.FunctionDef, ast.AsyncFunctionDef),
            )
        ]

        import_visitor = ImportVisitor()
        import_visitor.visit(tree)

        definitions = DefinitionVisitor()
        definitions.visit(tree)

        function_visitor = FunctionInventoryVisitor()
        function_visitor.visit(tree)

        class_visitor = ClassInventoryVisitor()
        class_visitor.visit(tree)

        markers = self.find_markers(source)

        test_functions = [
            function for function in functions
            if function["name"].startswith("test_")
        ]

        constants = self.extract_constants(tree)

        status, reason, confidence = self.classify_python(
            tree,
            source,
            function_visitor,
            markers,
        )

        docstring = ast.get_docstring(tree)

        summary = self.create_module_summary(
            docstring,
            classes,
            functions,
            import_visitor.imports,
            status,
        )

        return {
            "path": relative_path,
            "module": self.path_to_module(relative_path),
            "docstring": docstring,
            "lines": len(source.splitlines()),
            "classes": classes,
            "functions": functions,
            "nested_functions": definitions.nested_functions,
            "nested_methods": definitions.nested_methods,
            "nested_classes": definitions.nested_classes,
            "imports": import_visitor.imports,
            "test_functions": test_functions,
            "todo_markers": markers,
            "constants": constants,
            "class_count": class_visitor.top_level,
            "total_class_definitions": class_visitor.total,
            "nested_class_count": class_visitor.nested,
            "function_count": function_visitor.top_level_functions,
            "method_count": function_visitor.methods,
            "nested_function_count": function_visitor.nested_functions,
            "stub_function_count": function_visitor.stubs,
            "total_function_definitions": function_visitor.total,
            "complexity": calculate_complexity(tree),
            "summary": summary,
            "implementation_status": status,
            "classification_reason": reason,
            "confidence": confidence,
        }

    # =====================================================
    # CONSTANT EXTRACTION
    # =====================================================

    @staticmethod
    def extract_constants(tree: ast.Module) -> list[str]:

        constants = []

        for node in tree.body:

            if isinstance(node, ast.Assign):

                for target in node.targets:

                    if isinstance(target, ast.Name):
                        if target.id.isupper():
                            constants.append(target.id)

            elif isinstance(node, ast.AnnAssign):

                if isinstance(node.target, ast.Name):
                    if node.target.id.isupper():
                        constants.append(node.target.id)

        return sorted(set(constants))

    # =====================================================
    # IMPLEMENTATION CLASSIFICATION
    # =====================================================

    @staticmethod
    def classify_python(
        tree: ast.Module,
        source: str,
        visitor: FunctionInventoryVisitor,
        markers: list[dict[str, Any]],
    ) -> tuple[str, str, str]:

        if not source.strip():
            return (
                "EMPTY",
                "Source file contains no content.",
                "HIGH",
            )

        docstring = ast.get_docstring(tree)

        meaningful_nodes = [
            node for node in tree.body
            if not is_docstring_statement(node)
            and not isinstance(node, (ast.Import, ast.ImportFrom))
        ]

        if not meaningful_nodes:

            if docstring:
                return (
                    "DOCUMENTED",
                    "Documentation without implementation.",
                    "HIGH",
                )

            return (
                "SCAFFOLD",
                "No meaningful implementation detected.",
                "HIGH",
            )

        executable_nodes = [
            node for node in meaningful_nodes
            if not definition_nodes(node)
        ]

        if visitor.total > 0 and visitor.total == visitor.stubs:

            if not executable_nodes:
                return (
                    "SCAFFOLD",
                    "All function definitions contain only stub statements.",
                    "HIGH",
                )

            return (
                "PARTIAL",
                "Module contains executable declarations but all functions are stubs.",
                "MEDIUM",
            )

        if markers:

            return (
                "PARTIAL",
                f"Detected {len(markers)} TODO/FIXME or placeholder markers.",
                "MEDIUM",
            )

        if 0 < visitor.stubs < visitor.total:

            return (
                "PARTIAL",
                "Module contains implemented and stub functions.",
                "MEDIUM",
            )

        if not visitor.total and not executable_nodes:

            return (
                "SCAFFOLD",
                "Only structural declarations were detected.",
                "MEDIUM",
            )

        return (
            "IMPLEMENTED",
            "Executable implementation structures were detected.",
            "MEDIUM",
        )

    # =====================================================
    # CLASS AND FUNCTION DESCRIPTION
    # =====================================================

    def describe_class(self, node: ast.ClassDef) -> dict[str, Any]:

        methods = [
            self.describe_function(child)
            for child in node.body
            if isinstance(
                child,
                (ast.FunctionDef, ast.AsyncFunctionDef),
            )
        ]

        attributes = []

        for child in node.body:

            if isinstance(child, ast.Assign):

                for target in child.targets:
                    if isinstance(target, ast.Name):
                        attributes.append(target.id)

            elif isinstance(child, ast.AnnAssign):

                if isinstance(child.target, ast.Name):
                    attributes.append(child.target.id)

        return {
            "name": node.name,
            "line": node.lineno,
            "docstring": ast.get_docstring(node),
            "bases": [
                expression_name(base)
                for base in node.bases
            ],
            "decorators": [
                expression_name(item)
                for item in node.decorator_list
            ],
            "attributes": sorted(set(attributes)),
            "methods": methods,
            "method_count": len(methods),
            "stub_method_count": sum(
                method["is_stub"] for method in methods
            ),
            "complexity": calculate_complexity(node),
        }

    def describe_function(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
    ) -> dict[str, Any]:

        try:

            signature = ast.unparse(node.args)

            if node.returns is not None:
                signature += " -> " + ast.unparse(node.returns)

        except (AttributeError, TypeError, ValueError):
            signature = "signature unavailable"

        return {
            "name": node.name,
            "line": node.lineno,
            "signature": f"({signature})",
            "async": isinstance(node, ast.AsyncFunctionDef),
            "docstring": ast.get_docstring(node),
            "decorators": [
                expression_name(item)
                for item in node.decorator_list
            ],
            "complexity": calculate_complexity(node),
            "is_stub": is_stub_function(node),
        }

    # =====================================================
    # MODULE SUMMARIES
    # =====================================================

    @staticmethod
    def create_module_summary(
        docstring,
        classes,
        functions,
        imports,
        status,
    ) -> str:

        if docstring:
            summary = docstring.strip().splitlines()[0]

        elif classes or functions:

            names = [
                item["name"]
                for item in classes + functions
            ]

            summary = "Defines: " + ", ".join(names[:6])

        elif imports:
            summary = "Contains imports but no detected definitions."

        else:
            summary = "No significant module structure detected."

        return f"{summary} [Status: {status}]"

    # =====================================================
    # MARKER DETECTION
    # =====================================================

    @staticmethod
    def find_markers(source: str) -> list[dict[str, Any]]:

        markers = []

        for number, line in enumerate(
            source.splitlines(),
            start=1,
        ):

            stripped = line.lstrip()

            # Avoid treating arbitrary string contents as comments.
            if not stripped.startswith("#"):
                continue

            for match in PLACEHOLDER_PATTERN.finditer(line):

                markers.append({
                    "type": match.group(1).upper(),
                    "line": number,
                    "text": line.strip()[:200],
                })

        return markers

    # =====================================================
    # PACKAGE DETECTION
    # =====================================================

    def analyze_packages(self) -> None:

        print("[3/10] Detecting Python packages...")

        packages = []

        directories = ["."] + [
            directory
            for directory in self.inventory["directories"]
            if directory != "."
        ]

        for directory in directories:

            directory_path = (
                self.root if directory == "."
                else self.root / directory
            )

            init_path = directory_path / "__init__.py"

            if init_path.is_file():

                packages.append({
                    "path": directory,
                    "type": "regular_package",
                    "initialized": init_path.stat().st_size > 0,
                    "implementation_status": (
                        "IMPLEMENTED"
                        if init_path.stat().st_size > 0
                        else "EMPTY"
                    ),
                })

                if directory != ".":
                    self.package_names.add(
                        directory.replace("/", ".")
                    )

            else:

                has_python = any(
                    item["extension"] == ".py"
                    and (
                        directory == "."
                        or item["path"].startswith(directory + "/")
                    )
                    for item in self.inventory["files"]
                )

                if has_python and directory != ".":

                    packages.append({
                        "path": directory,
                        "type": "namespace_or_directory",
                        "initialized": False,
                        "implementation_status": "UNKNOWN",
                    })

        self.inventory["packages"] = packages

    # =====================================================
    # TEST INVENTORY
    # =====================================================

    def analyze_tests(self) -> None:

        print("[4/10] Building test inventory...")

        tests = []

        for module in self.inventory["python_modules"]:

            path = module["path"]
            filename = Path(path).name

            if not (
                path.startswith("tests/")
                or TEST_FILE_PATTERN.match(filename)
            ):
                continue

            classes = []

            for cls in module["classes"]:

                methods = [
                    method for method in cls["methods"]
                    if method["name"].startswith("test_")
                ]

                if methods:
                    classes.append({
                        "name": cls["name"],
                        "methods": methods,
                    })

            tests.append({
                "path": path,
                "implementation_status": module[
                    "implementation_status"
                ],
                "functions": module["test_functions"],
                "classes": classes,
                "test_function_count": (
                    len(module["test_functions"])
                    + sum(
                        len(cls["methods"])
                        for cls in classes
                    )
                ),
            })

        self.inventory["tests"] = tests

    # =====================================================
    # DEPENDENCY RESOLUTION
    # =====================================================

    def resolve_import(
        self,
        source_module: str,
        source_path: str,
        imported: ImportRecord,
    ) -> str:

        imported_name = imported.get("module", "")
        level = imported.get("level", 0)

        if imported.get("type") != "from_import" or level <= 0:
            return imported_name

        if Path(source_path).name == "__init__.py":
            parts = source_module.split(".")
        else:
            parts = source_module.split(".")[:-1]

        remove_count = level - 1

        if remove_count >= len(parts) and remove_count:
            return ""

        if remove_count:
            parts = parts[:-remove_count]

        if imported_name:
            parts.extend(imported_name.split("."))

        return ".".join(parts)

    def find_internal_targets(
        self,
        imported_name: str,
    ) -> set[str]:

        targets = set()

        if not imported_name:
            return targets

        if imported_name in self.python_module_paths:
            targets.add(imported_name)

        prefix = imported_name + "."

        for module_name in self.python_module_paths:

            if module_name.startswith(prefix):
                targets.add(module_name)

        return targets

    def analyze_dependencies(self) -> None:

        print("[5/10] Analyzing internal dependencies...")

        dependencies = set()

        for module in self.inventory["python_modules"]:

            source_module = module["module"]

            for imported in module["imports"]:

                # Function-local imports are retained in the import
                # inventory but excluded from architectural edges.
                scope = imported.get("scope", "")

                if scope and "." in scope:
                    continue

                imported_name = self.resolve_import(
                    source_module,
                    module["path"],
                    imported,
                )

                targets = self.find_internal_targets(imported_name)

                if imported.get("type") == "from_import":

                    for name in imported.get("names", []):

                        if name == "*":
                            continue

                        candidate = (
                            imported_name + "." + name
                            if imported_name
                            else name
                        )

                        targets.update(
                            self.find_internal_targets(candidate)
                        )

                for target_module in targets:

                    target_path = self.python_module_paths[target_module]

                    if target_path == module["path"]:
                        continue

                    dependencies.add((
                        module["path"],
                        target_path,
                        target_module,
                        imported["line"],
                    ))

        self.inventory["dependencies"] = [
            {
                "source": source,
                "target": target,
                "module": module,
                "line": line,
            }
            for source, target, module, line in sorted(dependencies)
        ]

    # =====================================================
    # CIRCULAR DEPENDENCIES
    # =====================================================

    def analyze_circular_dependencies(self) -> None:

        print("[6/10] Detecting circular dependencies...")

        graph = defaultdict(set)
        reverse_graph = defaultdict(set)

        for module in self.inventory["python_modules"]:
            graph[module["path"]]
            reverse_graph[module["path"]]

        for dependency in self.inventory["dependencies"]:

            source = dependency["source"]
            target = dependency["target"]

            graph[source].add(target)
            reverse_graph[target].add(source)

        visited = set()
        finishing_order = []

        # First Kosaraju pass: iterative DFS with iterator frames.
        for start in sorted(graph):

            if start in visited:
                continue

            visited.add(start)

            stack = [
                (start, iter(sorted(graph[start])))
            ]

            while stack:

                node, neighbors = stack[-1]

                try:
                    neighbor = next(neighbors)

                    if neighbor not in visited:

                        visited.add(neighbor)

                        stack.append((
                            neighbor,
                            iter(sorted(graph[neighbor])),
                        ))

                except StopIteration:

                    finishing_order.append(node)
                    stack.pop()

        # Second pass: reversed graph.
        visited.clear()
        components = []

        for start in reversed(finishing_order):

            if start in visited:
                continue

            component = []
            stack = [start]
            visited.add(start)

            while stack:

                node = stack.pop()
                component.append(node)

                for neighbor in sorted(reverse_graph[node]):

                    if neighbor not in visited:

                        visited.add(neighbor)
                        stack.append(neighbor)

            components.append(sorted(component))

        cycles = []

        for component in components:

            if len(component) > 1:

                cycles.append({
                    "modules": component,
                    "size": len(component),
                    "type": "circular_dependency",
                })

            elif component:

                node = component[0]

                if node in graph[node]:

                    cycles.append({
                        "modules": component,
                        "size": 1,
                        "type": "self_reference",
                    })

        self.inventory["circular_dependencies"] = cycles

    # =====================================================
    # CONFIGURATION VALIDATION
    # =====================================================

    @staticmethod
    def get_toml_parser() -> TomlParser | None:

        try:
            from tomllib import loads
            return loads
        except ImportError:
            pass

        try:
            from tomli import loads
            return loads
        except ImportError:
            return None

    def analyze_configurations(self) -> None:

        print("[7/10] Validating configuration files...")

        toml_parser = self.get_toml_parser()

        for item in self.inventory["files"]:

            extension = item["extension"]
            path = item["path"]

            if extension not in {".json", ".toml"}:
                continue

            if item["is_empty"]:
                item["validation"] = "EMPTY"
                continue

            if extension == ".toml" and toml_parser is None:

                item["validation"] = "NOT_AVAILABLE"
                continue

            try:

                content = (
                    self.root / path
                ).read_text(encoding="utf-8")

                if extension == ".json":
                    json.loads(content, parse_constant=self.reject_json_constant)
                else:
                    toml_parser(content)

                item["validation"] = "VALID"

            except (ValueError, TypeError, UnicodeError) as exc:

                item["validation"] = "INVALID"

                self.add_issue(
                    "configuration_error",
                    path,
                    str(exc),
                )

            except OSError as exc:

                item["validation"] = "UNREADABLE"

                self.add_issue(
                    "configuration_read_error",
                    path,
                    str(exc),
                )

    @staticmethod
    def reject_json_constant(value: str):
        raise ValueError(f"Non-standard JSON constant: {value}")

    # =====================================================
    # DOCUMENTATION AUDIT
    # =====================================================

    def analyze_documentation(self) -> dict[str, Any]:

        print("[8/10] Auditing project documentation...")

        audit = {
            "documents": [],
            "missing_documents": [],
            "referenced_paths": [],
            "missing_references": [],
        }

        actual_paths = {
            item["path"] for item in self.inventory["files"]
        }

        actual_paths.update(self.inventory["directories"])

        for name in PROJECT_DOCUMENTS:

            path = self.root / name

            if not path.is_file():

                audit["missing_documents"].append(name)
                continue

            audit["documents"].append(name)

            try:
                content = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:

                self.add_issue(
                    "documentation_read_error",
                    name,
                    str(exc),
                )
                continue

            references = re.findall(
                r"`([^`\n]+)`",
                content,
            )

            for reference in references:

                reference = reference.strip()

                if (
                    not reference
                    or reference.startswith(("http://", "https://"))
                ):
                    continue

                if "/" not in reference and "\\" not in reference:
                    continue

                normalized = reference.replace("\\", "/")

                if normalized.startswith("/"):
                    continue

                if ".." in Path(normalized).parts:
                    continue

                audit["referenced_paths"].append({
                    "document": name,
                    "path": normalized,
                })

                if normalized not in actual_paths:

                    audit["missing_references"].append({
                        "document": name,
                        "path": normalized,
                    })

        return audit

    # =====================================================
    # CHANGE DETECTION
    # =====================================================

    def analyze_changes(self) -> None:

        print("[9/10] Detecting project changes...")

        previous_files = {
            item["path"]: item
            for item in self.previous_inventory.get("files", [])
            if (
                isinstance(item, dict)
                and isinstance(item.get("path"), str)
            )
        }

        current_files = {
            item["path"]: item
            for item in self.inventory["files"]
        }

        added = []
        modified = []
        unchanged = []
        unverified = []

        for path, current in current_files.items():

            previous = previous_files.get(path)

            if previous is None:
                added.append(path)

            elif (
                current["sha256"] is None
                or previous.get("sha256") is None
            ):
                unverified.append(path)

            elif previous.get("sha256") != current["sha256"]:
                modified.append(path)

            else:
                unchanged.append(path)

        removed = sorted(
            set(previous_files) - set(current_files)
        )

        self.inventory["changes"] = {
            "added": sorted(added),
            "modified": sorted(modified),
            "removed": removed,
            "unverified": sorted(unverified),
            "unchanged_count": len(unchanged),
            "added_count": len(added),
            "modified_count": len(modified),
            "removed_count": len(removed),
            "unverified_count": len(unverified),
        }

    # =====================================================
    # IMPLEMENTATION STATISTICS
    # =====================================================

    def analyze_implementation(self) -> None:

        python_files = [
            item for item in self.inventory["files"]
            if item["extension"] == ".py"
        ]

        all_statuses = Counter(
            item["implementation_status"]
            for item in self.inventory["files"]
        )

        statuses = Counter(
            item["implementation_status"]
            for item in python_files
        )

        python_total = len(python_files)

        implemented = (
            statuses["IMPLEMENTED"]
            + statuses["PARTIAL"]
        )

        ratio = (
            round(implemented / python_total * 100, 2)
            if python_total else 0.0
        )

        unknown_files = [
            {
                "path": item["path"],
                "reason": item["classification_reason"],
            }
            for item in python_files
            if item["implementation_status"] == "UNKNOWN"
        ]

        self.inventory["implementation"] = {
            "total_files": len(self.inventory["files"]),
            "empty_files": all_statuses["EMPTY"],
            "python_files": python_total,
            "empty_python_files": statuses["EMPTY"],
            "scaffold_files": statuses["SCAFFOLD"],
            "documented_files": statuses["DOCUMENTED"],
            "partial_files": statuses["PARTIAL"],
            "implemented_files": statuses["IMPLEMENTED"],
            "invalid_files": statuses["INVALID"],
            "unknown_files": statuses["UNKNOWN"],
            "python_implementation_ratio_percent": ratio,
            "unknown_file_details": unknown_files,
            "interpretation": (
                "Structural indicator only. "
                "Not a measure of functional completeness."
            ),
        }

        self.inventory["classification_diagnostics"] = {
            "unknown_count": len(unknown_files),
            "unknown_files": unknown_files,
            "classification_distribution": dict(statuses),
        }

    # =====================================================
    # STATISTICS
    # =====================================================

    def calculate_statistics(self) -> None:

        modules = self.inventory["python_modules"]

        total_complexity = sum(
            module["complexity"] for module in modules
        )

        self.inventory["statistics"] = {
            "file_count": len(self.inventory["files"]),
            "directory_count": len(self.inventory["directories"]),
            "python_file_count": len(modules),
            "package_count": len(self.inventory["packages"]),
            "empty_file_count": sum(
                item["is_empty"]
                for item in self.inventory["files"]
            ),
            "class_count": sum(
                module["total_class_definitions"]
                for module in modules
            ),
            "top_level_class_count": sum(
                module["class_count"]
                for module in modules
            ),
            "nested_class_count": sum(
                module["nested_class_count"]
                for module in modules
            ),
            "function_count": sum(
                module["function_count"]
                for module in modules
            ),
            "method_count": sum(
                module["method_count"]
                for module in modules
            ),
            "nested_function_count": sum(
                module["nested_function_count"]
                for module in modules
            ),
            "stub_function_count": sum(
                module["stub_function_count"]
                for module in modules
            ),
            "total_function_definitions": sum(
                module["total_function_definitions"]
                for module in modules
            ),
            "test_file_count": len(self.inventory["tests"]),
            "test_function_count": sum(
                test["test_function_count"]
                for test in self.inventory["tests"]
            ),
            "dependency_count": len(
                self.inventory["dependencies"]
            ),
            "circular_dependency_count": len(
                self.inventory["circular_dependencies"]
            ),
            "todo_marker_count": sum(
                len(module["todo_markers"])
                for module in modules
            ),
            "average_module_complexity": round(
                total_complexity / len(modules), 2
            ) if modules else 0.0,
            "file_types": dict(
                Counter(
                    item["extension"]
                    for item in self.inventory["files"]
                )
            ),
        }

    # =====================================================
    # COMPONENT REGISTRY
    # =====================================================

    def build_component_registry(self) -> dict[str, Any]:

        components = []

        for module in self.inventory["python_modules"]:

            dependencies = [
                dependency["target"]
                for dependency in self.inventory["dependencies"]
                if dependency["source"] == module["path"]
            ]

            components.append({
                "type": "module",
                "name": module["module"],
                "path": module["path"],
                "status": module["implementation_status"],
                "classification_reason": module["classification_reason"],
                "confidence": module["confidence"],
                "summary": module["summary"],
                "classes": module["classes"],
                "functions": module["functions"],
                "constants": module["constants"],
                "nested_functions": module["nested_functions"],
                "nested_methods": module["nested_methods"],
                "nested_classes": module["nested_classes"],
                "function_count": module["function_count"],
                "method_count": module["method_count"],
                "nested_function_count": module["nested_function_count"],
                "total_function_definitions": module[
                    "total_function_definitions"
                ],
                "stub_function_count": module["stub_function_count"],
                "dependencies": sorted(set(dependencies)),
            })

        return {
            "metadata": {
                "version": VERSION,
                "generated_at": self.inventory["metadata"]["generated_at"],
            },
            "component_count": len(components),
            "components": components,
        }

    # =====================================================
    # REPORT HELPERS
    # =====================================================

    def write_text(self, filename: str, content: str) -> None:

        path = self.output / filename

        # Reports must never overwrite project source files.
        if self.is_inside_root(path) and not self.is_inside_output(path):
            raise ValueError(
                f"Report path overlaps project source: {path}"
            )

        path.parent.mkdir(parents=True, exist_ok=True)

        temporary = path.with_name(path.name + ".tmp")

        temporary.write_text(
            content,
            encoding="utf-8",
        )

        temporary.replace(path)

    def write_json_file(
        self,
        filename: str,
        data: Any,
    ) -> None:

        self.write_text(
            filename,
            json.dumps(
                data,
                indent=2,
                ensure_ascii=False,
            ),
        )

    # =====================================================
    # INVENTORY REPORT
    # =====================================================

    def write_inventory_report(self) -> None:

        lines = [
            "# OASIOS Project Inventory",
            "",
            f"Version: {VERSION}",
            "",
            f"Generated: {self.inventory['metadata']['generated_at']}",
            "",
            "## Statistics",
            "",
        ]

        for key, value in self.inventory["statistics"].items():
            lines.append(
                f"- **{key.replace('_', ' ').title()}:** {value}"
            )

        lines.extend([
            "",
            "## Files",
            "",
            "| File | Type | Size | Status | Confidence |",
            "|---|---|---:|---|---|",
        ])

        for item in self.inventory["files"]:

            lines.append(
                f"| `{item['path']}` "
                f"| {item['extension']} "
                f"| {item['size_bytes']} "
                f"| {item['implementation_status']} "
                f"| {item['confidence']} |"
            )

        lines.extend(["", "## Python Modules", ""])

        for module in self.inventory["python_modules"]:

            lines.extend([
                f"### `{module['path']}`",
                "",
                f"- Status: {module['implementation_status']}",
                f"- Reason: {module['classification_reason']}",
                f"- Confidence: {module['confidence']}",
                f"- Summary: {module['summary']}",
                f"- Classes: {module['class_count']}",
                f"- Nested classes: {module['nested_class_count']}",
                f"- Functions: {module['function_count']}",
                f"- Methods: {module['method_count']}",
                f"- Nested functions: {module['nested_function_count']}",
                f"- Total definitions: {module['total_function_definitions']}",
                f"- Stub functions: {module['stub_function_count']}",
                f"- Complexity: {module['complexity']}",
                "",
            ])

            for cls in module["classes"]:

                lines.append(f"- **Class `{cls['name']}`**")

                for method in cls["methods"]:

                    marker = " [STUB]" if method["is_stub"] else ""

                    lines.append(
                        f"  - `{method['name']}{method['signature']}`{marker}"
                    )

            for function in module["functions"]:

                marker = " [STUB]" if function["is_stub"] else ""

                lines.append(
                    f"- Function: `{function['name']}"
                    f"{function['signature']}`{marker}"
                )

        self.write_text(
            "PROJECT_INVENTORY.md",
            "\n".join(lines),
        )

    # =====================================================
    # DEPENDENCY REPORT
    # =====================================================

    def write_dependency_report(self) -> None:

        grouped = defaultdict(set)

        for dependency in self.inventory["dependencies"]:
            grouped[dependency["source"]].add(dependency["target"])

        lines = [
            "# OASIOS Project Dependencies",
            "",
            "Automatically detected internal Python imports.",
            "",
        ]

        for source, targets in sorted(grouped.items()):

            lines.append(f"## `{source}`")

            for target in sorted(targets):
                lines.append(f"- `{target}`")

            lines.append("")

        if not grouped:
            lines.append("No internal dependencies detected.")

        lines.extend(["", "## Circular Dependencies", ""])

        cycles = self.inventory["circular_dependencies"]

        if cycles:

            for cycle in cycles:
                lines.append(
                    f"- {cycle['type']}: "
                    + " → ".join(cycle["modules"])
                )

        else:
            lines.append("No circular dependencies detected.")

        self.write_text(
            "PROJECT_DEPENDENCIES.md",
            "\n".join(lines),
        )

    # =====================================================
    # CHANGE REPORT
    # =====================================================

    def write_change_report(self) -> None:

        changes = self.inventory["changes"]

        lines = [
            "# OASIOS Change Report",
            "",
            f"Generated: {self.inventory['metadata']['generated_at']}",
            "",
            "## Summary",
            "",
            f"- Added: {changes['added_count']}",
            f"- Modified: {changes['modified_count']}",
            f"- Removed: {changes['removed_count']}",
            f"- Unchanged: {changes['unchanged_count']}",
            f"- Unverified: {changes['unverified_count']}",
        ]

        for title, key in [
            ("Added Files", "added"),
            ("Modified Files", "modified"),
            ("Removed Files", "removed"),
            ("Unverified Files", "unverified"),
        ]:

            lines.extend(["", f"## {title}", ""])

            if changes[key]:

                for path in changes[key]:
                    lines.append(f"- `{path}`")

            else:
                lines.append("None.")

        self.write_text(
            "PROJECT_CHANGES.md",
            "\n".join(lines),
        )

    # =====================================================
    # IMPLEMENTATION REPORT
    # =====================================================

    def write_implementation_report(self) -> None:

        implementation = self.inventory["implementation"]

        lines = [
            "# OASIOS Implementation Analysis",
            "",
            "## Overview",
            "",
        ]

        for key, value in implementation.items():

            if key == "unknown_file_details":
                continue

            lines.append(
                f"- **{key.replace('_', ' ').title()}:** {value}"
            )

        statuses = defaultdict(list)

        for item in self.inventory["files"]:
            statuses[item["implementation_status"]].append(item)

        for status, items in sorted(statuses.items()):

            lines.extend(["", f"## {status}", ""])

            for item in items:
                lines.append(
                    f"- `{item['path']}` — "
                    f"{item['classification_reason']}"
                )

        lines.extend([
            "",
            "## Classification Notes",
            "",
            "- EMPTY: Zero-byte files.",
            "- SCAFFOLD: Structural declarations without meaningful implementation.",
            "- DOCUMENTED: Documentation-only Python module.",
            "- PARTIAL: Implementation with incomplete markers or stubs.",
            "- IMPLEMENTED: Executable implementation structures detected.",
            "- INVALID: Python syntax errors.",
            "- UNKNOWN: Not successfully classified.",
            "",
            "Confidence indicates classification certainty, not code quality.",
            "Classification is heuristic, not proof of functionality.",
        ])

        self.write_text(
            "PROJECT_IMPLEMENTATION_STATUS.md",
            "\n".join(lines),
        )

    # =====================================================
    # CLASSIFICATION DIAGNOSTICS
    # =====================================================

    def write_classification_report(self) -> None:

        diagnostics = self.inventory["classification_diagnostics"]

        lines = [
            "# OASIOS Classification Diagnostics",
            "",
            f"Inspector version: {VERSION}",
            "",
            f"Unknown Python files: {diagnostics['unknown_count']}",
            "",
            "## Classification Distribution",
            "",
        ]

        for status, count in diagnostics[
            "classification_distribution"
        ].items():
            lines.append(f"- {status}: {count}")

        lines.extend(["", "## UNKNOWN Files", ""])

        if diagnostics["unknown_files"]:

            for item in diagnostics["unknown_files"]:

                lines.extend([
                    f"### `{item['path']}`",
                    "",
                    f"- Reason: {item['reason']}",
                    "",
                ])

        else:
            lines.append("No UNKNOWN Python files detected.")

        lines.extend([
            "",
            "## Interpretation",
            "",
            "- UNKNOWN does not mean unimplemented.",
            "- INVALID means Python parsing failed.",
            "- SCAFFOLD means only structural declarations were detected.",
            "- Confidence measures classification certainty.",
            "- Classification does not establish functional completeness.",
        ])

        self.write_text(
            "CLASSIFICATION_DIAGNOSTICS.md",
            "\n".join(lines),
        )

    # =====================================================
    # ARCHITECTURE REPORT
    # =====================================================

    def write_architecture_report(self) -> None:

        lines = [
            "# OASIOS Project Architecture",
            "",
            "## Directory Structure",
            "",
        ]

        for directory in self.inventory["directories"]:
            lines.append(f"- `{directory}/`")

        lines.extend(["", "## Packages", ""])

        for package in self.inventory["packages"]:
            lines.append(
                f"- `{package['path']}` ({package['type']})"
            )

        lines.extend(["", "## Python Modules", ""])

        for module in self.inventory["python_modules"]:
            lines.append(
                f"- `{module['module']}` — "
                f"{module['implementation_status']}"
            )

        self.write_text(
            "PROJECT_ARCHITECTURE.md",
            "\n".join(lines),
        )

    # =====================================================
    # COMPONENT REGISTRY
    # =====================================================

    def write_component_registry(self) -> None:

        self.write_json_file(
            "COMPONENT_REGISTRY.json",
            self.build_component_registry(),
        )

    # =====================================================
    # AI CONTEXT
    # =====================================================

    def write_ai_context(self) -> None:

        stats = self.inventory["statistics"]
        implementation = self.inventory["implementation"]
        changes = self.inventory["changes"]

        lines = [
            "# OASIOS — AI Project Context",
            "",
            f"Inspector version: {VERSION}",
            f"Generated: {self.inventory['metadata']['generated_at']}",
            "",
            "## Purpose",
            "",
            "This document provides an architectural overview "
            "of OASIOS for AI-assisted development.",
            "",
            "Generated through filesystem metadata and Python AST analysis.",
            "Project source code was not executed.",
            "",
            "## Project Statistics",
            "",
        ]

        for key, value in stats.items():
            lines.append(
                f"- {key.replace('_', ' ').title()}: {value}"
            )

        lines.extend(["", "## Implementation Overview", ""])

        for key, value in implementation.items():

            if key == "unknown_file_details":
                continue

            lines.append(
                f"- {key.replace('_', ' ').title()}: {value}"
            )

        lines.extend(["", "## Architectural Structure", ""])

        for directory in self.inventory["directories"]:

            if directory != ".":
                lines.append(f"- `{directory}/`")

        lines.extend(["", "## Module Registry", ""])

        modules = self.inventory["python_modules"]

        for module in modules[:MAX_CONTEXT_MODULES]:

            lines.extend([
                f"### `{module['path']}`",
                "",
                f"- Status: {module['implementation_status']}",
                f"- Reason: {module['classification_reason']}",
                f"- Confidence: {module['confidence']}",
                f"- Summary: {module['summary']}",
                f"- Classes: {', '.join(cls['name'] for cls in module['classes']) or 'None'}",
                f"- Functions: {', '.join(fn['name'] for fn in module['functions']) or 'None'}",
                f"- Constants: {', '.join(module['constants']) or 'None'}",
                f"- Methods: {module['method_count']}",
                f"- Nested functions: {module['nested_function_count']}",
                f"- Nested classes: {module['nested_class_count']}",
                f"- Stub functions: {module['stub_function_count']}",
                f"- Complexity: {module['complexity']}",
                "",
            ])

        if len(modules) > MAX_CONTEXT_MODULES:
            lines.append(
                f"Additional modules omitted: "
                f"{len(modules) - MAX_CONTEXT_MODULES}"
            )

        lines.extend(["", "## Internal Dependencies", ""])

        for dependency in self.inventory["dependencies"]:
            lines.append(
                f"- `{dependency['source']}` → "
                f"`{dependency['target']}`"
            )

        if not self.inventory["dependencies"]:
            lines.append("No internal dependencies detected.")

        lines.extend(["", "## Circular Dependencies", ""])

        cycles = self.inventory["circular_dependencies"]

        if cycles:

            for cycle in cycles:
                lines.append("- " + " → ".join(cycle["modules"]))

        else:
            lines.append("None detected.")

        lines.extend([
            "",
            "## Recent Changes",
            "",
            f"- Added: {changes['added_count']}",
            f"- Modified: {changes['modified_count']}",
            f"- Removed: {changes['removed_count']}",
            f"- Unverified: {changes['unverified_count']}",
            "",
            "## Development Guidelines",
            "",
            "- Empty files may be intentional architectural placeholders.",
            "- Do not interpret file existence as implementation completeness.",
            "- Inspect relevant source before modifying a component.",
            "- Check internal dependencies before changing interfaces.",
            "- Check associated tests when modifying behavior.",
            "- Detected imports do not establish successful integration.",
            "- Implementation percentages are structural indicators only.",
            "- Classification confidence is not a measure of code quality.",
            "- No project source code was executed during inspection.",
            "",
            "## Recommended Development Workflow",
            "",
            "1. Read this document.",
            "2. Identify the relevant subsystem.",
            "3. Read its subsystem context document.",
            "4. Inspect the relevant source modules.",
            "5. Review dependencies and tests.",
            "6. Implement and verify changes.",
            "7. Run the inspector again.",
        ])

        self.write_text(
            "AI_CONTEXT.md",
            "\n".join(lines),
        )

    # =====================================================
    # SUBSYSTEM CONTEXTS
    # =====================================================

    def write_subsystem_contexts(self) -> None:

        destination = self.output / "SUBSYSTEM_CONTEXTS"

        # Never recursively delete existing directories.
        destination.mkdir(
            parents=True,
            exist_ok=True,
        )

        groups = defaultdict(list)

        for module in self.inventory["python_modules"]:

            parts = Path(module["path"]).parts

            subsystem = (
                parts[0] if len(parts) > 1 else "root"
            )

            groups[subsystem].append(module)

        generated_files = set()

        for subsystem, modules in sorted(groups.items()):

            lines = [
                f"# OASIOS Subsystem: {subsystem}",
                "",
                f"Inspector version: {VERSION}",
                "",
                f"Module count: {len(modules)}",
                "",
                "## Modules",
                "",
            ]

            module_paths = {
                module["path"] for module in modules
            }

            for module in modules:

                lines.extend([
                    f"### `{module['path']}`",
                    "",
                    f"- Status: {module['implementation_status']}",
                    f"- Reason: {module['classification_reason']}",
                    f"- Confidence: {module['confidence']}",
                    f"- Summary: {module['summary']}",
                    f"- Classes: {', '.join(cls['name'] for cls in module['classes']) or 'None'}",
                    f"- Functions: {', '.join(fn['name'] for fn in module['functions']) or 'None'}",
                    f"- Constants: {', '.join(module['constants']) or 'None'}",
                    f"- Methods: {module['method_count']}",
                    f"- Nested functions: {module['nested_function_count']}",
                    f"- Nested classes: {module['nested_class_count']}",
                    f"- Stub functions: {module['stub_function_count']}",
                    f"- Complexity: {module['complexity']}",
                    "",
                ])

                for cls in module["classes"]:

                    lines.append(
                        f"#### Class: `{cls['name']}`"
                    )

                    for method in cls["methods"]:

                        marker = (
                            " [STUB]"
                            if method["is_stub"] else ""
                        )

                        lines.append(
                            f"- `{method['name']}{method['signature']}`{marker}"
                        )

                    lines.append("")

            lines.extend([
                "",
                "## Internal Dependencies",
                "",
            ])

            relevant = [
                dependency
                for dependency in self.inventory["dependencies"]
                if (
                    dependency["source"] in module_paths
                    or dependency["target"] in module_paths
                )
            ]

            if relevant:

                for dependency in relevant:
                    lines.append(
                        f"- `{dependency['source']}` → "
                        f"`{dependency['target']}`"
                    )

            else:
                lines.append("No internal dependencies detected.")

            safe_name = re.sub(
                r"[^a-zA-Z0-9_-]",
                "_",
                subsystem,
            )

            filename = f"SUBSYSTEM_CONTEXTS/{safe_name}.md"

            generated_files.add(filename)

            self.write_text(
                filename,
                "\n".join(lines),
            )

        # Record generated files for future stale-file diagnostics.
        self.inventory["generated_subsystem_files"] = sorted(
            generated_files
        )

    # =====================================================
    # DEVELOPMENT SNAPSHOT
    # =====================================================

    def write_snapshot(self) -> None:

        stats = self.inventory["statistics"]
        implementation = self.inventory["implementation"]
        changes = self.inventory["changes"]

        lines = [
            "# OASIOS Development Snapshot",
            "",
            f"Inspector version: {VERSION}",
            f"Generated: {self.inventory['metadata']['generated_at']}",
            "",
            "## Codebase",
            "",
            f"- Files: {stats['file_count']}",
            f"- Python modules: {stats['python_file_count']}",
            f"- Packages: {stats['package_count']}",
            f"- Classes: {stats['class_count']}",
            f"- Functions: {stats['function_count']}",
            f"- Methods: {stats['method_count']}",
            f"- Nested functions: {stats['nested_function_count']}",
            f"- Nested classes: {stats['nested_class_count']}",
            f"- Total function definitions: {stats['total_function_definitions']}",
            f"- Stub functions: {stats['stub_function_count']}",
            f"- Tests: {stats['test_file_count']}",
            f"- Test functions: {stats['test_function_count']}",
            f"- Dependencies: {stats['dependency_count']}",
            f"- Circular dependencies: {stats['circular_dependency_count']}",
            "",
            "## Implementation",
            "",
            f"- Empty files: {implementation['empty_files']}",
            f"- Empty Python files: {implementation['empty_python_files']}",
            f"- Scaffold: {implementation['scaffold_files']}",
            f"- Partial: {implementation['partial_files']}",
            f"- Implemented: {implementation['implemented_files']}",
            f"- Documented: {implementation['documented_files']}",
            f"- Invalid: {implementation['invalid_files']}",
            f"- Unknown: {implementation['unknown_files']}",
            f"- Python implementation ratio: {implementation['python_implementation_ratio_percent']}%",
            "",
            "## Changes",
            "",
            f"- Added: {changes['added_count']}",
            f"- Modified: {changes['modified_count']}",
            f"- Removed: {changes['removed_count']}",
            f"- Unverified: {changes['unverified_count']}",
            "",
            "## Important",
            "",
            "- Empty files are not automatically errors.",
            "- Classification is heuristic.",
            "- Stub detection does not establish functional completeness.",
            "- Test discovery does not establish successful test execution.",
            "- Integration status requires separate verification.",
            "- No project source code is executed.",
            "",
            "## Inspection Issues",
            "",
        ]

        if self.inventory["issues"]:

            for issue in self.inventory["issues"]:
                lines.append(
                    f"- [{issue['category']}] "
                    f"`{issue['path']}`: {issue['message']}"
                )

        else:
            lines.append("No inspection issues detected.")

        self.write_text(
            "OASIOS_DEVELOPMENT_SNAPSHOT.md",
            "\n".join(lines),
        )

    # =====================================================
    # DOCUMENTATION AUDIT REPORT
    # =====================================================

    def write_documentation_report(
        self,
        audit: dict[str, Any],
    ) -> None:

        lines = [
            "# OASIOS Documentation Audit",
            "",
            "## Existing Documents",
            "",
        ]

        for document in audit["documents"]:
            lines.append(f"- `{document}`")

        lines.extend(["", "## Missing Documents", ""])

        for document in audit["missing_documents"]:
            lines.append(f"- `{document}`")

        lines.extend([
            "",
            "## References Requiring Verification",
            "",
        ])

        for reference in audit["missing_references"]:
            lines.append(
                f"- `{reference['path']}` "
                f"(referenced in {reference['document']})"
            )

        lines.extend([
            "",
            "> References may describe planned or illustrative components.",
        ])

        self.write_text(
            "DOCUMENTATION_AUDIT.md",
            "\n".join(lines),
        )

    # =====================================================
    # REPORT GENERATION
    # =====================================================

    def generate_reports(self, audit: dict[str, Any]) -> None:

        print("Generating project reports...")

        self.output.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.inventory["documentation_audit"] = audit

        self.analyze_implementation()
        self.calculate_statistics()

        self.write_inventory_report()
        self.write_dependency_report()
        self.write_change_report()
        self.write_implementation_report()
        self.write_classification_report()
        self.write_architecture_report()
        self.write_component_registry()
        self.write_ai_context()
        self.write_subsystem_contexts()
        self.write_snapshot()
        self.write_documentation_report(audit)

        # Write inventory last so generated-file diagnostics
        # and subsystem-generation issues are retained.
        self.write_json_file(
            "PROJECT_INVENTORY.json",
            self.inventory,
        )

    # =====================================================
    # MAIN EXECUTION
    # =====================================================

    def run(self) -> None:

        print()
        print("=" * 60)
        print("OASIOS PROJECT INSPECTOR")
        print(f"Version {VERSION}")
        print("=" * 60)
        print()

        self.scan_filesystem()
        self.analyze_python()
        self.analyze_packages()
        self.analyze_tests()
        self.analyze_dependencies()
        self.analyze_circular_dependencies()
        self.analyze_configurations()

        audit = self.analyze_documentation()

        self.analyze_changes()

        print("[10/10] Preparing project intelligence...")

        self.generate_reports(audit)

        self.print_summary()

    # =====================================================
    # SUMMARY
    # =====================================================

    def print_summary(self) -> None:

        stats = self.inventory["statistics"]
        implementation = self.inventory["implementation"]
        changes = self.inventory["changes"]

        print()
        print("=" * 60)
        print("INSPECTION COMPLETED")
        print("=" * 60)

        print(f"Files:                  {stats['file_count']}")
        print(f"Python modules:         {stats['python_file_count']}")
        print(f"Packages:               {stats['package_count']}")
        print(f"Classes:                {stats['class_count']}")
        print(f"Functions:              {stats['function_count']}")
        print(f"Methods:                {stats['method_count']}")
        print(f"Nested functions:       {stats['nested_function_count']}")
        print(f"Nested classes:         {stats['nested_class_count']}")
        print(f"Stub functions:         {stats['stub_function_count']}")
        print(f"Test files:             {stats['test_file_count']}")
        print(f"Test functions:         {stats['test_function_count']}")
        print(f"Dependencies:           {stats['dependency_count']}")
        print(f"Circular dependencies:  {stats['circular_dependency_count']}")

        print()
        print(f"Empty files:            {implementation['empty_files']}")
        print(f"Scaffold:               {implementation['scaffold_files']}")
        print(f"Documented:             {implementation['documented_files']}")
        print(f"Partial:                {implementation['partial_files']}")
        print(f"Implemented:            {implementation['implemented_files']}")
        print(f"Invalid:                {implementation['invalid_files']}")
        print(f"Unknown:                {implementation['unknown_files']}")

        print()
        print(
            "Python implementation ratio: "
            f"{implementation['python_implementation_ratio_percent']}%"
        )

        print()
        print("CHANGES")
        print(f"Added:                  {changes['added_count']}")
        print(f"Modified:               {changes['modified_count']}")
        print(f"Removed:                {changes['removed_count']}")
        print(f"Unverified:             {changes['unverified_count']}")

        print()
        print(f"Inspection issues:      {len(self.inventory['issues'])}")

        print()
        print(f"Reports: {self.output}")
        print()
        print("AI context: AI_CONTEXT.md")
        print("Component registry: COMPONENT_REGISTRY.json")
        print("Classification: CLASSIFICATION_DIAGNOSTICS.md")
        print("Subsystem contexts: SUBSYSTEM_CONTEXTS/")
        print()


# =============================================================
# COMMAND LINE INTERFACE
# =============================================================

def main() -> int:

    parser = argparse.ArgumentParser(
        description=(
            "Inspect the OASIOS project and generate AI context."
        )
    )

    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="OASIOS project root directory.",
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Custom report output directory.",
    )

    parser.add_argument(
        "--include-hidden",
        action="store_true",
        help="Include hidden files and directories.",
    )

    args = parser.parse_args()

    if not args.root.is_dir():

        print(
            f"Error: Project directory does not exist: {args.root}",
            file=sys.stderr,
        )

        return 1

    try:

        inspector = ProjectInspector(
            root=args.root,
            output=args.output,
            include_hidden=args.include_hidden,
        )

        inspector.run()

    except KeyboardInterrupt:

        print("\nInspection interrupted.")
        return 130

    except (OSError, ValueError, TypeError, KeyError) as exc:

        print(
            f"Inspection failed: {exc}",
            file=sys.stderr,
        )

        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
