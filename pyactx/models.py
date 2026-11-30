"""Shared data shapes."""

from __future__ import annotations

from typing import Any, TypedDict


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


class FunctionInfo(TypedDict, total=False):
    name: str
    line: int
    signature: str
    is_async: bool
    docstring: str | None
    decorators: list[str]
    complexity: int
    is_stub: bool
    status: str  # IMPLEMENTED | PLACEHOLDER | PARTIAL


class ClassInfo(TypedDict, total=False):
    name: str
    line: int
    docstring: str | None
    bases: list[str]
    decorators: list[str]
    attributes: list[str]
    methods: list[FunctionInfo]
    method_count: int
    stub_method_count: int
    complexity: int
    completeness: str  # COMPLETE | PARTIAL | SCAFFOLD
