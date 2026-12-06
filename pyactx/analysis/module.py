"""Module-level analysis helpers."""

from __future__ import annotations

import ast
from typing import Any

from ..constants import PLACEHOLDER_PATTERN
from .classification import classify_module
from .complexity import calculate_complexity
from .stubs import classify_function, is_stub_function
from .visitors import FunctionInventoryVisitor, ImportVisitor, expression_name


def find_markers(source: str) -> list[dict[str, Any]]:
    markers = []
    for number, line in enumerate(source.splitlines(), start=1):
        stripped = line.lstrip()
        if not stripped.startswith("#"):
            continue
        for match in PLACEHOLDER_PATTERN.finditer(line):
            markers.append(
                {
                    "type": match.group(1).upper(),
                    "line": number,
                    "text": line.strip()[:200],
                }
            )
    return markers


def extract_constants(tree: ast.Module) -> list[str]:
    constants = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id.isupper():
                    constants.append(target.id)
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name) and node.target.id.isupper():
                constants.append(node.target.id)
    return sorted(set(constants))


def describe_function(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> dict[str, Any]:
    try:
        signature = ast.unparse(node.args)
        if node.returns is not None:
            signature += " -> " + ast.unparse(node.returns)
    except (AttributeError, TypeError, ValueError):
        signature = "signature unavailable"

    status = classify_function(node)

    return {
        "name": node.name,
        "line": node.lineno,
        "signature": f"({signature})",
        "is_async": isinstance(node, ast.AsyncFunctionDef),
        "docstring": ast.get_docstring(node),
        "decorators": [expression_name(d) for d in node.decorator_list],
        "complexity": calculate_complexity(node),
        "is_stub": is_stub_function(node),
        "status": status,
    }


def describe_class(node: ast.ClassDef) -> dict[str, Any]:
    methods = [
        describe_function(child)
        for child in node.body
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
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

    stub_count = sum(1 for m in methods if m["is_stub"])
    if not methods:
        completeness = "SCAFFOLD"
    elif stub_count == len(methods):
        completeness = "SCAFFOLD"
    elif stub_count > 0:
        completeness = "PARTIAL"
    else:
        completeness = "COMPLETE"

    return {
        "name": node.name,
        "line": node.lineno,
        "docstring": ast.get_docstring(node),
        "bases": [expression_name(b) for b in node.bases],
        "decorators": [expression_name(d) for d in node.decorator_list],
        "attributes": sorted(set(attributes)),
        "methods": methods,
        "method_count": len(methods),
        "stub_method_count": stub_count,
        "complexity": calculate_complexity(node),
        "completeness": completeness,
    }


def create_summary(
    docstring: str | None,
    classes: list,
    functions: list,
    imports: list,
    status: str,
) -> str:
    if docstring:
        summary = docstring.strip().splitlines()[0]
    elif classes or functions:
        names = [item["name"] for item in classes + functions]
        summary = "Defines: " + ", ".join(names[:6])
    elif imports:
        summary = "Contains imports but no detected definitions."
    else:
        summary = "No significant module structure detected."
    return f"{summary} [Status: {status}]"


def empty_module(path: str, module_name: str) -> dict[str, Any]:
    return {
        "path": path,
        "module": module_name,
        "docstring": None,
        "lines": 0,
        "classes": [],
        "functions": [],
        "imports": [],
        "test_functions": [],
        "todo_markers": [],
        "constants": [],
        "class_count": 0,
        "function_count": 0,
        "method_count": 0,
        "stub_function_count": 0,
        "total_function_definitions": 0,
        "complexity": 0,
        "summary": "Empty architectural placeholder.",
        "implementation_status": "EMPTY",
        "classification_reason": "File contains zero bytes.",
        "confidence": "HIGH",
    }


def analyze_module(
    tree: ast.Module,
    source: str,
    relative_path: str,
    module_name: str,
) -> dict[str, Any]:
    classes = [
        describe_class(node) for node in tree.body if isinstance(node, ast.ClassDef)
    ]
    functions = [
        describe_function(node)
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]

    import_visitor = ImportVisitor()
    import_visitor.visit(tree)

    func_visitor = FunctionInventoryVisitor()
    func_visitor.visit(tree)

    markers = find_markers(source)
    constants = extract_constants(tree)

    status, reason, confidence = classify_module(tree, source, markers)

    test_functions = [f for f in functions if f["name"].startswith("test_")]

    method_count = sum(c["method_count"] for c in classes)

    return {
        "path": relative_path,
        "module": module_name,
        "docstring": ast.get_docstring(tree),
        "lines": len(source.splitlines()),
        "classes": classes,
        "functions": functions,
        "imports": import_visitor.imports,
        "test_functions": test_functions,
        "todo_markers": markers,
        "constants": constants,
        "class_count": len(classes),
        "function_count": func_visitor.top_level,
        "method_count": method_count,
        "stub_function_count": func_visitor.stubs,
        "total_function_definitions": func_visitor.total,
        "complexity": calculate_complexity(tree),
        "summary": create_summary(
            ast.get_docstring(tree),
            classes,
            functions,
            import_visitor.imports,
            status,
        ),
        "implementation_status": status,
        "classification_reason": reason,
        "confidence": confidence,
    }
