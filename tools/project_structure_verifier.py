python
"""
============================================================
OASIOS PROJECT STRUCTURE DOCUMENTATION GENERATOR
============================================================

Generates a Markdown representation of the actual OASIOS
project directory structure.

Features:
- Automatic directory tree generation.
- Directories displayed before files.
- Alphabetical sorting.
- Configurable exclusions.
- Symlink handling.
- Recursion protection.
- UTF-8 encoding.
- Markdown output.
- File and directory statistics.
- Command-line configuration.
- Error handling.
- Optional hidden-file exclusion.

The filesystem is the authoritative source of project structure.

============================================================
"""

from pathlib import Path
from datetime import datetime, timezone
import argparse
import sys


# ==========================================================
# PROJECT CONFIGURATION
# ==========================================================

DEFAULT_ROOT = Path.cwd()

DEFAULT_OUTPUT = "project_structure.md"

DEFAULT_IGNORED = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    "dist",
    "build",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".idea",
    ".vscode",
    "htmlcov",
}

ENCODING = "utf-8"


# ==========================================================
# PROJECT STRUCTURE GENERATOR
# ==========================================================

class ProjectStructureGenerator:
    """Generates a Markdown project directory tree."""

    def __init__(
        self,
        root: Path,
        output: Path,
        ignored: set[str] | None = None,
        include_hidden: bool = True,
    ):

        self.root = root.resolve()
        self.output = output.resolve()

        self.ignored = ignored or DEFAULT_IGNORED.copy()

        self.include_hidden = include_hidden

        self.stats = {
            "directories": 0,
            "files": 0,
            "symlinks": 0,
            "errors": 0,
        }

        self.visited = set()

    # ------------------------------------------------------
    # ENTRY FILTERING
    # ------------------------------------------------------

    def should_include(self, item: Path) -> bool:
        """Determines whether an entry belongs in the tree."""

        if item.name in self.ignored:
            return False

        if item.resolve(strict=False) == self.output:
            return False

        if not self.include_hidden and item.name.startswith("."):
            return False

        return True

    # ------------------------------------------------------
    # DIRECTORY TREE GENERATION
    # ------------------------------------------------------

    def make_tree(
        self,
        directory: Path,
        prefix: str = "",
    ) -> list[str]:

        lines = []

        try:

            entries = [
                item
                for item in directory.iterdir()
                if self.should_include(item)
            ]

            entries.sort(
                key=lambda item: (
                    item.is_symlink(),
                    not item.is_dir(),
                    item.name.casefold(),
                )
            )

        except OSError as error:

            self.stats["errors"] += 1

            return [
                f"{prefix}[ACCESS ERROR: {error}]"
            ]

        for index, item in enumerate(entries):

            last = index == len(entries) - 1

            connector = "└── " if last else "├── "

            is_symlink = item.is_symlink()

            is_directory = item.is_dir() and not is_symlink

            suffix = " [symlink]" if is_symlink else ""

            lines.append(
                f"{prefix}{connector}{item.name}{suffix}"
            )

            if is_symlink:

                self.stats["symlinks"] += 1

                continue

            if is_directory:

                self.stats["directories"] += 1

                resolved = item.resolve()

                if resolved in self.visited:

                    lines.append(
                        f"{prefix}    [ALREADY VISITED]"
                    )

                    continue

                self.visited.add(resolved)

                extension = "    " if last else "│   "

                lines.extend(
                    self.make_tree(
                        item,
                        prefix + extension,
                    )
                )

            else:

                self.stats["files"] += 1

        return lines

    # ------------------------------------------------------
    # MARKDOWN GENERATION
    # ------------------------------------------------------

    def generate_markdown(self) -> str:
        """Generates the complete Markdown document."""

        self.visited = {self.root}

        self.stats = {
            "directories": 0,
            "files": 0,
            "symlinks": 0,
            "errors": 0,
        }

        tree = [
            self.root.name,
            *self.make_tree(self.root),
        ]

        generated_at = datetime.now(
            timezone.utc
        ).strftime("%Y-%m-%d %H:%M:%S UTC")

        return (
            "# OASIOS Project Structure\n\n"
            f"**Project:** {self.root.name}\n\n"
            f"**Generated:** {generated_at}\n\n"
            "## Directory Tree\n\n"
            "```text\n"
            + "\n".join(tree)
            + "\n```\n\n"
            "## Statistics\n\n"
            f"- Directories: {self.stats['directories']}\n"
            f"- Files: {self.stats['files']}\n"
            f"- Symbolic links: {self.stats['symlinks']}\n"
            f"- Filesystem errors: {self.stats['errors']}\n"
        )

    # ------------------------------------------------------
    # OUTPUT
    # ------------------------------------------------------

    def generate(self) -> bool:
        """Generates and saves the Markdown document."""

        print("=" * 60)
        print("OASIOS PROJECT STRUCTURE GENERATOR")
        print("=" * 60)

        print(f"\nProject root: {self.root}")
        print(f"Output file:  {self.output}")

        if not self.root.is_dir():

            raise NotADirectoryError(
                f"Project root does not exist: {self.root}"
            )

        if self.output == self.root or self.root not in self.output.parents:

            raise ValueError(
                "Output file must be outside the project root "
                "or inside it as a file."
            )

        markdown = self.generate_markdown()

        self.output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.output.write_text(
            markdown,
            encoding=ENCODING,
        )

        print("\nGeneration completed.")

        print(f"Directories : {self.stats['directories']}")
        print(f"Files       : {self.stats['files']}")
        print(f"Symlinks    : {self.stats['symlinks']}")
        print(f"Errors      : {self.stats['errors']}")

        print(f"\nOutput: {self.output}")

        return self.stats["errors"] == 0


# ==========================================================
# COMMAND-LINE INTERFACE
# ==========================================================

def main():

    parser = argparse.ArgumentParser(
        description="Generate OASIOS project structure documentation."
    )

    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_ROOT,
        help="Project root directory.",
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Markdown output file.",
    )

    parser.add_argument(
        "--include-hidden",
        action="store_true",
        default=True,
        help="Include hidden files and directories.",
    )

    parser.add_argument(
        "--exclude-hidden",
        action="store_false",
        dest="include_hidden",
        help="Exclude hidden files and directories.",
    )

    parser.add_argument(
        "--exclude",
        nargs="*",
        default=[],
        help="Additional directory or file names to exclude.",
    )

    args = parser.parse_args()

    root = args.root.resolve()

    output = (
        args.output.resolve()
        if args.output
        else root / DEFAULT_OUTPUT
    )

    ignored = DEFAULT_IGNORED.union(args.exclude)

    generator = ProjectStructureGenerator(
        root=root,
        output=output,
        ignored=ignored,
        include_hidden=args.include_hidden,
    )

    try:

        success = generator.generate()

        return 0 if success else 1

    except (OSError, ValueError) as error:

        print(f"\nERROR: {error}", file=sys.stderr)

        return 1


# ==========================================================
# APPLICATION ENTRY POINT
# ==========================================================

if __name__ == "__main__":

    sys.exit(main())