"""
============================================================
OASIOS PROJECT STRUCTURE GENERATOR
============================================================

Project: Open Artificial Superintelligence Ontologies and Scenarios Observatory
Version: 0.2.0
Python: 3.10+

Purpose:
    Create, scaffold and verify the agreed OASIOS architecture.

Features:
    - Architecture-aligned directory creation.
    - Current subsystem and module definitions.
    - Python package initialization.
    - JSON configuration generation and validation.
    - Existing-file protection.
    - Optional controlled overwriting.
    - Project structure verification.
    - Verification-only mode.
    - Dry-run support.
    - Safe project-relative path handling.
    - UTF-8 encoding.
    - Detailed execution statistics.
    - Runtime artifact protection.
    - No unnecessary external dependencies.

IMPORTANT:
    This script creates architectural scaffolding.

    It does not implement application functionality.

    It does not:
        - Initialize the SQLite database.
        - Generate environment-specific .env files.
        - Create runtime log files.
        - Replace existing project documentation.
        - Implement planned application modules.

============================================================
"""

from pathlib import Path, PurePosixPath
from datetime import datetime, timezone
from time import perf_counter

import argparse
import json
import sys


# ==========================================================
# PROJECT CONFIGURATION
# ==========================================================

PROJECT_NAME = "OASIOS"

PROJECT_VERSION = "0.2.0"

ENCODING = "utf-8"

# Assumes this script is located in the project root.
PROJECT_ROOT = Path(__file__).resolve().parent


# ==========================================================
# FILE DEFINITIONS
# ==========================================================

def python_stub(module_description):
    """Create an explicitly identified Python scaffold."""

    return (
        '"""' + module_description + '\n\n'
        'OASIOS scaffold placeholder.\n'
        'Implementation must follow the project architecture.\n'
        '"""\n'
    )


FILES = {

    # ------------------------------------------------------
    # ROOT
    # ------------------------------------------------------

    "main.py": (
        '"""OASIOS application entry point."""\n\n'
        'def main():\n'
        '    """Start the OASIOS application."""\n'
        '    raise NotImplementedError(\n'
        '        "Application entry point has not been configured."\n'
        '    )\n\n\n'
        'if __name__ == "__main__":\n'
        '    main()\n'
    ),

    "run_experiment.py": (
        '"""OASIOS experiment execution command-line entry point."""\n'
    ),

    "requirements.txt": (
        "# OASIOS dependencies.\n"
        "# Keep synchronized with pyproject.toml.\n\n"
        "requests\n"
        "pydantic\n"
        "python-dotenv\n"
        "streamlit\n"
        "beautifulsoup4\n"
        "pandas\n"
        "numpy\n"
        "plotly\n"
        "pytest\n"
    ),

    "README.md": (
        "# OASIOS Observatory\n\n"
        "**Open Artificial Superintelligence Ontologies and Scenarios Observatory**\n\n"
        "OASIOS is a modular, experiment-driven research platform "
        "for exploring alternative artificial superintelligence "
        "development scenarios.\n\n"
        "The system uses locally hosted language models, structured "
        "parameter generation, scenario validation and weak signal "
        "intelligence.\n\n"
        "## Installation\n\n"
        "1. Create a Python virtual environment.\n"
        "2. Install dependencies from requirements.txt.\n"
        "3. Install and configure Ollama.\n"
        "4. Copy .env.example to .env and configure local settings.\n"
        "5. Configure the application JSON files.\n"
        "6. Initialize the database through DatabaseManager.\n\n"
        "## Development\n\n"
        "Run automated tests using:\n\n"
        "    pytest\n\n"
        "See the OASIOS project documentation for architecture, "
        "implementation status and development priorities.\n"
    ),

    ".env.example": (
        "# OASIOS environment configuration.\n\n"
        "OLLAMA_HOST=http://localhost:11434\n"
        "DATABASE_PATH=data/oasios.db\n"
        "LOG_LEVEL=INFO\n"
    ),

    ".gitignore": (
        "# Environment configuration.\n"
        ".env\n\n"
        "# Python.\n"
        "__pycache__/\n"
        "*.py[cod]\n"
        "*.egg-info/\n"
        ".venv/\n"
        "venv/\n"
        ".pytest_cache/\n"
        ".coverage\n"
        "htmlcov/\n"
        ".ruff_cache/\n"
        ".mypy_cache/\n\n"
        "# Databases and runtime data.\n"
        "*.db\n"
        "*.sqlite\n"
        "*.sqlite3\n"
        "data/calibration_mock.db\n\n"
        "# Logs.\n"
        "*.log\n"
        "logs/*\n"
        "!logs/.gitkeep\n\n"
        "# Generated reports.\n"
        "reports/*\n"
        "!reports/.gitkeep\n\n"
        "# IDE.\n"
        ".idea/\n"
        ".vscode/\n\n"
        "# Operating system.\n"
        ".DS_Store\n"
        "Thumbs.db\n"
    ),

    "pyproject.toml": (
        "[project]\n"
        'name = "oasios"\n'
        f'version = "{PROJECT_VERSION}"\n'
        'description = "Artificial superintelligence ontologies and scenarios observatory"\n'
        'requires-python = ">=3.10"\n'
        'dependencies = [\n'
        '    "requests",\n'
        '    "pydantic",\n'
        '    "python-dotenv",\n'
        '    "streamlit",\n'
        '    "beautifulsoup4",\n'
        '    "pandas",\n'
        '    "numpy",\n'
        '    "plotly",\n'
        ']\n\n'
        "[tool.pytest.ini_options]\n"
        'testpaths = ["tests"]\n'
        'python_files = ["test_*.py"]\n'
        'addopts = "-ra"\n'
    ),

    # ------------------------------------------------------
    # CONFIGURATION
    # ------------------------------------------------------

    "config/settings.json": {
        "application": {
            "name": "OASIOS",
            "version": PROJECT_VERSION,
            "environment": "development"
        }
    },

    "config/database.json": {
        "engine": "sqlite",
        "database_path": "data/oasios.db",
        "timeout": 30,
        "foreign_keys": True
    },

    "config/experiments.json": {
        "random_seed": None,
        "default_generation_method": "speculative"
    },

    "config/logging.json": {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "standard": {
                "format": (
                    "%(asctime)s | %(levelname)s | "
                    "%(name)s | %(message)s"
                )
            }
        }
    },

    "config/models.json": {
        "provider": "ollama",
        "default_model": "qwen2.5:3b",
        "temperature": 0.7,
        "top_p": 0.9
    },

    "config/ollama.json": {
        "host": "http://localhost:11434",
        "timeout": 120,
        "retry_attempts": 3,
        "keep_alive": 0
    },

    # ------------------------------------------------------
    # JSON SCHEMAS
    # ------------------------------------------------------

    "config/schemas/experiment_schema.json": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "OASIOS Experiment",
        "type": "object"
    },

    "config/schemas/parameter_schema.json": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "OASIOS Parameter Set",
        "type": "object"
    },

    "config/schemas/scenario_schema.json": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "OASIOS Scenario",
        "type": "object"
    },

    "config/schemas/signal_schema.json": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "OASIOS Signal",
        "type": "object"
    },

    # ------------------------------------------------------
    # CORE
    # ------------------------------------------------------

    "core/config_manager.py": python_stub(
        "Centralized application configuration management."
    ),

    "core/logging_manager.py": python_stub(
        "Centralized application logging."
    ),

    "core/ollama_client.py": python_stub(
        "Centralized local Ollama communication."
    ),

    "core/experiment_manager.py": python_stub(
        "Experiment lifecycle management."
    ),

    "core/execution_manager.py": python_stub(
        "Experiment execution coordination."
    ),

    "core/resource_manager.py": python_stub(
        "System resource monitoring and management."
    ),

    # ------------------------------------------------------
    # PARAMETER ENGINE
    # ------------------------------------------------------

    "parameter_engine/parameter_generator.py": python_stub(
        "Common parameter generation interface."
    ),

    "parameter_engine/speculative_generator.py": python_stub(
        "Randomized speculative parameter generation."
    ),

    "parameter_engine/evidence_generator.py": python_stub(
        "Evidence-informed parameter generation."
    ),

    "parameter_engine/genetic_generator.py": python_stub(
        "Genetic parameter generation."
    ),

    "parameter_engine/parameter_mapper.py": python_stub(
        "Parameter-to-scenario mapping."
    ),

    "parameter_engine/parameter_validator.py": python_stub(
        "Parameter configuration validation."
    ),

    # ------------------------------------------------------
    # GENETIC ALGORITHM
    # ------------------------------------------------------

    "genetic_algorithm/population.py": python_stub(
        "Evolutionary population initialization and management."
    ),

    "genetic_algorithm/fitness.py": python_stub(
        "Evolutionary fitness evaluation."
    ),

    "genetic_algorithm/selection.py": python_stub(
        "Evolutionary parent selection."
    ),

    "genetic_algorithm/crossover.py": python_stub(
        "Parameter crossover operations."
    ),

    "genetic_algorithm/mutation.py": python_stub(
        "Parameter mutation operations."
    ),

    "genetic_algorithm/evolution_manager.py": python_stub(
        "Evolutionary workflow coordination."
    ),

    # ------------------------------------------------------
    # SCENARIO ENGINE
    # ------------------------------------------------------

    "scenario_engine/information_extractor.py": python_stub(
        "Structured information extraction from narratives."
    ),

    "scenario_engine/narrative_generator.py": python_stub(
        "Scenario narrative generation through Ollama."
    ),

    "scenario_engine/provenance_manager.py": python_stub(
        "Scenario provenance coordination."
    ),

    "scenario_engine/scenario_assembler.py": python_stub(
        "Scenario narrative and metadata assembly."
    ),

    "scenario_engine/scenario_corrector.py": python_stub(
        "Targeted scenario correction."
    ),

    "scenario_engine/scenario_generator.py": python_stub(
        "Scenario generation workflow coordination."
    ),

    "scenario_engine/scenario_manager.py": python_stub(
        "Scenario application operations."
    ),

    # ------------------------------------------------------
    # SIGNAL INTELLIGENCE
    # ------------------------------------------------------

    "signal_intelligence/scraper.py": python_stub(
        "External information collection and connector orchestration."
    ),

    "signal_intelligence/signal_extractor.py": python_stub(
        "Weak signal extraction."
    ),

    "signal_intelligence/signal_normalizer.py": python_stub(
        "Signal normalization."
    ),

    "signal_intelligence/duplicate_detector.py": python_stub(
        "Near-duplicate signal detection."
    ),

    "signal_intelligence/signal_classifier.py": python_stub(
        "Signal classification."
    ),

    "signal_intelligence/relevance_scorer.py": python_stub(
        "Signal relevance scoring."
    ),

    "signal_intelligence/signal_analyzer.py": python_stub(
        "Signal analysis."
    ),

    "signal_intelligence/trend_detector.py": python_stub(
        "Emerging trend detection."
    ),

    "signal_intelligence/signal_manager.py": python_stub(
        "Signal processing workflow coordination."
    ),

    # ------------------------------------------------------
    # SIGNAL CONNECTORS
    # ------------------------------------------------------

    "signal_intelligence/connectors/base.py": python_stub(
        "Base external information connector."
    ),

    "signal_intelligence/connectors/arxiv.py": python_stub(
        "arXiv research connector."
    ),

    "signal_intelligence/connectors/github.py": python_stub(
        "GitHub research connector."
    ),

    "signal_intelligence/connectors/huggingface.py": python_stub(
        "Hugging Face research connector."
    ),

    "signal_intelligence/connectors/feeds.py": python_stub(
        "RSS and Atom feed connector."
    ),

    # ------------------------------------------------------
    # VALIDATION
    # ------------------------------------------------------

    "validation/results.py": python_stub(
        "Shared validation result types."
    ),

    "validation/structural_validator.py": python_stub(
        "Structural scenario validation."
    ),

    "validation/semantic_validator.py": python_stub(
        "Semantic scenario validation."
    ),

    "validation/consistency_validator.py": python_stub(
        "Scenario consistency validation."
    ),

    "validation/validation_manager.py": python_stub(
        "Validation workflow coordination."
    ),

    # ------------------------------------------------------
    # DATABASE
    # ------------------------------------------------------

    "database/database.py": python_stub(
        "SQLite connection and transaction management."
    ),

    "database/schema.sql": (
        "-- OASIOS relational database schema.\n"
        "-- Implement according to docs/data_model.md.\n"
    ),

    "database/repositories/experiment_repository.py": python_stub(
        "Experiment persistence operations."
    ),

    "database/repositories/parameter_repository.py": python_stub(
        "Parameter persistence operations."
    ),

    "database/repositories/scenario_repository.py": python_stub(
        "Scenario persistence and validation history."
    ),

    "database/repositories/signal_repository.py": python_stub(
        "Signal persistence operations."
    ),

    "database/repositories/evolution_repository.py": python_stub(
        "Evolutionary persistence operations."
    ),

    # ------------------------------------------------------
    # ANALYSIS
    # ------------------------------------------------------

    "analysis/analysis_manager.py": python_stub(
        "Analytical workflow coordination."
    ),

    "analysis/comparative_analysis.py": python_stub(
        "Comparative scenario analysis."
    ),

    "analysis/diversity_analysis.py": python_stub(
        "Scenario diversity analysis."
    ),

    "analysis/evidence_analysis.py": python_stub(
        "Evidence-to-scenario analysis."
    ),

    "analysis/evolutionary_analysis.py": python_stub(
        "Evolutionary population analysis."
    ),

    "analysis/novelty_analysis.py": python_stub(
        "Scenario novelty analysis."
    ),

    "analysis/parameter_analysis.py": python_stub(
        "Parameter distribution analysis."
    ),

    # ------------------------------------------------------
    # INTERFACE
    # ------------------------------------------------------

    "interface/dashboard.py": python_stub(
        "Main Streamlit dashboard."
    ),

    "interface/analysis_view.py": python_stub(
        "Research analysis interface."
    ),

    "interface/evolution_view.py": python_stub(
        "Evolutionary population interface."
    ),

    "interface/experiment_view.py": python_stub(
        "Experiment management interface."
    ),

    "interface/scenario_view.py": python_stub(
        "Scenario exploration interface."
    ),

    "interface/signal_view.py": python_stub(
        "Signal intelligence interface."
    ),

    # ------------------------------------------------------
    # PROMPTS
    # ------------------------------------------------------

    "prompts/evidence_interpretation.txt": (
        "# Evidence interpretation prompt.\n"
    ),

    "prompts/information_extraction.txt": (
        "# Structured information extraction prompt.\n"
    ),

    "prompts/narrative_generation.txt": (
        "# Narrative generation prompt.\n"
    ),

    "prompts/parameter_generation.txt": (
        "# Parameter generation prompt.\n"
    ),

    "prompts/scenario_correction.txt": (
        "# Scenario correction prompt.\n"
    ),

    "prompts/scenario_generation.txt": (
        "# Scenario generation prompt.\n"
    ),

    "prompts/semantic_validation.txt": (
        "# Semantic validation prompt.\n"
    ),

    "prompts/speculative_narrative.txt": (
        "# Speculative narrative prompt.\n"
    ),

    "prompts/targeted_correction.txt": (
        "# Targeted correction prompt.\n"
    ),

    # ------------------------------------------------------
    # TESTS
    # ------------------------------------------------------

    "tests/conftest.py": (
        '"""Shared pytest fixtures."""\n'
    ),

    "tests/test_config_manager.py": python_stub(
        "Configuration manager tests."
    ),

    "tests/test_database.py": python_stub(
        "Database manager tests."
    ),

    "tests/test_experiment_execution.py": python_stub(
        "Experiment execution integration tests."
    ),

    "tests/test_experiment_repository.py": python_stub(
        "Experiment repository tests."
    ),

    "tests/test_experiments.py": python_stub(
        "Experiment application tests."
    ),

    "tests/test_evolution_repository.py": python_stub(
        "Evolution repository tests."
    ),

    "tests/test_genetic_algorithm.py": python_stub(
        "Genetic algorithm tests."
    ),

    "tests/test_logging_manager.py": python_stub(
        "Logging manager tests."
    ),

    "tests/test_narrative_generator.py": python_stub(
        "Narrative generator tests."
    ),

    "tests/test_ollama_client.py": python_stub(
        "Ollama client tests."
    ),

    "tests/test_parameter_repository.py": python_stub(
        "Parameter repository tests."
    ),

    "tests/test_parameters.py": python_stub(
        "Parameter engine tests."
    ),

    "tests/test_scenario_repository.py": python_stub(
        "Scenario repository tests."
    ),

    "tests/test_scenarios.py": python_stub(
        "Scenario engine tests."
    ),

    "tests/test_seed_propagation.py": python_stub(
        "Random seed propagation tests."
    ),

    "tests/test_signal_repository.py": python_stub(
        "Signal repository tests."
    ),

    "tests/test_signals.py": python_stub(
        "Signal intelligence tests."
    ),

    "tests/test_validation.py": python_stub(
        "Validation system tests."
    ),

    # ------------------------------------------------------
    # DOCUMENTATION
    # ------------------------------------------------------

    "docs/architecture.md": (
        "# OASIOS Architecture\n\n"
        "Component interactions and architectural decisions.\n"
        "See OASIOS_PROJECT_STRUCTURE.md.\n"
    ),

    "docs/data_model.md": (
        "# OASIOS Data Model\n\n"
        "Database schema, relationships and constraints.\n"
    ),

    "docs/development.md": (
        "# OASIOS Development\n\n"
        "Development workflow and coding conventions.\n"
    ),

    "docs/experiments.md": (
        "# OASIOS Experiments\n\n"
        "Experiment design and execution.\n"
    ),

    "docs/installation.md": (
        "# OASIOS Installation\n\n"
        "Installation and environment configuration.\n"
    ),

    "docs/methodology.md": (
        "# OASIOS Methodology\n\n"
        "Research methodology and scenario-generation principles.\n"
        "See OASIOS_PROJECT_CONTEXT.md.\n"
    ),

    "docs/testing.md": (
        "# OASIOS Testing\n\n"
        "Unit, repository, integration and end-to-end testing.\n"
    ),

    # ------------------------------------------------------
    # DEVELOPMENT UTILITIES
    # ------------------------------------------------------

    "audit_scenarios.py": python_stub(
        "Read-only scenario validation audit utility."
    ),

    "calibrate_validation.py": python_stub(
        "Reproducible scenario validation calibration utility."
    ),

    "project_structure_verifier.py": python_stub(
        "OASIOS project architecture verification utility."
    ),

    # ------------------------------------------------------
    # PLACEHOLDERS
    # ------------------------------------------------------

    "database/migrations/.gitkeep": (
        "# Database migration directory.\n"
    ),

    "data/raw/.gitkeep": "",
    "data/processed/.gitkeep": "",
    "data/exports/.gitkeep": "",
    "data/backups/.gitkeep": "",

    "logs/.gitkeep": "",
    "reports/.gitkeep": "",

}


# ==========================================================
# PACKAGE DEFINITIONS
# ==========================================================

PACKAGES = [

    "core",

    "parameter_engine",

    "genetic_algorithm",

    "scenario_engine",

    "signal_intelligence",

    "signal_intelligence/connectors",

    "validation",

    "database",

    "database/repositories",

    "analysis",

    "interface",

]


# ==========================================================
# DIRECTORY DEFINITIONS
# ==========================================================

DIRECTORIES = [

    "config",
    "config/schemas",

    "core",

    "data",
    "data/raw",
    "data/processed",
    "data/exports",
    "data/backups",

    "database",
    "database/migrations",
    "database/repositories",

    "docs",

    "genetic_algorithm",

    "interface",

    "logs",

    "analysis",

    "parameter_engine",

    "prompts",

    "reports",

    "scenario_engine",

    "signal_intelligence",
    "signal_intelligence/connectors",

    "tests",
    "tests/integration",

    "validation",

]


# ==========================================================
# PROJECT GENERATOR
# ==========================================================

class OASIOSProjectGenerator:
    """Creates and verifies the OASIOS project architecture."""

    def __init__(
        self,
        root: Path,
        overwrite: bool = False,
        dry_run: bool = False,
    ):

        self.root = root.expanduser().resolve()

        self.overwrite = overwrite
        self.dry_run = dry_run

        self.stats = {
            "files_created": 0,
            "files_skipped": 0,
            "files_overwritten": 0,
            "directories_created": 0,
            "errors": 0,
        }

        self.start_time = None

    # ------------------------------------------------------
    # PATH SAFETY
    # ------------------------------------------------------

    def safe_path(self, relative_path):
        """Resolve a project-relative path without escaping root."""

        relative = PurePosixPath(str(relative_path))

        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(
                f"Unsafe project-relative path: {relative_path}"
            )

        path = self.root.joinpath(*relative.parts)

        if not path.resolve().is_relative_to(self.root):
            raise ValueError(
                f"Path escapes project root: {relative_path}"
            )

        return path

    # ------------------------------------------------------
    # DIRECTORY CREATION
    # ------------------------------------------------------

    def create_directory(self, relative_path=""):
        """Create a directory if it does not exist."""

        path = self.safe_path(relative_path) if relative_path else self.root

        if path.exists():

            if not path.is_dir():
                raise FileExistsError(
                    f"Expected directory: {path}"
                )

            return

        if self.dry_run:

            print(f"[DRY RUN] DIRECTORY {relative_path or '.'}")

            return

        path.mkdir(parents=True, exist_ok=True)

        self.stats["directories_created"] += 1

        print(f"[DIRECTORY] {relative_path or '.'}")

    # ------------------------------------------------------
    # FILE CONTENT SERIALIZATION
    # ------------------------------------------------------

    @staticmethod
    def serialize_content(content):
        """Convert supported content into UTF-8 text."""

        if isinstance(content, dict):
            return (
                json.dumps(
                    content,
                    indent=4,
                    ensure_ascii=False,
                )
                + "\n"
            )

        if not isinstance(content, str):
            raise TypeError(
                "File content must be a string or dictionary."
            )

        return content

    # ------------------------------------------------------
    # FILE CREATION
    # ------------------------------------------------------

    def create_file(self, relative_path, content):
        """Create a file while preserving existing work."""

        path = self.safe_path(relative_path)

        if path.exists() and not path.is_file():

            raise FileExistsError(
                f"Expected a regular file: {path}"
            )

        if path.is_file() and not self.overwrite:

            self.stats["files_skipped"] += 1

            print(f"[SKIPPED] {relative_path}")

            return

        serialized = self.serialize_content(content)

        if self.dry_run:

            print(f"[DRY RUN] FILE {relative_path}")

            return

        path.parent.mkdir(parents=True, exist_ok=True)

        if path.exists():

            self.stats["files_overwritten"] += 1

            action = "OVERWRITTEN"

        else:

            self.stats["files_created"] += 1

            action = "CREATED"

        path.write_text(
            serialized,
            encoding=ENCODING,
        )

        print(f"[{action}] {relative_path}")

    # ------------------------------------------------------
    # PACKAGE INITIALIZATION
    # ------------------------------------------------------

    def create_packages(self):
        """Initialize Python packages."""

        for package in PACKAGES:

            relative_path = f"{package}/__init__.py"

            self.create_file(
                relative_path,
                '"""OASIOS Python package."""\n',
            )

    # ------------------------------------------------------
    # EXPECTED FILES
    # ------------------------------------------------------

    @staticmethod
    def expected_files():
        """Return all expected scaffold files."""

        files = set(FILES.keys())

        for package in PACKAGES:

            files.add(f"{package}/__init__.py")

        return sorted(files)

    # ------------------------------------------------------
    # JSON VALIDATION
    # ------------------------------------------------------

    def validate_json_templates(self):
        """Validate JSON templates before filesystem changes."""

        invalid = []

        for relative_path, content in FILES.items():

            if not relative_path.endswith(".json"):
                continue

            try:

                serialized = self.serialize_content(content)

                json.loads(serialized)

            except (ValueError, TypeError, json.JSONDecodeError):

                invalid.append(relative_path)

        return invalid

    # ------------------------------------------------------
    # PROJECT GENERATION
    # ------------------------------------------------------

    def create_project(self):
        """Generate the OASIOS project structure."""

        self.start_time = perf_counter()

        print("\n" + "=" * 65)
        print("OASIOS PROJECT STRUCTURE GENERATOR")
        print("=" * 65)

        print(f"\nProject: {PROJECT_NAME}")
        print(f"Version: {PROJECT_VERSION}")
        print(f"Root: {self.root}")

        # Validate templates before modifying the filesystem.

        invalid_templates = self.validate_json_templates()

        if invalid_templates:

            raise ValueError(
                f"Invalid JSON templates: {invalid_templates}"
            )

        # Create root directory.

        self.create_directory()

        # Create required directories.

        for directory in DIRECTORIES:

            self.create_directory(directory)

        # Create project files.

        for relative_path, content in FILES.items():

            self.create_file(relative_path, content)

        # Initialize packages.

        self.create_packages()

        # Verify generated architecture.

        if not self.dry_run:

            self.verify_project()

        self.print_summary()

    # ------------------------------------------------------
    # PROJECT VERIFICATION
    # ------------------------------------------------------

    def verify_project(self):
        """Verify files, directories, JSON and Python packages."""

        print("\n" + "=" * 65)
        print("OASIOS PROJECT STRUCTURE VERIFICATION")
        print("=" * 65)

        missing_files = []
        missing_directories = []
        invalid_json = []
        missing_packages = []

        # Check files.

        for relative_path in self.expected_files():

            path = self.safe_path(relative_path)

            if not path.is_file():

                missing_files.append(relative_path)

        # Check directories.

        for relative_path in DIRECTORIES:

            path = self.safe_path(relative_path)

            if not path.is_dir():

                missing_directories.append(relative_path)

        # Validate actual JSON files.

        for relative_path in FILES:

            if not relative_path.endswith(".json"):
                continue

            path = self.safe_path(relative_path)

            if not path.is_file():
                continue

            try:

                json.loads(
                    path.read_text(encoding=ENCODING)
                )

            except (json.JSONDecodeError, OSError):

                invalid_json.append(relative_path)

        # Verify Python packages.

        for package in PACKAGES:

            init_file = self.safe_path(
                f"{package}/__init__.py"
            )

            if not init_file.is_file():

                missing_packages.append(package)

        # Report failures.

        for item in missing_files:

            print(f"[MISSING FILE] {item}")

        for item in missing_directories:

            print(f"[MISSING DIRECTORY] {item}")

        for item in invalid_json:

            print(f"[INVALID JSON] {item}")

        for item in missing_packages:

            print(f"[INVALID PACKAGE] {item}")

        success = not any([
            missing_files,
            missing_directories,
            invalid_json,
            missing_packages,
        ])

        if success:

            print("\n[SUCCESS] Architecture verification passed.")

        else:

            print("\n[FAILED] Architecture verification failed.")

        return success

    # ------------------------------------------------------
    # SUMMARY
    # ------------------------------------------------------

    def print_summary(self):
        """Display execution statistics."""

        elapsed = (
            perf_counter() - self.start_time
            if self.start_time is not None
            else 0
        )

        print("\n" + "=" * 65)
        print("OASIOS GENERATION SUMMARY")
        print("=" * 65)

        print(f"Project root       : {self.root}")

        print(f"Files created      : {self.stats['files_created']}")

        print(f"Files overwritten  : {self.stats['files_overwritten']}")

        print(f"Files skipped      : {self.stats['files_skipped']}")

        print(
            f"Directories created: "
            f"{self.stats['directories_created']}"
        )

        print(f"Errors             : {self.stats['errors']}")

        print(f"Execution time     : {elapsed:.3f} seconds")

        print(
            f"Timestamp          : "
            f"{datetime.now(timezone.utc).isoformat()}"
        )

        if self.dry_run:

            print("\nDRY RUN: No filesystem modifications performed.")

        print("=" * 65)

    # ------------------------------------------------------
    # VERIFICATION ONLY
    # ------------------------------------------------------

    def verify_only(self):
        """Verify an existing project without modifying it."""

        self.start_time = perf_counter()

        print("\nOASIOS PROJECT VERIFICATION ONLY")

        print(f"Project root: {self.root}")

        if not self.root.is_dir():

            print("[ERROR] Project directory does not exist.")

            return False

        return self.verify_project()


# ==========================================================
# COMMAND-LINE INTERFACE
# ==========================================================

def main():

    parser = argparse.ArgumentParser(
        description=(
            "OASIOS project scaffolding and verification utility."
        )
    )

    parser.add_argument(
        "--root",
        type=Path,
        default=PROJECT_ROOT,
        help="OASIOS project root directory.",
    )

    parser.add_argument(
        "--overwrite",
        action="store_true",
        help=(
            "Overwrite existing files managed by this generator. "
            "Root-level project documentation is not managed."
        ),
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview generation without modifying files.",
    )

    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Verify the existing project without creating files.",
    )

    args = parser.parse_args()

    if args.verify_only and (args.overwrite or args.dry_run):

        parser.error(
            "--verify-only cannot be combined with "
            "--overwrite or --dry-run."
        )

    generator = OASIOSProjectGenerator(
        root=args.root,
        overwrite=args.overwrite,
        dry_run=args.dry_run,
    )

    try:

        if args.verify_only:

            success = generator.verify_only()

            return 0 if success else 1

        generator.create_project()

        return 0

    except (OSError, ValueError, TypeError) as error:

        generator.stats["errors"] += 1

        print("\n" + "=" * 65)
        print("OASIOS GENERATION ERROR")
        print("=" * 65)

        print(f"Error: {error}")

        print("=" * 65)

        return 1


# ==========================================================
# MAIN EXECUTION
# ==========================================================

if __name__ == "__main__":

    sys.exit(main())
