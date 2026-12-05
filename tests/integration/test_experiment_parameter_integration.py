"""
OASIOS Experiment–Parameter Integration Tests.

Tests integration between:

    - Database
    - ExperimentRepository
    - ParameterRepository
    - SQLite foreign-key relationships

Uses real SQLite databases and actual repository implementations.

Test coverage:

    - Experiment and parameter-set creation
    - Experiment-to-parameter relationships
    - Data persistence and JSON serialization
    - Parameter-set updates
    - Signal associations
    - Foreign-key enforcement
    - Cascading deletion
    - Transaction commit and rollback
    - Database integrity
"""

from pathlib import Path

import pytest

import database.database as database_module

from database.database import (
    Database,
    DatabaseError,
    DatabaseTransactionError,
)

from database.repositories.experiment_repository import (
    ExperimentRepository,
)
from database.repositories.parameter_repository import (
    ParameterRepository,
)


# ============================================================
# FIXTURES
# ============================================================


@pytest.fixture
def database(tmp_path: Path):
    """
    Create an isolated SQLite database.

    Uses the actual project schema.sql.
    """

    schema_path = (
        Path(database_module.__file__).resolve().parent
        / "schema.sql"
    )

    if not schema_path.exists():
        pytest.fail(
            f"Database schema not found: {schema_path}"
        )

    db = Database(
        database_path=str(tmp_path / "test_oasios.db"),
        schema_path=str(schema_path),
    )

    try:
        db.initialize()
        yield db

    finally:
        db.close()


@pytest.fixture
def repositories(database: Database):
    """
    Create repositories sharing one database connection.
    """

    experiment_repository = ExperimentRepository(database)
    parameter_repository = ParameterRepository(database)

    return {
        "database": database,
        "experiments": experiment_repository,
        "parameters": parameter_repository,
    }


@pytest.fixture
def experiment(repositories):
    """Create a reusable experiment."""

    return repositories["experiments"].create(
        name="Integration Test Experiment",
        description="Experiment used for integration testing.",
        generation_method="speculative",
        configuration={
            "population_size": 100,
            "iterations": 10,
        },
        random_seed=42,
    )


@pytest.fixture
def parameter_set(repositories, experiment):
    """Create a reusable parameter set."""

    return repositories["parameters"].create(
        experiment_id=experiment["id"],
        generation_method="speculative",
        parameters={
            "temperature": 0.75,
            "learning_rate": 0.01,
            "population_size": 100,
        },
        generation_metadata={
            "generator": "integration_test",
            "version": "1.0",
        },
        random_seed=42,
    )


# ============================================================
# SIGNAL HELPER
# ============================================================


def create_signal(database: Database) -> str:
    """Insert a signal and return its identifier."""

    signal_id = "integration-test-signal"

    database.execute(
        """
        INSERT INTO signals (
            id,
            title,
            description,
            source_name,
            relevance_score,
            classification_confidence,
            metadata_json
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            signal_id,
            "Integration Test Signal",
            "Signal used for repository integration tests.",
            "Integration Test Source",
            0.85,
            0.95,
            '{"category": "testing"}',
        ),
    )

    return signal_id


# ============================================================
# 1. EXPERIMENT AND PARAMETER CREATION
# ============================================================


class TestExperimentParameterCreation:
    """Test experiment and parameter-set creation."""

    def test_create_experiment(self, repositories):
        """An experiment should be persisted correctly."""

        experiment = repositories["experiments"].create(
            name="Test Experiment",
            generation_method="speculative",
        )

        assert experiment is not None

        assert experiment["id"] is not None
        assert experiment["name"] == "Test Experiment"

        assert (
            experiment["generation_method"]
            == "speculative"
        )

        assert experiment["status"] == "pending"
        assert experiment["configuration"] == {}
        assert experiment["created_at"] is not None

    def test_create_parameter_set(
        self,
        repositories,
        experiment,
    ):
        """A parameter set should belong to its experiment."""

        parameter_set = repositories["parameters"].create(
            experiment_id=experiment["id"],
            generation_method="speculative",
            parameters={
                "temperature": 0.7,
            },
        )

        assert parameter_set is not None
        assert parameter_set["id"] is not None

        assert (
            parameter_set["experiment_id"]
            == experiment["id"]
        )

        assert (
            parameter_set["generation_method"]
            == "speculative"
        )

        assert parameter_set["parameters"] == {
            "temperature": 0.7,
        }

    def test_multiple_parameter_sets_per_experiment(
        self,
        repositories,
        experiment,
    ):
        """An experiment should support multiple parameter sets."""

        first = repositories["parameters"].create(
            experiment_id=experiment["id"],
            generation_method="speculative",
            parameters={"temperature": 0.5},
        )

        second = repositories["parameters"].create(
            experiment_id=experiment["id"],
            generation_method="genetic",
            parameters={"temperature": 0.9},
        )

        parameter_sets = (
            repositories["parameters"].get_by_experiment(
                experiment["id"]
            )
        )

        assert len(parameter_sets) == 2

        parameter_ids = {
            item["id"]
            for item in parameter_sets
        }

        assert first["id"] in parameter_ids
        assert second["id"] in parameter_ids

        assert all(
            item["experiment_id"] == experiment["id"]
            for item in parameter_sets
        )

    def test_parameter_set_rejects_nonexistent_experiment(
        self,
        repositories,
    ):
        """Foreign keys should reject nonexistent experiments."""

        with pytest.raises(DatabaseError):
            repositories["parameters"].create(
                experiment_id="nonexistent-experiment",
                generation_method="speculative",
                parameters={"temperature": 0.5},
            )

        assert repositories["parameters"].count() == 0

    def test_parameter_set_rejects_invalid_generation_method(
        self,
        repositories,
        experiment,
    ):
        """Invalid generation methods should be rejected."""

        with pytest.raises(ValueError):
            repositories["parameters"].create(
                experiment_id=experiment["id"],
                generation_method="invalid_method",
                parameters={},
            )


# ============================================================
# 2. DATA PERSISTENCE AND SERIALIZATION
# ============================================================


class TestExperimentParameterPersistence:
    """Test database persistence and JSON serialization."""

    def test_experiment_configuration_persistence(
        self,
        repositories,
        experiment,
    ):
        """Experiment configuration should survive retrieval."""

        retrieved = repositories["experiments"].get_by_id(
            experiment["id"]
        )

        assert retrieved is not None

        assert retrieved["configuration"] == {
            "population_size": 100,
            "iterations": 10,
        }

    def test_parameter_configuration_persistence(
        self,
        repositories,
        parameter_set,
    ):
        """Parameter JSON should survive database retrieval."""

        retrieved = repositories["parameters"].get_by_id(
            parameter_set["id"]
        )

        assert retrieved is not None

        assert retrieved["parameters"] == {
            "temperature": 0.75,
            "learning_rate": 0.01,
            "population_size": 100,
        }

        assert retrieved["generation_metadata"] == {
            "generator": "integration_test",
            "version": "1.0",
        }

    def test_random_seed_persistence(
        self,
        repositories,
        experiment,
        parameter_set,
    ):
        """Random seeds should be persisted correctly."""

        retrieved_experiment = (
            repositories["experiments"].get_by_id(
                experiment["id"]
            )
        )

        retrieved_parameters = (
            repositories["parameters"].get_by_id(
                parameter_set["id"]
            )
        )

        assert retrieved_experiment["random_seed"] == 42
        assert retrieved_parameters["random_seed"] == 42

    def test_update_parameter_set(
        self,
        repositories,
        parameter_set,
    ):
        """Parameter-set updates should persist correctly."""

        updated = repositories["parameters"].update(
            parameter_set["id"],
            parameters={
                "temperature": 0.95,
                "learning_rate": 0.02,
            },
            generation_metadata={
                "generator": "updated_generator",
            },
            random_seed=123,
        )

        assert updated is not None

        assert updated["parameters"] == {
            "temperature": 0.95,
            "learning_rate": 0.02,
        }

        assert updated["generation_metadata"] == {
            "generator": "updated_generator",
        }

        assert updated["random_seed"] == 123

    def test_update_experiment_metadata(
        self,
        repositories,
        experiment,
    ):
        """Experiment metadata updates should persist."""

        updated = repositories["experiments"].update(
            experiment["id"],
            name="Updated Experiment",
            description="Updated description.",
        )

        assert updated is not None

        assert updated["name"] == "Updated Experiment"

        assert (
            updated["description"]
            == "Updated description."
        )


# ============================================================
# 3. SIGNAL RELATIONSHIPS
# ============================================================


class TestParameterSignalRelationships:
    """Test parameter-set and signal integration."""

    def test_add_signal_to_parameter_set(
        self,
        database,
        repositories,
        parameter_set,
    ):
        """A signal should be associated with a parameter set."""

        signal_id = create_signal(database)

        result = repositories["parameters"].add_signal(
            parameter_set_id=parameter_set["id"],
            signal_id=signal_id,
            influence_description="Increases uncertainty.",
            influence_weight=0.85,
        )

        assert result is True

        signals = repositories["parameters"].get_signals(
            parameter_set["id"]
        )

        assert len(signals) == 1

        signal = signals[0]

        assert signal["id"] == signal_id
        assert signal["title"] == "Integration Test Signal"

        assert (
            signal["influence_description"]
            == "Increases uncertainty."
        )

        assert signal["influence_weight"] == 0.85

    def test_remove_signal_from_parameter_set(
        self,
        database,
        repositories,
        parameter_set,
    ):
        """Signal associations should be removable."""

        signal_id = create_signal(database)

        repositories["parameters"].add_signal(
            parameter_set_id=parameter_set["id"],
            signal_id=signal_id,
        )

        removed = repositories["parameters"].remove_signal(
            parameter_set["id"],
            signal_id,
        )

        assert removed is True

        signals = repositories["parameters"].get_signals(
            parameter_set["id"]
        )

        assert signals == []

    def test_signal_association_requires_existing_signal(
        self,
        repositories,
        parameter_set,
    ):
        """Foreign keys should reject nonexistent signals."""

        with pytest.raises(DatabaseError):
            repositories["parameters"].add_signal(
                parameter_set_id=parameter_set["id"],
                signal_id="nonexistent-signal",
            )

    def test_signal_deletion_cascades_relationship(
        self,
        database,
        repositories,
        parameter_set,
    ):
        """Deleting a signal should remove its associations."""

        signal_id = create_signal(database)

        repositories["parameters"].add_signal(
            parameter_set_id=parameter_set["id"],
            signal_id=signal_id,
        )

        database.execute(
            "DELETE FROM signals WHERE id = ?",
            (signal_id,),
        )

        signals = repositories["parameters"].get_signals(
            parameter_set["id"]
        )

        assert signals == []

        assert database.fetchone(
            """
            SELECT 1
            FROM parameter_set_signals
            WHERE signal_id = ?
            """,
            (signal_id,),
        ) is None


# ============================================================
# 4. FOREIGN KEYS AND CASCADING DELETION
# ============================================================


class TestExperimentParameterDeletion:
    """Test foreign-key constraints and cascading deletion."""

    def test_foreign_keys_are_enabled(self, database):
        """SQLite foreign-key enforcement must be enabled."""

        assert database.foreign_keys_enabled() is True

    def test_delete_parameter_set(
        self,
        repositories,
        parameter_set,
    ):
        """Parameter sets should be independently deletable."""

        result = repositories["parameters"].delete(
            parameter_set["id"]
        )

        assert result is True

        assert repositories["parameters"].get_by_id(
            parameter_set["id"]
        ) is None

    def test_delete_parameter_set_cascades_signal_relationship(
        self,
        database,
        repositories,
        parameter_set,
    ):
        """Deleting a parameter set should delete its signal links."""

        signal_id = create_signal(database)

        repositories["parameters"].add_signal(
            parameter_set_id=parameter_set["id"],
            signal_id=signal_id,
        )

        deleted = repositories["parameters"].delete(
            parameter_set["id"]
        )

        assert deleted is True

        relationship = database.fetchone(
            """
            SELECT 1
            FROM parameter_set_signals
            WHERE parameter_set_id = ?
            """,
            (parameter_set["id"],),
        )

        assert relationship is None

        # The signal itself must remain.
        assert database.fetchone(
            "SELECT 1 FROM signals WHERE id = ?",
            (signal_id,),
        ) is not None

    def test_delete_experiment_cascades_parameter_sets(
        self,
        repositories,
        experiment,
        parameter_set,
    ):
        """Deleting an experiment should delete its parameter sets."""

        experiment_id = experiment["id"]
        parameter_set_id = parameter_set["id"]

        deleted = repositories["experiments"].delete(
            experiment_id
        )

        assert deleted is True

        assert repositories["experiments"].get_by_id(
            experiment_id
        ) is None

        assert repositories["parameters"].get_by_id(
            parameter_set_id
        ) is None

    def test_delete_experiment_cascades_signal_relationships(
        self,
        database,
        repositories,
        experiment,
        parameter_set,
    ):
        """Experiment deletion should clean dependent relationships."""

        signal_id = create_signal(database)

        repositories["parameters"].add_signal(
            parameter_set_id=parameter_set["id"],
            signal_id=signal_id,
        )

        repositories["experiments"].delete(
            experiment["id"]
        )

        relationship = database.fetchone(
            """
            SELECT 1
            FROM parameter_set_signals
            WHERE parameter_set_id = ?
            """,
            (parameter_set["id"],),
        )

        assert relationship is None

        # Cascading deletion must not remove unrelated signals.
        assert database.fetchone(
            "SELECT 1 FROM signals WHERE id = ?",
            (signal_id,),
        ) is not None


# ============================================================
# 5. TRANSACTION INTEGRITY
# ============================================================


class TestExperimentParameterTransactions:
    """Test atomic experiment and parameter operations."""

    def test_transaction_commits_successfully(
        self,
        database,
        repositories,
    ):
        """Successful transactions should commit all operations."""

        with database.transaction():

            experiment = repositories["experiments"].create(
                name="Transactional Experiment",
                generation_method="speculative",
            )

            parameter_set = repositories["parameters"].create(
                experiment_id=experiment["id"],
                generation_method="speculative",
                parameters={
                    "temperature": 0.8,
                },
            )

        retrieved_experiment = (
            repositories["experiments"].get_by_id(
                experiment["id"]
            )
        )

        retrieved_parameters = (
            repositories["parameters"].get_by_id(
                parameter_set["id"]
            )
        )

        assert retrieved_experiment is not None
        assert retrieved_parameters is not None

    def test_transaction_rolls_back_related_operations(
        self,
        database,
        repositories,
    ):
        """Failed transactions should roll back all operations."""

        experiment_id = None
        parameter_set_id = None

        with pytest.raises(DatabaseTransactionError):

            with database.transaction():

                experiment = (
                    repositories["experiments"].create(
                        name="Rollback Experiment",
                        generation_method="speculative",
                    )
                )

                experiment_id = experiment["id"]

                parameter_set = (
                    repositories["parameters"].create(
                        experiment_id=experiment_id,
                        generation_method="speculative",
                        parameters={
                            "temperature": 0.6,
                        },
                    )
                )

                parameter_set_id = parameter_set["id"]

                raise RuntimeError(
                    "Simulated transaction failure."
                )

        assert repositories["experiments"].get_by_id(
            experiment_id
        ) is None

        assert repositories["parameters"].get_by_id(
            parameter_set_id
        ) is None

    def test_nested_transactions_are_rejected(
        self,
        database,
    ):
        """Nested transactions should raise an explicit error."""

        with database.transaction():

            with pytest.raises(DatabaseTransactionError):

                with database.transaction():
                    pass


# ============================================================
# 6. DATABASE INTEGRITY
# ============================================================


class TestExperimentParameterDatabaseIntegrity:
    """Test overall database integrity."""

    def test_database_integrity(
        self,
        database,
        experiment,
        parameter_set,
    ):
        """Database integrity should remain valid."""

        assert database.integrity_check() is True

    def test_foreign_key_check(
        self,
        database,
        experiment,
        parameter_set,
    ):
        """No foreign-key violations should exist."""

        violations = database.fetchall(
            "PRAGMA foreign_key_check"
        )

        assert violations == []

    def test_repository_counts(
        self,
        repositories,
        experiment,
    ):
        """Repository counts should reflect persisted records."""

        parameters = repositories["parameters"]

        parameters.create(
            experiment_id=experiment["id"],
            generation_method="speculative",
            parameters={"value": 1},
        )

        parameters.create(
            experiment_id=experiment["id"],
            generation_method="genetic",
            parameters={"value": 2},
        )

        assert parameters.count() == 2

        assert parameters.count(
            experiment_id=experiment["id"]
        ) == 2

        assert repositories["experiments"].count() == 1
