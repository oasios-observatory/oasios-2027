"""Stub / placeholder detection and function-level status."""

from __future__ import annotations

import ast


def is_docstring(node: ast.stmt) -> bool:
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


def is_stub_function(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """True when the body contains only pass / ... / NotImplementedError."""
    body = list(node.body)

    if body and is_docstring(body[0]):
        body.pop(0)

    if not body:
        return True

    for stmt in body:
        if isinstance(stmt, ast.Pass):
            continue

        if (
            isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Constant)
            and stmt.value.value is Ellipsis
        ):
            continue

        if isinstance(stmt, ast.Raise):
            exc = stmt.exc
            if isinstance(exc, ast.Call):
                exc = exc.func
            if isinstance(exc, ast.Name) and exc.id == "NotImplementedError":
                continue
            if isinstance(exc, ast.Attribute) and exc.attr == "NotImplementedError":
                continue

        return False

    return True


def classify_function(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    """
    Return one of: PLACEHOLDER | PARTIAL | IMPLEMENTED

    PLACEHOLDER — pure stub
    PARTIAL     — has some real statements but also TODO/FIXME markers
                  (markers are checked by caller if needed)
    IMPLEMENTED — has real implementation
    """
    if is_stub_function(node):
        return "PLACEHOLDER"
    return "IMPLEMENTED"
