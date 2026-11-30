"""AST analysis package."""

from .complexity import calculate_complexity
from .stubs import is_stub_function, classify_function
from .classification import classify_module
from .module import analyze_module, empty_module, describe_class, describe_function

__all__ = [
    "calculate_complexity",
    "is_stub_function",
    "classify_function",
    "classify_module",
    "analyze_module",
    "empty_module",
    "describe_class",
    "describe_function",
]
