# pyactx

**Lightweight Python project context for AI coding assistants.**

`pyactx` statically inspects Python codebases and generates compact,
AI-friendly architectural and implementation reports.

It never imports or executes project code.

## Why

AI coding assistants work better when they understand:

- What is actually implemented versus unfinished.
- How the project is architected.
- Which components depend on each other.
- Where incomplete implementations exist.
- What has changed since the previous scan.

Unlike simple repository-dumping tools, pyactx distinguishes
implementation from documentation and scaffolding.

## Quick Start

Run from your project directory:




python -m pyactx
python -m pyactx /path/to/project
python -m pyactx /path/to/project -o ./context
python -m pyactx --full
python -m pyactx --json


Command-Line Options
Option	Description
root	Project directory (default: current directory)
-o, --output	Output directory
--include-hidden	Include hidden files and directories
--full	Generate complete JSON inventory
--json	Alias for --full
--version	Display version
Implementation Classification

pyactx recognizes:
Status	Meaning
IMPLEMENTED	Executable implementation structures detected
PARTIAL	Mixture of implemented and placeholder functions
SCAFFOLD	Structural declarations without substantial implementation
DOCUMENTED	Documentation without detected implementation
EMPTY	Empty source file
INVALID	Syntax errors detected
UNKNOWN	Classification unavailable

These classifications are structural estimates, not proof of correctness or test coverage.
Design Principles

    Pure standard library.
    Python 3.10+.
    No execution of project code.
    Static AST analysis.
    Safe report writing.
    SHA-256-based change detection.
    Compact AI-oriented documentation.
    Complete technical inventory available on demand.


```bash