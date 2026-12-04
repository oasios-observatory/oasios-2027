"""OASIOS Scenario Repository Tests."""

import sqlite3
import uuid

import pytest

from database.database import Database, DatabaseError
from database.repositories.scenario_repository import ScenarioRepository


# ==========================================================
# FIXTURES
# ==========================================================


@pytest.fixture
def database(tmp_path):
    """Create an isolated test database."""
    db_path = tmp_path / "test.db"

    db = Database(str(db_path))
    db.initialize()

    yield db

    db.close()


@pytest.fixture
def repository(database):
    """Create a scenario repository."""
    return ScenarioRepository(database)


@pytest.fixture
def experiment_id(database):
    """Create a test experiment."""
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
            "experiment-1",
            "Test Experiment",
            "speculative",
        ),
    )

    return "experiment-1"


@pytest.fixture
def parameter_set_id(database, experiment_id):
    """Create a test parameter set."""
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
            "parameter-set-1",
            experiment_id,
            "speculative",
            '{"temperature": 25}',
        ),
    )

    return "parameter-set-1"


@pytest.fixture
def scenario(repository, experiment_id, parameter_set_id):
    """Create a default test scenario."""
    return repository.create(
        experiment_id=experiment_id,
        parameter_set_id=parameter_set_id,
        generation_method="speculative",
        title="Test Scenario",
        summary="Test summary",
        narrative="Test narrative",
        structured_data={"temperature": 25},
        assembled_data={"result": "test"},
    )


@pytest.fixture
def signal(database):
    """Create a test signal."""
    database.execute(
        """
        INSERT INTO signals (
            id,
            title,
            description
        )
        VALUES (?, ?, ?)
        """,
        (
            "signal-1",
            "Test Signal",
            "Signal description",
        ),
    )

    return "signal-1"


# ==========================================================
# INITIALIZATION
# ==========================================================


class TestInitialization:

    def test_valid_database(self, database):
        repository = ScenarioRepository(database)

        assert repository.database is database

    def test_invalid_database(self):
        with pytest.raises(TypeError):
            ScenarioRepository(None)

    def test_invalid_database_type(self):
        with pytest.raises(TypeError):
            ScenarioRepository("database")


# ==========================================================
# CREATION
# ==========================================================


class TestCreation:

    def test_create_scenario(
        self,
        repository,
        experiment_id,
        parameter_set_id,
    ):
        result = repository.create(
            experiment_id,
            parameter_set_id,
            "speculative",
            title="Scenario A",
        )

        assert result is not None
        assert result["title"] == "Scenario A"
        assert result["status"] == "draft"

    def test_create_with_all_fields(
        self,
        repository,
        experiment_id,
        parameter_set_id,
    ):
        result = repository.create(
            experiment_id=experiment_id,
            parameter_set_id=parameter_set_id,
            generation_method="evidence_based",
            title="Complete Scenario",
            summary="Summary",
            narrative="Narrative",
            structured_data={"a": 1},
            assembled_data={"b": 2},
            model_name="GPT",
            model_version="1.0",
            prompt_version="2.0",
            schema_version="1.0",
            random_seed=42,
            parent_scenario_ids=["parent-1"],
        )

        assert result["generation_method"] == "evidence_based"
        assert result["structured_data"] == {"a": 1}
        assert result["assembled_data"] == {"b": 2}
        assert result["model_name"] == "GPT"
        assert result["model_version"] == "1.0"
        assert result["prompt_version"] == "2.0"
        assert result["schema_version"] == "1.0"
        assert result["random_seed"] == 42
        assert result["parent_scenario_ids"] == ["parent-1"]

    def test_create_with_default_json(
        self,
        repository,
        experiment_id,
        parameter_set_id,
    ):
        result = repository.create(
            experiment_id,
            parameter_set_id,
            "speculative",
        )

        assert result["structured_data"] == {}
        assert result["assembled_data"] == {}
        assert result["parent_scenario_ids"] == []

    def test_create_with_random_seed(
        self,
        repository,
        experiment_id,
        parameter_set_id,
    ):
        result = repository.create(
            experiment_id,
            parameter_set_id,
            "genetic",
            random_seed=123,
        )

        assert result["random_seed"] == 123

    def test_create_returns_uuid(
        self,
        repository,
        experiment_id,
        parameter_set_id,
    ):
        result = repository.create(
            experiment_id,
            parameter_set_id,
            "speculative",
        )

        parsed_id = uuid.UUID(result["id"])

        assert str(parsed_id) == result["id"]

    def test_create_sets_default_status(
        self,
        repository,
        experiment_id,
        parameter_set_id,
    ):
        result = repository.create(
            experiment_id,
            parameter_set_id,
            "speculative",
        )

        assert result["status"] == "draft"

    def test_create_sets_timestamps(self, scenario):
        assert scenario["created_at"] is not None
        assert scenario["updated_at"] is not None


# ==========================================================
# VALIDATION
# ==========================================================


class TestValidation:

    def test_invalid_experiment_id(
        self,
        repository,
        parameter_set_id,
    ):
        with pytest.raises(ValueError):
            repository.create(
                "",
                parameter_set_id,
                "speculative",
            )

    def test_invalid_parameter_set_id(
        self,
        repository,
        experiment_id,
    ):
        with pytest.raises(ValueError):
            repository.create(
                experiment_id,
                "",
                "speculative",
            )

    def test_invalid_generation_method(
        self,
        repository,
        experiment_id,
        parameter_set_id,
    ):
        with pytest.raises(ValueError):
            repository.create(
                experiment_id,
                parameter_set_id,
                "invalid",
            )

    def test_invalid_structured_data(
        self,
        repository,
        experiment_id,
        parameter_set_id,
    ):
        with pytest.raises(TypeError):
            repository.create(
                experiment_id,
                parameter_set_id,
                "speculative",
                structured_data=["invalid"],
            )

    def test_invalid_assembled_data(
        self,
        repository,
        experiment_id,
        parameter_set_id,
    ):
        with pytest.raises(TypeError):
            repository.create(
                experiment_id,
                parameter_set_id,
                "speculative",
                assembled_data=["invalid"],
            )

    def test_invalid_parent_scenario_ids(
        self,
        repository,
        experiment_id,
        parameter_set_id,
    ):
        with pytest.raises(TypeError):
            repository.create(
                experiment_id,
                parameter_set_id,
                "speculative",
                parent_scenario_ids="invalid",
            )


# ==========================================================
# RETRIEVAL
# ==========================================================


class TestRetrieval:

    def test_get_by_id(self, repository, scenario):
        result = repository.get_by_id(scenario["id"])

        assert result is not None
        assert result["id"] == scenario["id"]

    def test_get_missing_id(self, repository):
        result = repository.get_by_id("missing")

        assert result is None

    def test_get_by_experiment(
        self,
        repository,
        scenario,
        experiment_id,
    ):
        results = repository.get_by_experiment(experiment_id)

        assert len(results) == 1
        assert results[0]["id"] == scenario["id"]

    def test_get_by_parameter_set(
        self,
        repository,
        scenario,
        parameter_set_id,
    ):
        results = repository.get_by_parameter_set(
            parameter_set_id
        )

        assert len(results) == 1
        assert results[0]["id"] == scenario["id"]

    def test_get_by_status(self, repository, scenario):
        results = repository.get_by_status("draft")

        assert len(results) == 1
        assert results[0]["id"] == scenario["id"]

    def test_get_all(self, repository, scenario):
        results = repository.get_all()

        assert len(results) == 1
        assert results[0]["id"] == scenario["id"]

    def test_get_all_empty(self, repository):
        assert repository.get_all() == []

    def test_get_by_invalid_status(self, repository):
        with pytest.raises(ValueError):
            repository.get_by_status("invalid")


# ==========================================================
# PAGINATION
# ==========================================================


class TestPagination:

    def test_limit(
        self,
        repository,
        experiment_id,
        parameter_set_id,
    ):
        for index in range(3):
            repository.create(
                experiment_id,
                parameter_set_id,
                "speculative",
                title=f"Scenario {index}",
            )

        results = repository.get_all(limit=2)

        assert len(results) == 2

    def test_offset(
        self,
        repository,
        experiment_id,
        parameter_set_id,
    ):
        for index in range(3):
            repository.create(
                experiment_id,
                parameter_set_id,
                "speculative",
                title=f"Scenario {index}",
            )

        results = repository.get_all(offset=1)

        assert len(results) == 2

    def test_limit_and_offset(
        self,
        repository,
        experiment_id,
        parameter_set_id,
    ):
        for index in range(5):
            repository.create(
                experiment_id,
                parameter_set_id,
                "speculative",
                title=f"Scenario {index}",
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


# ==========================================================
# UPDATES
# ==========================================================


class TestUpdates:

    def test_update_title(self, repository, scenario):
        result = repository.update(
            scenario["id"],
            title="Updated Title",
        )

        assert result["title"] == "Updated Title"

    def test_update_summary(self, repository, scenario):
        result = repository.update(
            scenario["id"],
            summary="Updated Summary",
        )

        assert result["summary"] == "Updated Summary"

    def test_update_narrative(self, repository, scenario):
        result = repository.update(
            scenario["id"],
            narrative="Updated Narrative",
        )

        assert result["narrative"] == "Updated Narrative"

    def test_update_structured_data(self, repository, scenario):
        result = repository.update(
            scenario["id"],
            structured_data={"new": True},
        )

        assert result["structured_data"] == {"new": True}

    def test_update_assembled_data(self, repository, scenario):
        result = repository.update(
            scenario["id"],
            assembled_data={"new": "data"},
        )

        assert result["assembled_data"] == {"new": "data"}

    def test_update_generation_method(self, repository, scenario):
        result = repository.update(
            scenario["id"],
            generation_method="genetic",
        )

        assert result["generation_method"] == "genetic"

    def test_update_random_seed(self, repository, scenario):
        result = repository.update(
            scenario["id"],
            random_seed=999,
        )

        assert result["random_seed"] == 999

    def test_update_parent_scenario_ids(self, repository, scenario):
        result = repository.update(
            scenario["id"],
            parent_scenario_ids=["parent-1", "parent-2"],
        )

        assert result["parent_scenario_ids"] == [
            "parent-1",
            "parent-2",
        ]

    def test_update_multiple_fields(self, repository, scenario):
        result = repository.update(
            scenario["id"],
            title="Updated",
            summary="New summary",
            random_seed=42,
        )

        assert result["title"] == "Updated"
        assert result["summary"] == "New summary"
        assert result["random_seed"] == 42

    def test_update_invalid_field(self, repository, scenario):
        with pytest.raises(ValueError):
            repository.update(
                scenario["id"],
                invalid_field="value",
            )

    def test_update_missing_scenario(self, repository):
        result = repository.update(
            "missing",
            title="Updated",
        )

        assert result is None

    def test_update_empty_values(self, repository, scenario):
        result = repository.update(scenario["id"])

        assert result["id"] == scenario["id"]

    def test_update_invalid_json_type(self, repository, scenario):
        with pytest.raises(TypeError):
            repository.update(
                scenario["id"],
                structured_data=["invalid"],
            )

    def test_update_invalid_generation_method(
        self,
        repository,
        scenario,
    ):
        with pytest.raises(ValueError):
            repository.update(
                scenario["id"],
                generation_method="invalid",
            )


# ==========================================================
# STATUS MANAGEMENT
# ==========================================================


class TestStatusManagement:

    def test_validate(self, repository, scenario):
        result = repository.validate(scenario["id"])

        assert result["status"] == "validated"
        assert result["validated_at"] is not None

    def test_reject(self, repository, scenario):
        result = repository.reject(scenario["id"])

        assert result["status"] == "rejected"
        assert result["validated_at"] is None

    def test_archive(self, repository, scenario):
        result = repository.archive(scenario["id"])

        assert result["status"] == "archived"

    def test_update_status_draft(self, repository, scenario):
        repository.validate(scenario["id"])

        result = repository.update_status(
            scenario["id"],
            "draft",
        )

        assert result["status"] == "draft"
        assert result["validated_at"] is None

    def test_invalid_status(self, repository, scenario):
        with pytest.raises(ValueError):
            repository.update_status(
                scenario["id"],
                "invalid",
            )

    def test_missing_scenario(self, repository):
        result = repository.validate("missing")

        assert result is None

    def test_validation_timestamp_preserved(
        self,
        repository,
        scenario,
    ):
        first = repository.validate(scenario["id"])

        timestamp = first["validated_at"]

        second = repository.validate(scenario["id"])

        assert second["validated_at"] == timestamp


# ==========================================================
# SIGNAL RELATIONSHIPS
# ==========================================================


class TestSignalRelationships:

    def test_add_signal(self, repository, scenario, signal):
        result = repository.add_signal(
            scenario["id"],
            signal,
            "Supports scenario",
        )

        assert result is True

    def test_add_signal_is_idempotent(
        self,
        repository,
        scenario,
        signal,
    ):
        first = repository.add_signal(
            scenario["id"],
            signal,
            "Supports scenario",
        )
        second = repository.add_signal(
            scenario["id"],
            signal,
            "Different description ignored on duplicate",
        )

        assert first is True
        assert second is True

        rows = repository.database.fetchall(
            """
            SELECT *
            FROM scenario_signals
            WHERE scenario_id = ?
            AND signal_id = ?
            """,
            (scenario["id"], signal),
        )

        assert len(rows) == 1
        assert rows[0]["relationship_description"] == "Supports scenario"

    def test_get_signals(self, repository, scenario, signal):
        repository.add_signal(
            scenario["id"],
            signal,
            "Supports scenario",
        )

        results = repository.get_signals(scenario["id"])

        assert len(results) == 1
        assert results[0]["id"] == signal
        assert (
            results[0]["relationship_description"]
            == "Supports scenario"
        )

    def test_get_signals_empty(self, repository, scenario):
        assert repository.get_signals(scenario["id"]) == []

    def test_remove_signal(self, repository, scenario, signal):
        repository.add_signal(scenario["id"], signal)

        result = repository.remove_signal(
            scenario["id"],
            signal,
        )

        assert result is True
        assert repository.get_signals(scenario["id"]) == []

    def test_remove_missing_signal(self, repository, scenario):
        result = repository.remove_signal(
            scenario["id"],
            "missing",
        )

        assert result is False

    def test_signal_foreign_key_integrity(
        self,
        repository,
        scenario,
    ):
        with pytest.raises(DatabaseError) as exc_info:
            repository.add_signal(
                scenario["id"],
                "missing-signal",
            )
        assert isinstance(exc_info.value.__cause__, sqlite3.IntegrityError)

    def test_link_signals_from_parameter_set(
        self,
        repository,
        scenario,
        parameter_set_id,
        signal,
    ):
        repository.database.execute(
            """
            INSERT INTO parameter_set_signals (
                parameter_set_id,
                signal_id,
                influence_description,
                influence_weight
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                parameter_set_id,
                signal,
                "Capability evidence",
                0.75,
            ),
        )

        linked = repository.link_signals_from_parameter_set(
            scenario["id"],
            parameter_set_id,
        )

        assert linked == 1

        signals = repository.get_signals(scenario["id"])

        assert len(signals) == 1
        assert signals[0]["id"] == signal
        assert "Capability evidence" in (
            signals[0]["relationship_description"]
        )
        assert "0.75" in (
            signals[0]["relationship_description"]
        )

    def test_link_signals_from_parameter_set_empty(
        self,
        repository,
        scenario,
        parameter_set_id,
    ):
        linked = repository.link_signals_from_parameter_set(
            scenario["id"],
            parameter_set_id,
        )

        assert linked == 0
        assert repository.get_signals(scenario["id"]) == []

    def test_link_signals_from_parameter_set_multiple(
        self,
        repository,
        scenario,
        parameter_set_id,
        signal,
        database,
    ):
        database.execute(
            """
            INSERT INTO signals (
                id,
                title,
                description
            )
            VALUES (?, ?, ?)
            """,
            (
                "signal-2",
                "Signal 2",
                "Description",
            ),
        )

        signal_data = [
            (signal, "Capability evidence", 0.75),
            ("signal-2", "Compute evidence", 0.50),
        ]

        for signal_id, description, weight in signal_data:
            database.execute(
                """
                INSERT INTO parameter_set_signals (
                    parameter_set_id,
                    signal_id,
                    influence_description,
                    influence_weight
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    parameter_set_id,
                    signal_id,
                    description,
                    weight,
                ),
            )

        linked = repository.link_signals_from_parameter_set(
            scenario["id"],
            parameter_set_id,
        )

        assert linked == 2

        signals = repository.get_signals(scenario["id"])

        assert len(signals) == 2

        signal_ids = {item["id"] for item in signals}

        assert signal_ids == {
            signal,
            "signal-2",
        }

    def test_link_signals_from_parameter_set_is_idempotent(
        self,
        repository,
        scenario,
        parameter_set_id,
        signal,
    ):
        repository.database.execute(
            """
            INSERT INTO parameter_set_signals (
                parameter_set_id,
                signal_id,
                influence_description,
                influence_weight
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                parameter_set_id,
                signal,
                "Capability evidence",
                0.75,
            ),
        )

        first = repository.link_signals_from_parameter_set(
            scenario["id"],
            parameter_set_id,
        )
        second = repository.link_signals_from_parameter_set(
            scenario["id"],
            parameter_set_id,
        )

        assert first == 1
        assert second == 1
        assert len(repository.get_signals(scenario["id"])) == 1

    def test_link_signals_from_parameter_set_null_description_and_weight(
        self,
        repository,
        scenario,
        parameter_set_id,
        signal,
    ):
        repository.database.execute(
            """
            INSERT INTO parameter_set_signals (
                parameter_set_id,
                signal_id,
                influence_description,
                influence_weight
            )
            VALUES (?, ?, NULL, NULL)
            """,
            (
                parameter_set_id,
                signal,
            ),
        )

        linked = repository.link_signals_from_parameter_set(
            scenario["id"],
            parameter_set_id,
        )

        assert linked == 1
        signals = repository.get_signals(scenario["id"])
        assert len(signals) == 1
        assert signals[0]["id"] == signal

    def test_link_signals_from_parameter_set_invalid_ids(
        self,
        repository,
        scenario,
        parameter_set_id,
    ):
        with pytest.raises(ValueError):
            repository.link_signals_from_parameter_set(
                "",
                parameter_set_id,
            )

        with pytest.raises(ValueError):
            repository.link_signals_from_parameter_set(
                scenario["id"],
                "",
            )


# ==========================================================
# VALIDATION RESULTS
# ==========================================================


class TestValidationResults:

    def test_add_validation_result(self, repository, scenario):
        result = repository.add_validation_result(
            scenario_id=scenario["id"],
            validation_stage="structural",
            validator_name="TestValidator",
            passed=True,
        )

        assert result is not None
        assert result["passed"] is True

    def test_add_failed_validation(self, repository, scenario):
        result = repository.add_validation_result(
            scenario_id=scenario["id"],
            validation_stage="semantic",
            validator_name="TestValidator",
            passed=False,
            errors=["Invalid structure"],
        )

        assert result["passed"] is False
        assert result["errors"] == ["Invalid structure"]

    def test_add_validation_with_metadata(
        self,
        repository,
        scenario,
    ):
        result = repository.add_validation_result(
            scenario_id=scenario["id"],
            validation_stage="structural",
            validator_name="TestValidator",
            passed=True,
            warnings=["Minor warning"],
            correction_iteration=2,
            execution_metadata={"duration": 1.5},
        )

        assert result["warnings"] == ["Minor warning"]
        assert result["correction_iteration"] == 2
        assert result["execution_metadata"] == {"duration": 1.5}

    def test_get_validation_result(self, repository, scenario):
        created = repository.add_validation_result(
            scenario["id"],
            "structural",
            "TestValidator",
            True,
        )

        result = repository.get_validation_result(
            created["id"]
        )

        assert result["id"] == created["id"]

    def test_get_missing_validation_result(self, repository):
        assert repository.get_validation_result("missing") is None

    def test_get_validation_results(self, repository, scenario):
        repository.add_validation_result(
            scenario["id"],
            "structural",
            "Validator",
            True,
        )

        repository.add_validation_result(
            scenario["id"],
            "semantic",
            "Validator",
            False,
        )

        results = repository.get_validation_results(
            scenario["id"]
        )

        assert len(results) == 2

    def test_get_validation_results_empty(
        self,
        repository,
        scenario,
    ):
        assert repository.get_validation_results(
            scenario["id"]
        ) == []

    def test_get_latest_validation_result(
        self,
        repository,
        scenario,
    ):
        repository.add_validation_result(
            scenario["id"],
            "structural",
            "Validator",
            True,
        )

        second = repository.add_validation_result(
            scenario["id"],
            "semantic",
            "Validator",
            False,
        )

        latest = repository.get_latest_validation_result(
            scenario["id"]
        )

        assert latest["id"] == second["id"]

    def test_invalid_validation_stage(self, repository, scenario):
        with pytest.raises(ValueError):
            repository.add_validation_result(
                scenario["id"],
                "",
                "Validator",
                True,
            )

    def test_invalid_validator_name(self, repository, scenario):
        with pytest.raises(ValueError):
            repository.add_validation_result(
                scenario["id"],
                "structural",
                "",
                True,
            )

    def test_invalid_passed_type(self, repository, scenario):
        with pytest.raises(TypeError):
            repository.add_validation_result(
                scenario["id"],
                "structural",
                "Validator",
                1,
            )

    def test_invalid_errors_type(self, repository, scenario):
        with pytest.raises(TypeError):
            repository.add_validation_result(
                scenario["id"],
                "structural",
                "Validator",
                True,
                errors="invalid",
            )

    def test_invalid_warnings_type(self, repository, scenario):
        with pytest.raises(TypeError):
            repository.add_validation_result(
                scenario["id"],
                "structural",
                "Validator",
                True,
                warnings="invalid",
            )

    def test_invalid_execution_metadata(
        self,
        repository,
        scenario,
    ):
        with pytest.raises(TypeError):
            repository.add_validation_result(
                scenario["id"],
                "structural",
                "Validator",
                True,
                execution_metadata=[],
            )

    def test_negative_correction_iteration(
        self,
        repository,
        scenario,
    ):
        with pytest.raises(ValueError):
            repository.add_validation_result(
                scenario["id"],
                "structural",
                "Validator",
                True,
                correction_iteration=-1,
            )

    def test_boolean_correction_iteration(
        self,
        repository,
        scenario,
    ):
        with pytest.raises(ValueError):
            repository.add_validation_result(
                scenario["id"],
                "structural",
                "Validator",
                True,
                correction_iteration=True,
            )


# ==========================================================
# DELETION
# ==========================================================


class TestDeletion:

    def test_delete_existing(self, repository, scenario):
        result = repository.delete(scenario["id"])

        assert result is True
        assert repository.get_by_id(scenario["id"]) is None

    def test_delete_missing(self, repository):
        result = repository.delete("missing")

        assert result is False

    def test_delete_cascades_signals(
        self,
        repository,
        scenario,
        signal,
    ):
        repository.add_signal(
            scenario["id"],
            signal,
        )

        repository.delete(scenario["id"])

        row = repository.database.fetchone(
            """
            SELECT *
            FROM scenario_signals
            WHERE scenario_id = ?
            """,
            (scenario["id"],),
        )

        assert row is None

    def test_delete_cascades_validation_results(
        self,
        repository,
        scenario,
    ):
        repository.add_validation_result(
            scenario["id"],
            "structural",
            "Validator",
            True,
        )

        repository.delete(scenario["id"])

        results = repository.database.fetchall(
            """
            SELECT *
            FROM validation_results
            WHERE scenario_id = ?
            """,
            (scenario["id"],),
        )

        assert results == []


# ==========================================================
# COUNTING
# ==========================================================


class TestCounting:

    def test_count_all(self, repository, scenario):
        assert repository.count() == 1

    def test_count_empty(self, repository):
        assert repository.count() == 0

    def test_count_by_experiment(
        self,
        repository,
        scenario,
        experiment_id,
    ):
        assert repository.count(
            experiment_id=experiment_id
        ) == 1

    def test_count_by_status(self, repository, scenario):
        assert repository.count(status="draft") == 1

    def test_count_by_experiment_and_status(
        self,
        repository,
        scenario,
        experiment_id,
    ):
        assert repository.count(
            experiment_id=experiment_id,
            status="draft",
        ) == 1

    def test_count_invalid_status(self, repository):
        with pytest.raises(ValueError):
            repository.count(status="invalid")


# ==========================================================
# EXISTENCE
# ==========================================================


class TestExistence:

    def test_exists(self, repository, scenario):
        assert repository.exists(scenario["id"]) is True

    def test_not_exists(self, repository):
        assert repository.exists("missing") is False


# ==========================================================
# FOREIGN KEY INTEGRITY
# ==========================================================


class TestForeignKeyIntegrity:

    def test_foreign_keys_enabled(self, database):
        assert database.foreign_keys_enabled() is True

    def test_scenario_requires_experiment(
        self,
        repository,
    ):
        with pytest.raises(DatabaseError) as exc_info:
            repository.create(
                "missing-experiment",
                "missing-parameter-set",
                "speculative",
            )
        assert isinstance(exc_info.value.__cause__, sqlite3.IntegrityError)

    def test_scenario_requires_parameter_set(
        self,
        repository,
        experiment_id,
    ):
        with pytest.raises(DatabaseError) as exc_info:
            repository.create(
                experiment_id,
                "missing-parameter-set",
                "speculative",
            )
        assert isinstance(exc_info.value.__cause__, sqlite3.IntegrityError)

    def test_scenario_signal_requires_scenario(
        self,
        repository,
        signal,
    ):
        with pytest.raises(DatabaseError) as exc_info:
            repository.add_signal(
                "missing-scenario",
                signal,
            )
        assert isinstance(exc_info.value.__cause__, sqlite3.IntegrityError)


# ==========================================================
# JSON SERIALIZATION
# ==========================================================


class TestJSONSerialization:

    def test_structured_data_serialization(self, scenario):
        assert scenario["structured_data"] == {
            "temperature": 25
        }

    def test_assembled_data_serialization(self, scenario):
        assert scenario["assembled_data"] == {
            "result": "test"
        }

    def test_parent_ids_serialization(
        self,
        repository,
        experiment_id,
        parameter_set_id,
    ):
        result = repository.create(
            experiment_id,
            parameter_set_id,
            "speculative",
            parent_scenario_ids=["parent-1"],
        )

        assert result["parent_scenario_ids"] == ["parent-1"]

    def test_nested_json(
        self,
        repository,
        experiment_id,
        parameter_set_id,
    ):
        data = {
            "environment": {
                "temperature": 25,
                "conditions": {
                    "humidity": 60,
                },
            },
            "values": [1, 2, 3],
        }

        result = repository.create(
            experiment_id,
            parameter_set_id,
            "speculative",
            structured_data=data,
        )

        assert result["structured_data"] == data

    def test_unicode_json(
        self,
        repository,
        experiment_id,
        parameter_set_id,
    ):
        data = {
            "description": "Сценарио",
            "name": "未来",
        }

        result = repository.create(
            experiment_id,
            parameter_set_id,
            "speculative",
            structured_data=data,
        )

        assert result["structured_data"] == data

    def test_invalid_json_serialization(self):
        with pytest.raises(ValueError):
            ScenarioRepository._serialize_json(
                {"invalid": object()}
            )
