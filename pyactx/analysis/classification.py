"""Module-level implementation classification."""

from __future__ import annotations

import ast
from typing import Any

from .stubs import is_docstring, is_stub_function


def _is_definition(node: ast.AST) -> bool:
    return isinstance(
        node,
        (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef),
    )


def classify_module(
    tree: ast.Module,
    source: str,
    markers: list[dict[str, Any]],
) -> tuple[str, str, str]:
    """
    Returns (status, reason, confidence)

    Statuses:
        EMPTY | SCAFFOLD | DOCUMENTED | PARTIAL | IMPLEMENTED | INVALID
    """
    if not source.strip():
        return "EMPTY", "Source file contains no content.", "HIGH"

    docstring = ast.get_docstring(tree)

    meaningful = [
        node
        for node in tree.body
        if not is_docstring(node)
        and not isinstance(node, (ast.Import, ast.ImportFrom))
    ]

    if not meaningful:
        if docstring:
            return "DOCUMENTED", "Documentation without implementation.", "HIGH"
        return "SCAFFOLD", "No meaningful implementation detected.", "HIGH"

    # Count stubs vs real functions
    total_funcs = 0
    stub_funcs = 0

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            total_funcs += 1
            if is_stub_function(node):
                stub_funcs += 1

    executable = [n for n in meaningful if not _is_definition(n)]

    if total_funcs > 0 and total_funcs == stub_funcs:
        if not executable:
            return (
                "SCAFFOLD",
                "All function definitions contain only stub statements.",
                "HIGH",
            )
        return (
            "PARTIAL",
            "Module contains executable code but all functions are stubs.",
            "MEDIUM",
        )

    if markers:
        return (
            "PARTIAL",
            f"Detected {len(markers)} TODO/FIXME or placeholder markers.",
            "MEDIUM",
        )

    if 0 < stub_funcs < total_funcs:
        return (
            "PARTIAL",
            "Module contains both implemented and stub functions.",
            "MEDIUM",
        )

    if total_funcs == 0 and not executable:
        return "SCAFFOLD", "Only structural declarations detected.", "MEDIUM"

    return (
        "IMPLEMENTED",
        "Executable implementation structures detected.",
        "MEDIUM",
    )
