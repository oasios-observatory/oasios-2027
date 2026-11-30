"""Database persistence tests."""
import pytest

from database import (
    Database,
    DatabaseError,
    DatabaseTransactionError,
)


@pytest.fixture
def database(tmp_path):

    db_path = tmp_path / "test_oasios.db"

    db = Database(
        database_path=str(db_path)
    )

    db.initialize()

    yield db

    db.close()


# ============================================================
# CONNECTION TESTS
# ============================================================

def test_database_connection(database):

    assert database.is_connected()


def test_database_close(database):

    database.close()

    assert not database.is_connected()


def test_in_memory_database():

    with Database(":memory:") as db:

        db.initialize()

        assert db.is_connected()


# ============================================================
# INITIALIZATION TESTS
# ============================================================

def test_database_initialization(database):

    expected_tables = [
        "experiments",
        "parameter_sets",
        "signals",
        "parameter_set_signals",
        "scenarios",
        "scenario_signals",
        "validation_results",
        "evolutionary_generations",
        "evolutionary_individuals",
    ]

    tables = database.get_tables()

    for table in expected_tables:

        assert table in tables


def test_database_initialization_is_idempotent(database):

    database.initialize()
    database.initialize()

    assert database.table_exists("experiments")


def test_missing_table(database):

    assert not database.table_exists(
        "nonexistent_table"
    )


# ============================================================
# FOREIGN KEY TESTS
# ============================================================

def test_foreign_keys_enabled(database):

    assert database.foreign_keys_enabled()


def test_foreign_key_constraint(database):

    with pytest.raises(DatabaseError):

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
                "parameter-001",
                "nonexistent-experiment",
                "speculative",
                "{}",
            )
        )


# ============================================================
# CRUD TESTS
# ============================================================

def test_insert_experiment(database):

    database.execute(
        """
        INSERT INTO experiments (
            id,
            name,
            generation_method
        )
        VALUES (?, ?, ?)
        """,
        (
            "experiment-001",
            "Initial Test",
            "speculative",
        )
    )

    result = database.fetchone(
        """
        SELECT *
        FROM experiments
        WHERE id = ?
        """,
        ("experiment-001",)
    )

    assert result is not None

    assert result["name"] == "Initial Test"

    assert result["generation_method"] == "speculative"


def test_update_experiment(database):

    database.execute(
        """
        INSERT INTO experiments (
            id,
            name,
            generation_method
        )
        VALUES (?, ?, ?)
        """,
        (
            "experiment-001",
            "Initial Test",
            "speculative",
        )
    )

    database.execute(
        """
        UPDATE experiments
        SET status = ?
        WHERE id = ?
        """,
        (
            "running",
            "experiment-001",
        )
    )

    result = database.fetchone(
        """
        SELECT status
        FROM experiments
        WHERE id = ?
        """,
        ("experiment-001",)
    )

    assert result["status"] == "running"


def test_delete_experiment(database):

    database.execute(
        """
        INSERT INTO experiments (
            id,
            name,
            generation_method
        )
        VALUES (?, ?, ?)
        """,
        (
            "experiment-001",
            "Initial Test",
            "speculative",
        )
    )

    database.execute(
        """
        DELETE FROM experiments
        WHERE id = ?
        """,
        ("experiment-001",)
    )

    result = database.fetchone(
        """
        SELECT *
        FROM experiments
        WHERE id = ?
        """,
        ("experiment-001",)
    )

    assert result is None


# ============================================================
# TRANSACTION TESTS
# ============================================================

def test_transaction_commit(database):

    with database.transaction() as connection:

        connection.execute(
            """
            INSERT INTO experiments (
                id,
                name,
                generation_method
            )
            VALUES (?, ?, ?)
            """,
            (
                "experiment-001",
                "Transaction Test",
                "speculative",
            )
        )

    result = database.fetchone(
        """
        SELECT *
        FROM experiments
        WHERE id = ?
        """,
        ("experiment-001",)
    )

    assert result is not None


def test_transaction_rollback(database):

    with pytest.raises(DatabaseTransactionError):

        with database.transaction() as connection:

            connection.execute(
                """
                INSERT INTO experiments (
                    id,
                    name,
                    generation_method
                )
                VALUES (?, ?, ?)
                """,
                (
                    "experiment-001",
                    "Rollback Test",
                    "speculative",
                )
            )

            raise RuntimeError("Simulated failure")

    result = database.fetchone(
        """
        SELECT *
        FROM experiments
        WHERE id = ?
        """,
        ("experiment-001",)
    )

    assert result is None


def test_nested_transaction_rejected(database):

    with database.transaction():

        with pytest.raises(DatabaseTransactionError):

            with database.transaction():
                pass


# ============================================================
# QUERY TESTS
# ============================================================

def test_fetchall(database):

    database.execute(
        """
        INSERT INTO experiments (
            id,
            name,
            generation_method
        )
        VALUES (?, ?, ?)
        """,
        (
            "experiment-001",
            "Test 1",
            "speculative",
        )
    )

    database.execute(
        """
        INSERT INTO experiments (
            id,
            name,
            generation_method
        )
        VALUES (?, ?, ?)
        """,
        (
            "experiment-002",
            "Test 2",
            "genetic",
        )
    )

    results = database.fetchall(
        "SELECT * FROM experiments"
    )

    assert len(results) == 2


def test_integrity_check(database):

    assert database.integrity_check()


# ============================================================
# CONTEXT MANAGER TEST
# ============================================================

def test_context_manager(tmp_path):

    db_path = tmp_path / "context_test.db"

    with Database(str(db_path)) as db:

        db.initialize()

        assert db.is_connected()

    assert not db.is_connected()
