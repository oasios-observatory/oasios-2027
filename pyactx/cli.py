"""Command-line interface."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .constants import VERSION
from .inspector import ProjectInspector


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="pyactx",
        description=(
            "Lightweight Python project context generator "
            "for AI coding assistants."
        ),
    )

    parser.add_argument(
        "root",
        nargs="?",
        type=Path,
        default=Path.cwd(),
        help="Project root (default: current directory)",
    )

    parser.add_argument(
        "-o", "--output",
        type=Path,
        default=None,
        help="Output directory (default: <root>/.pyactx)",
    )

    parser.add_argument(
        "--include-hidden",
        action="store_true",
        help="Include hidden files and directories",
    )

    parser.add_argument(
        "--full",
        "--json",
        dest="full",
        action="store_true",
        help=(
            "Also generate the complete PROJECT_INVENTORY.json. "
            "Can be large. --json is retained as an alias."
        ),
    )

    parser.add_argument(
        "--version",
        action="version",
        version=f"pyactx {VERSION}",
    )

    args = parser.parse_args(argv)

    root = args.root.resolve()

    if not root.is_dir():
        print(
            f"Error: not a directory: {root}",
            file=sys.stderr,
        )
        return 1

    try:
        inspector = ProjectInspector(
            root=root,
            output=args.output,
            include_hidden=args.include_hidden,
            write_full_json=args.full,
        )

        inspector.run()

    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130

    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
