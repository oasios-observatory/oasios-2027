"""
OASIOS - Logging Manager
============================================================

Centralized logging infrastructure for OASIOS.

Responsibilities:
    - Configure application logging.
    - Maintain separate logging channels.
    - Support console and rotating file handlers.
    - Integrate with ConfigManager.
    - Track execution duration.
    - Track Ollama inference latency.
    - Record validation events.
    - Record experiment execution events.
    - Prevent duplicate logging handlers.
    - Support safe initialization and shutdown.

Log files:
    - oasios.log
    - inference.log
    - validation.log
    - experiments.log

Dependencies:
    Python standard library.
    OASIOS ConfigManager.

============================================================
"""

import logging
import time

from contextlib import contextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Iterator, Optional, Union


# ==========================================================
# DEFAULT CONFIGURATION
# ==========================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

LOG_DIRECTORY = PROJECT_ROOT / "logs"

DEFAULT_LOG_LEVEL = logging.INFO

DEFAULT_MAX_BYTES = 5 * 1024 * 1024  # 5 MB

DEFAULT_BACKUP_COUNT = 3

LOG_FORMAT = (
    "%(asctime)s | "
    "%(levelname)-8s | "
    "%(name)s | "
    "%(message)s"
)

DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

LOG_FILES = {
    "application": "oasios.log",
    "inference": "inference.log",
    "validation": "validation.log",
    "experiments": "experiments.log",
}


# ==========================================================
# LOGGING MANAGER
# ==========================================================

class LoggingManager:
    """
    Centralized logging manager for OASIOS.

    Each manager instance maintains independent loggers.

    Configuration can be supplied directly or through
    the centralized ConfigManager.
    """

    def __init__(
        self,
        log_directory: Optional[Union[str, Path]] = None,
        log_level: Optional[Union[int, str]] = None,
        console_logging: Optional[bool] = None,
        config_manager=None,
        max_bytes: Optional[int] = None,
        backup_count: Optional[int] = None,
    ) -> None:

        self.config_manager = config_manager

        # --------------------------------------------------
        # Resolve configuration
        # --------------------------------------------------

        configured_directory = self._get_config(
            "logging.directory",
            str(LOG_DIRECTORY),
        )

        configured_level = self._get_config(
            "logging.level",
            "INFO",
        )

        configured_console = self._get_config(
            "logging.console_logging",
            True,
        )

        configured_max_bytes = self._get_config(
            "logging.max_bytes",
            DEFAULT_MAX_BYTES,
        )

        configured_backup_count = self._get_config(
            "logging.backup_count",
            DEFAULT_BACKUP_COUNT,
        )

        self.log_directory = Path(
            log_directory
            if log_directory is not None
            else configured_directory
        ).expanduser().resolve()

        self.log_level = self._resolve_log_level(
            log_level
            if log_level is not None
            else configured_level
        )

        self.console_logging = (
            console_logging
            if console_logging is not None
            else bool(configured_console)
        )

        self.max_bytes = int(
            max_bytes
            if max_bytes is not None
            else configured_max_bytes
        )

        self.backup_count = int(
            backup_count
            if backup_count is not None
            else configured_backup_count
        )

        if self.max_bytes <= 0:
            raise ValueError("max_bytes must be greater than zero.")

        if self.backup_count < 0:
            raise ValueError("backup_count cannot be negative.")

        # --------------------------------------------------
        # Internal state
        # --------------------------------------------------

        self.loggers: dict[str, logging.Logger] = {}

        self._handlers: list[logging.Handler] = []

        self._closed = False

        # Each instance gets its own logger namespace.
        # This prevents different manager instances from
        # interfering with each other's handlers.

        self._logger_namespace = (
            f"oasios.manager_{id(self)}"
        )

        self._initialize_logging()

    # ======================================================
    # CONFIGURATION ACCESS
    # ======================================================

    def _get_config(
            self,
            key: str,
            default=None,
    ):
        """
        Retrieve configuration through ConfigManager.

        Returns the default if the configuration manager
        is unavailable or the requested value is missing.
        """

        if self.config_manager is None:
            return default

        return self.config_manager.get(
            key,
            default,
        )

    @staticmethod
    def _resolve_log_level(
        level: Union[int, str],
    ) -> int:
        """
        Convert a logging level name or integer
        into a valid logging level.
        """

        if isinstance(level, int):
            if level < 0:
                raise ValueError("Invalid logging level.")

            return level

        if isinstance(level, str):

            resolved = logging.getLevelName(
                level.upper()
            )

            if isinstance(resolved, int):
                return resolved

        raise ValueError(
            f"Invalid logging level: {level}"
        )

    # ======================================================
    # INITIALIZATION
    # ======================================================

    def _initialize_logging(self) -> None:
        """
        Create the logging directory and initialize
        all configured logging channels.
        """

        self.log_directory.mkdir(
            parents=True,
            exist_ok=True,
        )

        for logger_name, filename in LOG_FILES.items():

            logger = self._create_logger(
                logger_name,
                filename,
            )

            self.loggers[logger_name] = logger

    # ======================================================
    # LOGGER CREATION
    # ======================================================

    def _create_logger(
        self,
        logger_name: str,
        filename: str,
    ) -> logging.Logger:
        """
        Create an independent logger with rotating
        file logging and optional console logging.
        """

        full_logger_name = (
            f"{self._logger_namespace}.{logger_name}"
        )

        logger = logging.getLogger(
            full_logger_name
        )

        logger.setLevel(self.log_level)

        logger.propagate = False

        formatter = logging.Formatter(
            fmt=LOG_FORMAT,
            datefmt=DATE_FORMAT,
        )

        # --------------------------------------------------
        # Rotating file handler
        # --------------------------------------------------

        file_path = self.log_directory / filename

        file_handler = RotatingFileHandler(
            filename=file_path,
            maxBytes=self.max_bytes,
            backupCount=self.backup_count,
            encoding="utf-8",
        )

        file_handler.setLevel(self.log_level)

        file_handler.setFormatter(formatter)

        logger.addHandler(file_handler)

        self._handlers.append(file_handler)

        # --------------------------------------------------
        # Console handler
        # --------------------------------------------------

        if self.console_logging:

            console_handler = logging.StreamHandler()

            console_handler.setLevel(self.log_level)

            console_handler.setFormatter(formatter)

            logger.addHandler(console_handler)

            self._handlers.append(console_handler)

        return logger

    # ======================================================
    # LOGGER ACCESS
    # ======================================================

    def get_logger(
        self,
        logger_name: str = "application",
    ) -> logging.Logger:
        """
        Retrieve a configured logger.

        Available channels:
            application
            inference
            validation
            experiments
        """

        if self._closed:
            raise RuntimeError(
                "LoggingManager has been closed."
            )

        if logger_name not in self.loggers:

            raise ValueError(
                f"Unknown logger: {logger_name}. "
                f"Available loggers: {list(self.loggers)}"
            )

        return self.loggers[logger_name]

    # ======================================================
    # GENERAL LOGGING
    # ======================================================

    def info(self, message: str) -> None:

        self.get_logger("application").info(message)

    def warning(self, message: str) -> None:

        self.get_logger("application").warning(message)

    def error(self, message: str) -> None:

        self.get_logger("application").error(message)

    def debug(self, message: str) -> None:

        self.get_logger("application").debug(message)

    def critical(self, message: str) -> None:

        self.get_logger("application").critical(message)

    # ======================================================
    # INFERENCE LOGGING
    # ======================================================

    def log_inference(
        self,
        model: str,
        duration: float,
        status: str = "SUCCESS",
        experiment_id: Optional[str] = None,
    ) -> None:
        """
        Record local LLM inference performance.
        """

        logger = self.get_logger("inference")

        logger.info(
            "MODEL=%s | EXPERIMENT=%s | "
            "STATUS=%s | LATENCY=%.3f seconds",
            model,
            experiment_id or "N/A",
            status,
            duration,
        )

    # ======================================================
    # VALIDATION LOGGING
    # ======================================================

    def log_validation(
        self,
        entity_id: str,
        validation_type: str,
        status: str,
        details: str = "",
    ) -> None:
        """
        Record parameter or scenario validation results.
        """

        logger = self.get_logger("validation")

        logger.info(
            "ENTITY=%s | TYPE=%s | STATUS=%s | DETAILS=%s",
            entity_id,
            validation_type,
            status,
            details,
        )

    # ======================================================
    # EXPERIMENT LOGGING
    # ======================================================

    def log_experiment(
        self,
        experiment_id: str,
        event: str,
        details: str = "",
    ) -> None:
        """
        Record experiment lifecycle events.
        """

        logger = self.get_logger("experiments")

        logger.info(
            "EXPERIMENT=%s | EVENT=%s | DETAILS=%s",
            experiment_id,
            event,
            details,
        )

    # ======================================================
    # EXECUTION TIME TRACKING
    # ======================================================

    @contextmanager
    def track_execution(
        self,
        operation: str,
        logger_name: str = "application",
    ) -> Iterator[None]:
        """
        Measure execution duration.

        Exceptions are logged and re-raised.

        Example:

            with manager.track_execution(
                "scenario_generation"
            ):
                generate_scenario()
        """

        logger = self.get_logger(logger_name)

        start_time = time.perf_counter()

        logger.info(
            "STARTED | OPERATION=%s",
            operation,
        )

        try:

            yield

        except Exception:

            duration = time.perf_counter() - start_time

            logger.exception(
                "FAILED | OPERATION=%s | DURATION=%.3f seconds",
                operation,
                duration,
            )

            raise

        else:

            duration = time.perf_counter() - start_time

            logger.info(
                "COMPLETED | OPERATION=%s | DURATION=%.3f seconds",
                operation,
                duration,
            )

    # ======================================================
    # INFERENCE TIME TRACKING
    # ======================================================

    @contextmanager
    def track_inference(
        self,
        model: str,
        experiment_id: Optional[str] = None,
    ) -> Iterator[None]:
        """
        Measure Ollama inference latency.

        Both successful and failed requests are recorded.

        Example:

            with manager.track_inference(
                "qwen2.5:3b",
                experiment_id="EXP-001",
            ):
                response = ollama.generate(...)
        """

        start_time = time.perf_counter()

        status = "SUCCESS"

        try:

            yield

        except Exception:

            status = "FAILED"

            raise

        finally:

            duration = time.perf_counter() - start_time

            self.log_inference(
                model=model,
                duration=duration,
                status=status,
                experiment_id=experiment_id,
            )

    # ======================================================
    # LOGGING SHUTDOWN
    # ======================================================

    def close(self) -> None:
        """
        Flush and close all handlers owned by this manager.

        Safe to call multiple times.
        """

        if self._closed:
            return

        for logger in self.loggers.values():

            for handler in logger.handlers[:]:

                logger.removeHandler(handler)

                try:
                    handler.flush()

                finally:
                    handler.close()

        self._handlers.clear()

        self._closed = True

    # ======================================================
    # CONTEXT MANAGER SUPPORT
    # ======================================================

    def __enter__(self):

        if self._closed:
            raise RuntimeError(
                "Cannot reuse a closed LoggingManager."
            )

        return self

    def __exit__(
        self,
        exc_type,
        exc_value,
        traceback,
    ):

        self.close()

        return False


# ==========================================================
# GLOBAL LOGGING INSTANCE
# ==========================================================

logging_manager = LoggingManager()


# ==========================================================
# CONVENIENCE ACCESS
# ==========================================================

def get_logger(
    logger_name: str = "application",
) -> logging.Logger:
    """
    Retrieve a logger from the global logging manager.
    """

    return logging_manager.get_logger(logger_name)


# ==========================================================
# MODULE TEST
# ==========================================================

if __name__ == "__main__":

    print("\nOASIOS Logging Manager Test")
    print("=" * 50)

    manager = LoggingManager()

    try:

        manager.info(
            "OASIOS logging system initialized."
        )

        manager.warning(
            "Example warning message."
        )

        manager.debug(
            "Example debug message."
        )

        manager.log_experiment(
            experiment_id="EXP-001",
            event="INITIALIZED",
            details="Test experiment created.",
        )

        manager.log_validation(
            entity_id="SCN-001",
            validation_type="STRUCTURAL",
            status="PASSED",
            details="Scenario schema validated.",
        )

        with manager.track_execution(
            "test_scenario_generation"
        ):
            time.sleep(1)

        with manager.track_inference(
            model="qwen2.5:3b",
            experiment_id="EXP-001",
        ):
            time.sleep(2)

        print("\nLogging test completed.")

        print(
            f"Log directory: {manager.log_directory}"
        )

    finally:

        manager.close()
