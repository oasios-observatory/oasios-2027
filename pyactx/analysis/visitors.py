"""AST visitors for inventory and imports."""

from __future__ import annotations

import ast

from ..models import ImportRecord
from .stubs import is_stub_function


def expression_name(node: ast.AST) -> str:
    try:
        return ast.unparse(node)
    except (AttributeError, TypeError, ValueError):
        return type(node).__name__


class FunctionInventoryVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.total = 0
        self.stubs = 0
        self.top_level = 0
        self.methods = 0
        self.nested = 0
        self._class_depth = 0
        self._func_depth = 0

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._class_depth += 1
        for child in node.body:
            self.visit(child)
        self._class_depth -= 1

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._record(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._record(node)

    def _record(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        self.total += 1
        if is_stub_function(node):
            self.stubs += 1

        if self._func_depth:
            self.nested += 1
        elif self._class_depth:
            self.methods += 1
        else:
            self.top_level += 1

        self._func_depth += 1
        for child in node.body:
            self.visit(child)
        self._func_depth -= 1


class ImportVisitor(ast.NodeVisitor):
    """Extract imports and preserve lexical scope."""

    def __init__(self) -> None:
        self.imports: list[ImportRecord] = []
        self.scope: list[str] = []

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.imports.append(
                {
                    "module": alias.name,
                    "type": "import",
                    "line": node.lineno,
                    "level": 0,
                    "names": [alias.name],
                    "scope": ".".join(self.scope),
                }
            )

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        self.imports.append(
            {
                "module": node.module or "",
                "type": "from_import",
                "line": node.lineno,
                "level": node.level,
                "names": [alias.name for alias in node.names],
                "scope": ".".join(self.scope),
            }
        )

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._visit_definition_exprs(node)
        self.scope.append(node.name)
        for child in node.body:
            self.visit(child)
        self.scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node)

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        self._visit_definition_exprs(node)
        self.scope.append(node.name)
        for child in node.body:
            self.visit(child)
        self.scope.pop()

    def _visit_definition_exprs(self, node: ast.AST) -> None:
        if isinstance(node, ast.ClassDef):
            for base in node.bases:
                self.visit(base)
            for kw in node.keywords:
                self.visit(kw.value)
            for dec in node.decorator_list:
                self.visit(dec)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in node.decorator_list:
                self.visit(dec)
            args = node.args
            for default in args.defaults:
                self.visit(default)
            for default in args.kw_defaults:
                if default is not None:
                    self.visit(default)
            for arg in list(args.posonlyargs) + list(args.args) + list(args.kwonlyargs):
                if arg.annotation is not None:
                    self.visit(arg.annotation)
            if args.vararg and args.vararg.annotation:
                self.visit(args.vararg.annotation)
            if args.kwarg and args.kwarg.annotation:
                self.visit(args.kwarg.annotation)
            if node.returns is not None:
                self.visit(node.returns)
