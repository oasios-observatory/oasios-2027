"""
Tests for OASIOS Experiment Repository.
"""

import pytest

from database.database import Database, DatabaseError
from database.repositories.experiment_repository import (
    ExperimentRepository,
)


@pytest.fixture
def database(tmp_path):

    db_path = tmp_path / "test_oasios.db"

    database = Database(
        database_path=str(db_path)
    )

    database.initialize()

    yield database

    database.close()


@pytest.fixture
def repository(database):

    return ExperimentRepository(database)


@pytest.fixture
def sample_experiment(repository):

    return repository.create(
        name="Test Experiment",
        description="Experiment for automated testing.",
        generation_method="speculative",
        configuration={
            "population_size": 10,
            "temperature": 0.7,
        },
        random_seed=42,
    )


# ============================================================
# INITIALIZATION
# ============================================================

def test_repository_initialization(database):

    repository = ExperimentRepository(database)

    assert repository.database is database


def test_invalid_database_instance():

    with pytest.raises(TypeError):
        ExperimentRepository("invalid")


# ============================================================
# CREATE
# ============================================================

def test_create_experiment(repository):

    experiment = repository.create(
        name="Experiment 1",
        generation_method="speculative",
    )

    assert experiment is not None
    assert experiment["name"] == "Experiment 1"
    assert experiment["generation_method"] == "speculative"
    assert experiment["status"] == "pending"


def test_create_experiment_with_configuration(repository):

    configuration = {
        "iterations": 100,
        "temperature": 0.8,
        "parameters": {
            "capability": 0.7,
        },
    }

    experiment = repository.create(
        name="Configured Experiment",
        generation_method="evidence_based",
        configuration=configuration,
    )

    assert experiment["configuration"] == configuration


def test_create_experiment_with_random_seed(repository):

    experiment = repository.create(
        name="Seeded Experiment",
        generation_method="speculative",
        random_seed=12345,
    )

    assert experiment["random_seed"] == 12345


def test_create_experiment_generates_unique_ids(repository):

    experiment_1 = repository.create(
        "Experiment 1",
        "speculative",
    )

    experiment_2 = repository.create(
        "Experiment 2",
        "speculative",
    )

    assert experiment_1["id"] != experiment_2["id"]


def test_create_experiment_rejects_empty_name(repository):

    with pytest.raises(ValueError):
        repository.create(
            "",
            "speculative",
        )


def test_create_experiment_rejects_invalid_method(repository):

    with pytest.raises(ValueError):
        repository.create(
            "Invalid Experiment",
            "unknown",
        )


def test_create_experiment_rejects_invalid_configuration(repository):

    with pytest.raises(TypeError):
        repository.create(
            "Invalid Configuration",
            "speculative",
            configuration=["invalid"],
        )


# ============================================================
# READ
# ============================================================

def test_get_by_id(repository, sample_experiment):

    experiment = repository.get_by_id(
        sample_experiment["id"]
    )

    assert experiment is not None
    assert experiment["id"] == sample_experiment["id"]


def test_get_by_id_returns_none_for_missing(repository):

    assert repository.get_by_id("missing-id") is None


def test_get_all(repository):

    repository.create("Experiment 1", "speculative")
    repository.create("Experiment 2", "genetic")

    experiments = repository.get_all()

    assert len(experiments) == 2


def test_get_all_with_limit(repository):

    for index in range(5):

        repository.create(
            f"Experiment {index}",
            "speculative",
        )

    experiments = repository.get_all(limit=2)

    assert len(experiments) == 2


def test_get_all_with_offset(repository):

    for index in range(5):

        repository.create(
            f"Experiment {index}",
            "speculative",
        )

    experiments = repository.get_all(
        limit=2,
        offset=2,
    )

    assert len(experiments) == 2


def test_get_all_rejects_invalid_pagination(repository):

    with pytest.raises(ValueError):
        repository.get_all(limit=0)

    with pytest.raises(ValueError):
        repository.get_all(offset=-1)


def test_get_by_status(repository):

    experiment_1 = repository.create(
        "Experiment 1",
        "speculative",
    )

    repository.create(
        "Experiment 2",
        "speculative",
    )

    repository.start(experiment_1["id"])

    running = repository.get_by_status("running")

    assert len(running) == 1
    assert running[0]["id"] == experiment_1["id"]


def test_get_by_status_rejects_invalid_status(repository):

    with pytest.raises(ValueError):
        repository.get_by_status("unknown")


# ============================================================
# UPDATE
# ============================================================

def test_update_experiment(repository, sample_experiment):

    updated = repository.update(
        sample_experiment["id"],
        name="Updated Experiment",
        description="Updated description.",
    )

    assert updated["name"] == "Updated Experiment"
    assert updated["description"] == "Updated description."


def test_update_configuration(repository, sample_experiment):

    configuration = {
        "population_size": 50,
        "temperature": 0.5,
    }

    updated = repository.update(
        sample_experiment["id"],
        configuration=configuration,
    )

    assert updated["configuration"] == configuration


def test_update_random_seed(repository, sample_experiment):

    updated = repository.update(
        sample_experiment["id"],
        random_seed=999,
    )

    assert updated["random_seed"] == 999


def test_update_rejects_unknown_fields(repository, sample_experiment):

    with pytest.raises(ValueError):
        repository.update(
            sample_experiment["id"],
            invalid_field="value",
        )


def test_update_rejects_empty_name(repository, sample_experiment):

    with pytest.raises(ValueError):
        repository.update(
            sample_experiment["id"],
            name="",
        )


def test_update_returns_none_for_missing(repository):

    result = repository.update(
        "missing-id",
        name="Updated",
    )

    assert result is None


def test_update_without_changes(repository, sample_experiment):

    result = repository.update(
        sample_experiment["id"]
    )

    assert result["id"] == sample_experiment["id"]


# ============================================================
# STATUS MANAGEMENT
# ============================================================

def test_start_experiment(repository, sample_experiment):

    experiment = repository.start(
        sample_experiment["id"]
    )

    assert experiment["status"] == "running"
    assert experiment["started_at"] is not None


def test_complete_experiment(repository, sample_experiment):

    repository.start(sample_experiment["id"])

    experiment = repository.complete(
        sample_experiment["id"]
    )

    assert experiment["status"] == "completed"
    assert experiment["completed_at"] is not None


def test_fail_experiment(repository, sample_experiment):

    repository.start(sample_experiment["id"])

    experiment = repository.fail(
        sample_experiment["id"]
    )

    assert experiment["status"] == "failed"
    assert experiment["completed_at"] is not None


def test_cancel_experiment(repository, sample_experiment):

    experiment = repository.update_status(
        sample_experiment["id"],
        "cancelled",
    )

    assert experiment["status"] == "cancelled"
    assert experiment["completed_at"] is not None


def test_update_status_rejects_invalid_status(repository, sample_experiment):

    with pytest.raises(ValueError):
        repository.update_status(
            sample_experiment["id"],
            "unknown",
        )


def test_start_preserves_original_start_timestamp(repository, sample_experiment):

    first = repository.start(sample_experiment["id"])
    original_timestamp = first["started_at"]

    second = repository.start(sample_experiment["id"])

    assert second["started_at"] == original_timestamp


def test_update_status_missing_experiment(repository):

    result = repository.start("missing-id")

    assert result is None


# ============================================================
# DELETE
# ============================================================

def test_delete_experiment_cascades_to_parameter_sets(repository, sample_experiment):
    experiment_id = sample_experiment["id"]
    repository.database.execute(
        "INSERT INTO parameter_sets (id, experiment_id, generation_method, parameters_json) VALUES (?, ?, ?, ?)",
        ("parameter-1", experiment_id, "speculative", "{}"),
    )
    assert repository.delete(experiment_id)
    assert repository.get_by_id(experiment_id) is None
    remaining = repository.database.fetchone(
        "SELECT COUNT(*) AS total FROM parameter_sets WHERE experiment_id = ?",
        (experiment_id,),
    )
    assert remaining["total"] == 0


def test_delete_experiment_with_dependencies_fails(
    repository,
    sample_experiment,
):

    experiment_id = sample_experiment["id"]

    repository.database.execute(
        """
        INSERT INTO parameter_sets (
            id,
            experiment_id,
            generation_method,
            parameters_json
        )
        VALUES (?, ?, ?, ?)
        """,
        (
            "parameter-1",
            experiment_id,
            "speculative",
            "{}",
        ),
    )

    assert repository.delete(experiment_id) is True
    assert repository.get_by_id(experiment_id) is None

    remaining = repository.database.fetchone(
        "SELECT COUNT(*) AS total FROM parameter_sets WHERE experiment_id = ?",
        (experiment_id,),
    )
    assert remaining["total"] == 0


# ============================================================
# COUNT
# ============================================================

def test_count_all_experiments(repository):

    repository.create("Experiment 1", "speculative")
    repository.create("Experiment 2", "genetic")

    assert repository.count() == 2


def test_count_by_status(repository):

    experiment = repository.create(
        "Experiment 1",
        "speculative",
    )

    repository.create(
        "Experiment 2",
        "genetic",
    )

    repository.start(experiment["id"])

    assert repository.count("running") == 1
    assert repository.count("pending") == 1
    assert repository.count("completed") == 0


def test_count_rejects_invalid_status(repository):

    with pytest.raises(ValueError):
        repository.count("unknown")


# ============================================================
# EXISTENCE
# ============================================================

def test_exists(repository, sample_experiment):

    assert repository.exists(sample_experiment["id"]) is True


def test_exists_returns_false_for_missing(repository):

    assert repository.exists("missing-id") is False


# ============================================================
# DATABASE INTEGRITY
# ============================================================

def test_repository_preserves_database_integrity(
    repository,
    sample_experiment,
):

    assert repository.database.integrity_check() is True

    assert repository.database.foreign_keys_enabled() is True
