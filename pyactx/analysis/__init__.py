"""AST analysis package."""

from .classification import classify_module
from .complexity import calculate_complexity
from .module import analyze_module, describe_class, describe_function, empty_module
from .stubs import classify_function, is_stub_function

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
