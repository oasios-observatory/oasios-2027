"""Modular CLI package for OASIOS."""

from cli.dispatcher import main
from cli.parser import _build_parser

__all__ = ["_build_parser", "main"]
