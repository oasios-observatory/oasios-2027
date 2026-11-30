import logging
import time

import pytest

from core.logging_manager import LoggingManager


@pytest.fixture
def logging_environment(tmp_path):
    log_directory = tmp_path / "logs"
    manager = LoggingManager(
        log_directory=log_directory,
        log_level=logging.DEBUG,
        console_logging=False,
        max_bytes=1024,
        backup_count=2,
    )

    yield manager

    manager.close()


def test_logger_initialization(logging_environment):
    manager = logging_environment

    assert len(manager.loggers) == 4
    assert "application" in manager.loggers
    assert "inference" in manager.loggers
    assert "validation" in manager.loggers
    assert "experiments" in manager.loggers


def test_log_directory_creation(logging_environment):
    manager = logging_environment

    assert manager.log_directory.exists()
    assert manager.log_directory.is_dir()


def test_log_file_creation(logging_environment):
    manager = logging_environment
    manager.info("Test application message.")

    for handler in manager.get_logger().handlers:
        handler.flush()

    assert (manager.log_directory / "oasios.log").exists()


def test_separate_logging_channels(logging_environment):
    manager = logging_environment

    manager.log_inference(
        model="test-model",
        duration=1.5,
    )
    manager.log_validation(
        entity_id="SCN-001",
        validation_type="STRUCTURAL",
        status="PASSED",
    )
    manager.log_experiment(
        experiment_id="EXP-001",
        event="STARTED",
    )

    for logger in manager.loggers.values():
        for handler in logger.handlers:
            handler.flush()

    assert (manager.log_directory / "inference.log").exists()
    assert (manager.log_directory / "validation.log").exists()
    assert (manager.log_directory / "experiments.log").exists()


def test_console_logging_disabled(tmp_path):
    manager = LoggingManager(
        log_directory=tmp_path / "logs",
        console_logging=False,
    )

    try:
        for logger in manager.loggers.values():
            assert all(
                not isinstance(handler, logging.StreamHandler)
                or isinstance(handler, logging.FileHandler)
                for handler in logger.handlers
            )
    finally:
        manager.close()


def test_console_logging_enabled(tmp_path):
    manager = LoggingManager(
        log_directory=tmp_path / "logs",
        console_logging=True,
    )

    try:
        logger = manager.get_logger()

        assert any(
            isinstance(handler, logging.StreamHandler)
            and not isinstance(handler, logging.FileHandler)
            for handler in logger.handlers
        )
    finally:
        manager.close()


def test_handler_initialization(tmp_path):
    manager = LoggingManager(
        log_directory=tmp_path / "logs",
        console_logging=False,
    )

    try:
        for logger in manager.loggers.values():
            assert len(logger.handlers) == 1
    finally:
        manager.close()


def test_independent_manager_instances(tmp_path):
    manager_one = LoggingManager(
        log_directory=tmp_path / "logs_one",
        console_logging=False,
    )
    manager_two = LoggingManager(
        log_directory=tmp_path / "logs_two",
        console_logging=False,
    )

    try:
        logger_one = manager_one.get_logger()
        logger_two = manager_two.get_logger()

        assert logger_one is not logger_two
        assert logger_one.handlers[0] is not logger_two.handlers[0]
    finally:
        manager_one.close()
        manager_two.close()


def test_inference_logging(logging_environment):
    manager = logging_environment

    manager.log_inference(
        model="qwen2.5:3b",
        duration=2.5,
        status="SUCCESS",
        experiment_id="EXP-001",
    )

    logger = manager.get_logger("inference")
    for handler in logger.handlers:
        handler.flush()

    content = (
        manager.log_directory / "inference.log"
    ).read_text(encoding="utf-8")

    assert "qwen2.5:3b" in content
    assert "EXP-001" in content
    assert "SUCCESS" in content
    assert "2.500 seconds" in content


def test_validation_logging(logging_environment):
    manager = logging_environment

    manager.log_validation(
        entity_id="SCN-001",
        validation_type="STRUCTURAL",
        status="PASSED",
        details="Schema validated.",
    )

    logger = manager.get_logger("validation")
    for handler in logger.handlers:
        handler.flush()

    content = (
        manager.log_directory / "validation.log"
    ).read_text(encoding="utf-8")

    assert "SCN-001" in content
    assert "STRUCTURAL" in content
    assert "PASSED" in content


def test_experiment_logging(logging_environment):
    manager = logging_environment

    manager.log_experiment(
        experiment_id="EXP-001",
        event="INITIALIZED",
        details="Test experiment.",
    )

    logger = manager.get_logger("experiments")
    for handler in logger.handlers:
        handler.flush()

    content = (
        manager.log_directory / "experiments.log"
    ).read_text(encoding="utf-8")

    assert "EXP-001" in content
    assert "INITIALIZED" in content


def test_execution_tracking(logging_environment):
    manager = logging_environment

    with manager.track_execution("test_operation"):
        time.sleep(0.01)

    logger = manager.get_logger()
    for handler in logger.handlers:
        handler.flush()

    content = (
        manager.log_directory / "oasios.log"
    ).read_text(encoding="utf-8")

    assert "STARTED" in content
    assert "COMPLETED" in content
    assert "test_operation" in content


def test_execution_tracking_exception(logging_environment):
    manager = logging_environment

    with pytest.raises(ValueError):
        with manager.track_execution("failing_operation"):
            raise ValueError("Test failure.")

    logger = manager.get_logger()
    for handler in logger.handlers:
        handler.flush()

    content = (
        manager.log_directory / "oasios.log"
    ).read_text(encoding="utf-8")

    assert "FAILED" in content
    assert "failing_operation" in content
    assert "Test failure." in content


def test_inference_tracking(logging_environment):
    manager = logging_environment

    with manager.track_inference(
        model="test-model",
        experiment_id="EXP-001",
    ):
        time.sleep(0.01)

    content = (
        manager.log_directory / "inference.log"
    ).read_text(encoding="utf-8")

    assert "test-model" in content
    assert "SUCCESS" in content


def test_inference_tracking_exception(logging_environment):
    manager = logging_environment

    with pytest.raises(RuntimeError):
        with manager.track_inference("test-model"):
            raise RuntimeError("Inference failed.")

    content = (
        manager.log_directory / "inference.log"
    ).read_text(encoding="utf-8")

    assert "FAILED" in content


def test_log_rotation(tmp_path):
    manager = LoggingManager(
        log_directory=tmp_path / "logs",
        console_logging=False,
        max_bytes=200,
        backup_count=2,
    )

    try:
        logger = manager.get_logger()

        for _ in range(30):
            logger.info("X" * 100)

        for handler in logger.handlers:
            handler.flush()

        rotated_files = list(
            manager.log_directory.glob("oasios.log.*")
        )

        assert len(rotated_files) > 0
        assert len(rotated_files) <= 2
    finally:
        manager.close()


def test_unknown_logger_raises_error(logging_environment):
    manager = logging_environment

    with pytest.raises(ValueError):
        manager.get_logger("unknown")


def test_invalid_log_level_raises_error(tmp_path):
    with pytest.raises(ValueError):
        LoggingManager(
            log_directory=tmp_path / "logs",
            log_level="INVALID",
            console_logging=False,
        )


def test_invalid_rotation_configuration(tmp_path):
    with pytest.raises(ValueError):
        LoggingManager(
            log_directory=tmp_path / "logs",
            max_bytes=0,
        )


def test_close(logging_environment):
    manager = logging_environment
    manager.close()

    assert manager._closed is True

    for logger in manager.loggers.values():
        assert len(logger.handlers) == 0


def test_repeated_close(logging_environment):
    manager = logging_environment

    manager.close()
    manager.close()

    assert manager._closed is True


def test_logger_access_after_close(logging_environment):
    manager = logging_environment
    manager.close()

    with pytest.raises(RuntimeError):
        manager.get_logger()


def test_context_manager(tmp_path):
    log_directory = tmp_path / "logs"

    with LoggingManager(
        log_directory=log_directory,
        console_logging=False,
    ) as manager:
        manager.info("Context manager test.")
        assert not manager._closed

    assert manager._closed
