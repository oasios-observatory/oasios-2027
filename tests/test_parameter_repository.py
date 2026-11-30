import json
import uuid

import pytest

from database.database import Database
from database.repositories.parameter_repository import ParameterRepository


@pytest.fixture
def database(tmp_path):
    """Create an initialized temporary database."""

    db = Database(
        database_path=str(tmp_path / "test.db")
    )

    db.initialize()

    yield db

    db.close()


@pytest.fixture
def repository(database):
    """Create parameter repository."""

    return ParameterRepository(database)


@pytest.fixture
def experiment_id(database):
    """Create an experiment for parameter set tests."""

    experiment_id = str(uuid.uuid4())

    database.execute(
        """
        INSERT INTO experiments (
            id,
            name,
            generation_method,
            configuration_json
        )
        VALUES (?, ?, ?, ?)
        """,
        (
            experiment_id,
            "Test Experiment",
            "speculative",
            "{}",
        ),
    )

    return experiment_id


@pytest.fixture
def signal_id(database):
    """Create a signal for relationship tests."""

    signal_id = str(uuid.uuid4())

    database.execute(
        """
        INSERT INTO signals (
            id,
            title,
            metadata_json
        )
        VALUES (?, ?, ?)
        """,
        (
            signal_id,
            "Test Signal",
            "{}",
        ),
    )

    return signal_id


@pytest.fixture
def parameter_set(repository, experiment_id):
    """Create a reusable parameter set."""

    return repository.create(
        experiment_id=experiment_id,
        generation_method="speculative",
        parameters={
            "temperature": 0.7,
            "population": 100,
        },
    )


# ============================================================
# INITIALIZATION
# ============================================================

class TestInitialization:

    def test_valid_database(self, database):
        repository = ParameterRepository(database)

        assert repository.database is database

    def test_invalid_database(self):

        with pytest.raises(TypeError):
            ParameterRepository(None)


# ============================================================
# CREATION
# ============================================================

class TestCreation:

    def test_create_parameter_set(
        self,
        repository,
        experiment_id,
    ):

        result = repository.create(
            experiment_id=experiment_id,
            generation_method="speculative",
            parameters={
                "temperature": 0.8,
            },
        )

        assert result is not None
        assert result["experiment_id"] == experiment_id
        assert result["generation_method"] == "speculative"
        assert result["parameters"]["temperature"] == 0.8

    def test_create_with_metadata(
        self,
        repository,
        experiment_id,
    ):

        result = repository.create(
            experiment_id=experiment_id,
            generation_method="evidence_based",
            parameters={"weight": 0.5},
            generation_metadata={
                "source": "research",
                "confidence": 0.95,
            },
        )

        assert result["generation_metadata"]["source"] == "research"
        assert result["generation_metadata"]["confidence"] == 0.95

    def test_create_with_random_seed(
        self,
        repository,
        experiment_id,
    ):

        result = repository.create(
            experiment_id=experiment_id,
            generation_method="genetic",
            parameters={"mutation_rate": 0.1},
            random_seed=42,
        )

        assert result["random_seed"] == 42

    def test_create_with_empty_parameters(
        self,
        repository,
        experiment_id,
    ):

        result = repository.create(
            experiment_id=experiment_id,
            generation_method="speculative",
            parameters={},
        )

        assert result["parameters"] == {}

    def test_create_with_missing_experiment(
        self,
        repository,
    ):

        with pytest.raises(Exception):
            repository.create(
                experiment_id=str(uuid.uuid4()),
                generation_method="speculative",
                parameters={},
            )


# ============================================================
# VALIDATION
# ============================================================

class TestValidation:

    def test_invalid_generation_method(
        self,
        repository,
        experiment_id,
    ):

        with pytest.raises(ValueError):

            repository.create(
                experiment_id=experiment_id,
                generation_method="invalid",
                parameters={},
            )

    def test_invalid_parameters_type(
        self,
        repository,
        experiment_id,
    ):

        with pytest.raises(TypeError):

            repository.create(
                experiment_id=experiment_id,
                generation_method="speculative",
                parameters="invalid",
            )

    def test_invalid_metadata_type(
        self,
        repository,
        experiment_id,
    ):

        with pytest.raises(TypeError):

            repository.create(
                experiment_id=experiment_id,
                generation_method="speculative",
                parameters={},
                generation_metadata="invalid",
            )


# ============================================================
# RETRIEVAL
# ============================================================

class TestRetrieval:

    def test_get_by_id(
        self,
        repository,
        parameter_set,
    ):

        result = repository.get_by_id(
            parameter_set["id"]
        )

        assert result is not None
        assert result["id"] == parameter_set["id"]

    def test_get_missing_id(self, repository):

        result = repository.get_by_id(
            str(uuid.uuid4())
        )

        assert result is None

    def test_get_by_experiment(
        self,
        repository,
        experiment_id,
        parameter_set,
    ):

        results = repository.get_by_experiment(
            experiment_id
        )

        assert len(results) == 1
        assert results[0]["experiment_id"] == experiment_id

    def test_get_all(
        self,
        repository,
        parameter_set,
    ):

        results = repository.get_all()

        assert len(results) == 1

    def test_get_all_empty(self, repository):

        assert repository.get_all() == []


# ============================================================
# PAGINATION
# ============================================================

class TestPagination:

    def test_limit(
        self,
        repository,
        experiment_id,
    ):

        for index in range(5):

            repository.create(
                experiment_id=experiment_id,
                generation_method="speculative",
                parameters={"index": index},
            )

        results = repository.get_all(limit=2)

        assert len(results) == 2

    def test_offset(
        self,
        repository,
        experiment_id,
    ):

        for index in range(5):

            repository.create(
                experiment_id=experiment_id,
                generation_method="speculative",
                parameters={"index": index},
            )

        results = repository.get_all(offset=2)

        assert len(results) == 3

    def test_limit_and_offset(
        self,
        repository,
        experiment_id,
    ):

        for index in range(5):

            repository.create(
                experiment_id=experiment_id,
                generation_method="speculative",
                parameters={"index": index},
            )

        results = repository.get_all(
            limit=2,
            offset=1,
        )

        assert len(results) == 2

    def test_invalid_limit(self, repository):

        with pytest.raises(ValueError):
            repository.get_all(limit=0)

    def test_negative_offset(self, repository):

        with pytest.raises(ValueError):
            repository.get_all(offset=-1)


# ============================================================
# UPDATES
# ============================================================

class TestUpdates:

    def test_update_parameters(
        self,
        repository,
        parameter_set,
    ):

        result = repository.update(
            parameter_set["id"],
            parameters={
                "temperature": 0.9,
            },
        )

        assert result["parameters"]["temperature"] == 0.9

    def test_update_metadata(
        self,
        repository,
        parameter_set,
    ):

        result = repository.update(
            parameter_set["id"],
            generation_metadata={
                "source": "updated",
            },
        )

        assert result["generation_metadata"]["source"] == "updated"

    def test_update_generation_method(
        self,
        repository,
        parameter_set,
    ):

        result = repository.update(
            parameter_set["id"],
            generation_method="genetic",
        )

        assert result["generation_method"] == "genetic"

    def test_update_random_seed(
        self,
        repository,
        parameter_set,
    ):

        result = repository.update(
            parameter_set["id"],
            random_seed=123,
        )

        assert result["random_seed"] == 123

    def test_update_invalid_field(
        self,
        repository,
        parameter_set,
    ):

        with pytest.raises(ValueError):

            repository.update(
                parameter_set["id"],
                invalid_field="value",
            )

    def test_update_missing_parameter_set(self, repository):

        result = repository.update(
            str(uuid.uuid4()),
            parameters={"temperature": 0.5},
        )

        assert result is None

    def test_update_empty_values(
        self,
        repository,
        parameter_set,
    ):

        result = repository.update(
            parameter_set["id"]
        )

        assert result is not None


# ============================================================
# DELETION
# ============================================================

class TestDeletion:

    def test_delete_existing(
        self,
        repository,
        parameter_set,
    ):

        result = repository.delete(
            parameter_set["id"]
        )

        assert result is True

        assert repository.get_by_id(
            parameter_set["id"]
        ) is None

    def test_delete_missing(self, repository):

        result = repository.delete(
            str(uuid.uuid4())
        )

        assert result is False


# ============================================================
# COUNTING
# ============================================================

class TestCounting:

    def test_count_all(
        self,
        repository,
        experiment_id,
    ):

        for _ in range(3):

            repository.create(
                experiment_id=experiment_id,
                generation_method="speculative",
                parameters={},
            )

        assert repository.count() == 3

    def test_count_by_experiment(
        self,
        repository,
        experiment_id,
    ):

        repository.create(
            experiment_id=experiment_id,
            generation_method="speculative",
            parameters={},
        )

        assert repository.count(
            experiment_id=experiment_id
        ) == 1

    def test_count_empty(self, repository):

        assert repository.count() == 0


# ============================================================
# EXISTENCE
# ============================================================

class TestExistence:

    def test_exists(
        self,
        repository,
        parameter_set,
    ):

        assert repository.exists(
            parameter_set["id"]
        ) is True

    def test_not_exists(self, repository):

        assert repository.exists(
            str(uuid.uuid4())
        ) is False


# ============================================================
# SIGNAL RELATIONSHIPS
# ============================================================

class TestSignalRelationships:

    def test_add_signal(
        self,
        repository,
        parameter_set,
        signal_id,
    ):

        result = repository.add_signal(
            parameter_set["id"],
            signal_id,
        )

        assert result is not False

    def test_get_signals(
        self,
        repository,
        parameter_set,
        signal_id,
    ):

        repository.add_signal(
            parameter_set["id"],
            signal_id,
        )

        results = repository.get_signals(
            parameter_set["id"]
        )

        assert len(results) == 1

        assert dict(results[0])["id"] == signal_id

    def test_remove_signal(
        self,
        repository,
        parameter_set,
        signal_id,
    ):

        repository.add_signal(
            parameter_set["id"],
            signal_id,
        )

        result = repository.remove_signal(
            parameter_set["id"],
            signal_id,
        )

        assert result is True

        assert repository.get_signals(
            parameter_set["id"]
        ) == []


# ============================================================
# FOREIGN KEY INTEGRITY
# ============================================================

class TestForeignKeyIntegrity:

    def test_foreign_keys_enabled(self, database):

        assert database.foreign_keys_enabled() is True

    def test_parameter_set_requires_experiment(
        self,
        database,
    ):

        with pytest.raises(Exception):

            database.execute(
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
                    str(uuid.uuid4()),
                    str(uuid.uuid4()),
                    "speculative",
                    "{}",
                ),
            )

    def test_signal_relationship_cascade(
        self,
        repository,
        parameter_set,
        signal_id,
    ):

        repository.add_signal(
            parameter_set["id"],
            signal_id,
        )

        repository.delete(
            parameter_set["id"]
        )

        result = repository.database.fetchone(
            """
            SELECT *
            FROM parameter_set_signals
            WHERE parameter_set_id = ?
            """,
            (parameter_set["id"],),
        )

        assert result is None


# ============================================================
# JSON SERIALIZATION
# ============================================================

class TestJSONSerialization:

    def test_parameters_serialization(
        self,
        repository,
        parameter_set,
    ):

        row = repository.database.fetchone(
            """
            SELECT parameters_json
            FROM parameter_sets
            WHERE id = ?
            """,
            (parameter_set["id"],),
        )

        result = json.loads(
            row["parameters_json"]
        )

        assert result == parameter_set["parameters"]

    def test_metadata_serialization(
        self,
        repository,
        parameter_set,
    ):

        row = repository.database.fetchone(
            """
            SELECT generation_metadata_json
            FROM parameter_sets
            WHERE id = ?
            """,
            (parameter_set["id"],),
        )

        result = json.loads(
            row["generation_metadata_json"]
        )

        assert result == parameter_set["generation_metadata"]

    def test_nested_json(
        self,
        repository,
        experiment_id,
    ):

        parameters = {
            "model": {
                "temperature": 0.7,
                "settings": {
                    "enabled": True,
                },
            },
            "weights": [0.1, 0.2, 0.3],
        }

        result = repository.create(
            experiment_id=experiment_id,
            generation_method="speculative",
            parameters=parameters,
        )

        assert result["parameters"] == parameters
