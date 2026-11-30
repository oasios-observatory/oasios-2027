"""
OASIOS Signal Repository Tests.

Tests:
    - Signal creation
    - Signal retrieval
    - Signal updates
    - Signal deletion
    - Signal search
    - Content hashing
    - Duplicate detection
    - Classification filtering
    - Source filtering
    - Parameter set relationships
    - Scenario relationships
    - Counting and existence checks
    - Pagination
    - Input validation
"""

import pytest

from database.database import Database
from database.repositories.signal_repository import SignalRepository
from database.repositories.experiment_repository import ExperimentRepository
from database.repositories.parameter_repository import ParameterRepository
from database.repositories.scenario_repository import ScenarioRepository


# ============================================================
# FIXTURES
# ============================================================

@pytest.fixture
def database():

    db = Database(
        database_path=":memory:"
    )

    db.initialize()

    yield db

    db.close()


@pytest.fixture
def signal_repository(database):

    return SignalRepository(database)


@pytest.fixture
def experiment_repository(database):

    return ExperimentRepository(database)


@pytest.fixture
def parameter_repository(database):

    return ParameterRepository(database)


@pytest.fixture
def scenario_repository(database):

    return ScenarioRepository(database)


@pytest.fixture
def sample_signal():

    return {
        "title": "Emerging AI Technology",
        "description": "A new development in artificial intelligence.",
        "source_name": "Research Journal",
        "source_url": "https://example.com/research",
        "publication_date": "2026-01-15",
        "collection_date": "2026-01-20",
        "signal_type": "technological",
        "classification": "weak_signal",
        "relevance_score": 0.85,
        "confidence_score": 0.75,
        "content": "A significant development in AI technology.",
        "metadata": {
            "category": "technology",
            "importance": "high",
        },
    }


@pytest.fixture
def created_signal(signal_repository, sample_signal):

    return signal_repository.create(
        **sample_signal
    )


@pytest.fixture
def created_experiment(experiment_repository):

    return experiment_repository.create(
        name="Test Experiment",
        generation_method="evidence_based",
    )


@pytest.fixture
def created_parameter_set(
    parameter_repository,
    created_experiment,
):

    return parameter_repository.create(
        experiment_id=created_experiment["id"],
        generation_method="evidence_based",
        parameters={
            "technology_adoption": 0.75,
            "economic_growth": 0.60,
        },
    )


@pytest.fixture
def created_scenario(
    scenario_repository,
    created_experiment,
    created_parameter_set,
):

    return scenario_repository.create(
        experiment_id=created_experiment["id"],
        parameter_set_id=created_parameter_set["id"],
        generation_method="evidence_based",
        title="Future Technology Scenario",
    )


# ============================================================
# CREATION TESTS
# ============================================================

class TestSignalCreation:

    def test_create_signal(
        self,
        signal_repository,
        sample_signal,
    ):

        signal = signal_repository.create(
            **sample_signal
        )

        assert signal is not None
        assert signal["id"] is not None
        assert signal["title"] == sample_signal["title"]
        assert signal["description"] == sample_signal["description"]
        assert signal["source_name"] == sample_signal["source_name"]
        assert signal["classification"] == "weak_signal"

    def test_create_signal_with_minimal_data(
        self,
        signal_repository,
    ):

        signal = signal_repository.create(
            title="Minimal Signal"
        )

        assert signal["title"] == "Minimal Signal"
        assert signal["metadata"] == {}
        assert signal["content_hash"] is None

    def test_create_signal_generates_uuid(
        self,
        signal_repository,
    ):

        import uuid

        signal = signal_repository.create(
            title="UUID Test"
        )

        parsed_uuid = uuid.UUID(signal["id"])

        assert str(parsed_uuid) == signal["id"]

    def test_create_signal_generates_content_hash(
        self,
        signal_repository,
    ):

        signal = signal_repository.create(
            title="Hash Test",
            content="Unique signal content",
        )

        assert signal["content_hash"] is not None
        assert len(signal["content_hash"]) == 64

    def test_create_signal_serializes_metadata(
        self,
        signal_repository,
        sample_signal,
    ):

        signal = signal_repository.create(
            **sample_signal
        )

        assert isinstance(signal["metadata"], dict)

        assert (
            signal["metadata"]["category"]
            == "technology"
        )

    def test_create_signal_rejects_empty_title(
        self,
        signal_repository,
    ):

        with pytest.raises(ValueError):

            signal_repository.create(
                title=""
            )

    def test_create_signal_rejects_invalid_metadata(
        self,
        signal_repository,
    ):

        with pytest.raises(TypeError):

            signal_repository.create(
                title="Invalid Metadata",
                metadata=["invalid"],
            )

    def test_create_signal_rejects_invalid_score(
        self,
        signal_repository,
    ):

        with pytest.raises(ValueError):

            signal_repository.create(
                title="Invalid Score",
                relevance_score=1.5,
            )

    def test_create_signal_rejects_boolean_score(
        self,
        signal_repository,
    ):

        with pytest.raises(TypeError):

            signal_repository.create(
                title="Boolean Score",
                relevance_score=True,
            )

    def test_create_signal_rejects_non_string_content(
        self,
        signal_repository,
    ):

        with pytest.raises(TypeError):

            signal_repository.create(
                title="Invalid Content",
                content=123,
            )


# ============================================================
# RETRIEVAL TESTS
# ============================================================

class TestSignalRetrieval:

    def test_get_by_id(
        self,
        signal_repository,
        created_signal,
    ):

        signal = signal_repository.get_by_id(
            created_signal["id"]
        )

        assert signal is not None
        assert signal["id"] == created_signal["id"]

    def test_get_by_id_returns_none(
        self,
        signal_repository,
    ):

        signal = signal_repository.get_by_id(
            "nonexistent"
        )

        assert signal is None

    def test_get_by_content_hash(
        self,
        signal_repository,
        created_signal,
    ):

        signal = signal_repository.get_by_content_hash(
            created_signal["content_hash"]
        )

        assert signal is not None
        assert signal["id"] == created_signal["id"]

    def test_get_by_classification(
        self,
        signal_repository,
        created_signal,
    ):

        signals = signal_repository.get_by_classification(
            "weak_signal"
        )

        assert len(signals) == 1
        assert signals[0]["id"] == created_signal["id"]

    def test_get_by_type(
        self,
        signal_repository,
        created_signal,
    ):

        signals = signal_repository.get_by_type(
            "technological"
        )

        assert len(signals) == 1

    def test_get_by_source(
        self,
        signal_repository,
        created_signal,
    ):

        signals = signal_repository.get_by_source(
            "Research Journal"
        )

        assert len(signals) == 1

    def test_get_all(
        self,
        signal_repository,
    ):

        signal_repository.create(title="Signal A")
        signal_repository.create(title="Signal B")
        signal_repository.create(title="Signal C")

        signals = signal_repository.get_all()

        assert len(signals) == 3

    def test_get_all_with_limit(
        self,
        signal_repository,
    ):

        for index in range(5):

            signal_repository.create(
                title=f"Signal {index}"
            )

        signals = signal_repository.get_all(
            limit=2
        )

        assert len(signals) == 2

    def test_get_all_with_offset(
        self,
        signal_repository,
    ):

        for index in range(5):

            signal_repository.create(
                title=f"Signal {index}"
            )

        signals = signal_repository.get_all(
            offset=2
        )

        assert len(signals) == 3

    def test_get_all_rejects_invalid_limit(
        self,
        signal_repository,
    ):

        with pytest.raises(ValueError):

            signal_repository.get_all(
                limit=0
            )

    def test_get_all_rejects_invalid_offset(
        self,
        signal_repository,
    ):

        with pytest.raises(ValueError):

            signal_repository.get_all(
                offset=-1
            )


# ============================================================
# SEARCH TESTS
# ============================================================

class TestSignalSearch:

    def test_search_by_title(
        self,
        signal_repository,
    ):

        signal_repository.create(
            title="Artificial Intelligence Development"
        )

        results = signal_repository.search(
            "Artificial Intelligence"
        )

        assert len(results) == 1

    def test_search_by_description(
        self,
        signal_repository,
    ):

        signal_repository.create(
            title="Signal",
            description="Quantum computing breakthrough",
        )

        results = signal_repository.search(
            "Quantum computing"
        )

        assert len(results) == 1

    def test_search_by_content(
        self,
        signal_repository,
    ):

        signal_repository.create(
            title="Signal",
            content="Advanced robotics development",
        )

        results = signal_repository.search(
            "robotics"
        )

        assert len(results) == 1

    def test_search_with_limit(
        self,
        signal_repository,
    ):

        for index in range(5):

            signal_repository.create(
                title=f"Technology Signal {index}"
            )

        results = signal_repository.search(
            "Technology",
            limit=2,
        )

        assert len(results) == 2

    def test_search_rejects_empty_query(
        self,
        signal_repository,
    ):

        with pytest.raises(ValueError):

            signal_repository.search("")


# ============================================================
# UPDATE TESTS
# ============================================================

class TestSignalUpdate:

    def test_update_title(
        self,
        signal_repository,
        created_signal,
    ):

        updated = signal_repository.update(
            created_signal["id"],
            title="Updated Signal",
        )

        assert updated["title"] == "Updated Signal"

    def test_update_classification(
        self,
        signal_repository,
        created_signal,
    ):

        updated = signal_repository.update(
            created_signal["id"],
            classification="emerging_trend",
        )

        assert updated["classification"] == "emerging_trend"

    def test_update_metadata(
        self,
        signal_repository,
        created_signal,
    ):

        updated = signal_repository.update(
            created_signal["id"],
            metadata={
                "category": "economics",
            },
        )

        assert updated["metadata"]["category"] == "economics"

    def test_update_content_recalculates_hash(
        self,
        signal_repository,
        created_signal,
    ):

        original_hash = created_signal["content_hash"]

        updated = signal_repository.update(
            created_signal["id"],
            content="Completely different content",
        )

        assert updated["content_hash"] != original_hash

    def test_update_nonexistent_signal(
        self,
        signal_repository,
    ):

        updated = signal_repository.update(
            "nonexistent",
            title="Updated",
        )

        assert updated is None

    def test_update_rejects_invalid_field(
        self,
        signal_repository,
        created_signal,
    ):

        with pytest.raises(ValueError):

            signal_repository.update(
                created_signal["id"],
                invalid_field="value",
            )

    def test_update_rejects_invalid_score(
        self,
        signal_repository,
        created_signal,
    ):

        with pytest.raises(ValueError):

            signal_repository.update(
                created_signal["id"],
                confidence_score=2.0,
            )

    def test_update_rejects_invalid_metadata(
        self,
        signal_repository,
        created_signal,
    ):

        with pytest.raises(TypeError):

            signal_repository.update(
                created_signal["id"],
                metadata="invalid",
            )

    def test_update_without_fields(
        self,
        signal_repository,
        created_signal,
    ):

        updated = signal_repository.update(
            created_signal["id"]
        )

        assert updated["id"] == created_signal["id"]


# ============================================================
# DUPLICATE DETECTION TESTS
# ============================================================

class TestSignalDeduplication:

    def test_duplicate_content_returns_existing_signal(
        self,
        signal_repository,
    ):

        first = signal_repository.create(
            title="Original Signal",
            content="Identical content",
        )

        second = signal_repository.create(
            title="Duplicate Signal",
            content="Identical content",
        )

        assert first["id"] == second["id"]

    def test_different_content_creates_different_signals(
        self,
        signal_repository,
    ):

        first = signal_repository.create(
            title="Signal A",
            content="Content A",
        )

        second = signal_repository.create(
            title="Signal B",
            content="Content B",
        )

        assert first["id"] != second["id"]

    def test_exists_by_content_hash(
        self,
        signal_repository,
        created_signal,
    ):

        assert signal_repository.exists_by_content_hash(
            created_signal["content_hash"]
        )

    def test_nonexistent_content_hash(
        self,
        signal_repository,
    ):

        assert not signal_repository.exists_by_content_hash(
            "nonexistent"
        )


# ============================================================
# PARAMETER SET RELATIONSHIP TESTS
# ============================================================

class TestSignalParameterRelationships:

    def test_get_parameter_sets(
        self,
        signal_repository,
        parameter_repository,
        created_signal,
        created_parameter_set,
    ):

        parameter_repository.add_signal(
            parameter_set_id=created_parameter_set["id"],
            signal_id=created_signal["id"],
            influence_description="Influences technology adoption",
            influence_weight=0.85,
        )

        results = signal_repository.get_parameter_sets(
            created_signal["id"]
        )

        assert len(results) == 1

        assert (
            results[0]["id"]
            == created_parameter_set["id"]
        )

        assert results[0]["influence_weight"] == 0.85

    def test_get_parameter_sets_without_relationships(
        self,
        signal_repository,
        created_signal,
    ):

        results = signal_repository.get_parameter_sets(
            created_signal["id"]
        )

        assert results == []


# ============================================================
# SCENARIO RELATIONSHIP TESTS
# ============================================================

class TestSignalScenarioRelationships:

    def test_get_scenarios(
        self,
        signal_repository,
        scenario_repository,
        created_signal,
        created_scenario,
    ):

        scenario_repository.add_signal(
            scenario_id=created_scenario["id"],
            signal_id=created_signal["id"],
            relationship_description="Supports the scenario",
        )

        results = signal_repository.get_scenarios(
            created_signal["id"]
        )

        assert len(results) == 1

        assert (
            results[0]["id"]
            == created_scenario["id"]
        )

        assert (
            results[0]["relationship_description"]
            == "Supports the scenario"
        )

    def test_get_scenarios_without_relationships(
        self,
        signal_repository,
        created_signal,
    ):

        results = signal_repository.get_scenarios(
            created_signal["id"]
        )

        assert results == []


# ============================================================
# DELETE TESTS
# ============================================================

class TestSignalDeletion:

    def test_delete_signal(
        self,
        signal_repository,
        created_signal,
    ):

        deleted = signal_repository.delete(
            created_signal["id"]
        )

        assert deleted is True

        assert not signal_repository.exists(
            created_signal["id"]
        )

    def test_delete_nonexistent_signal(
        self,
        signal_repository,
    ):

        deleted = signal_repository.delete(
            "nonexistent"
        )

        assert deleted is False

    def test_delete_signal_with_parameter_relationship(
        self,
        signal_repository,
        parameter_repository,
        created_signal,
        created_parameter_set,
    ):

        parameter_repository.add_signal(
            parameter_set_id=created_parameter_set["id"],
            signal_id=created_signal["id"],
        )

        with pytest.raises(Exception):

            signal_repository.delete(
                created_signal["id"]
            )

    def test_delete_signal_with_scenario_relationship(
        self,
        signal_repository,
        scenario_repository,
        created_signal,
        created_scenario,
    ):

        scenario_repository.add_signal(
            scenario_id=created_scenario["id"],
            signal_id=created_signal["id"],
        )

        with pytest.raises(Exception):

            signal_repository.delete(
                created_signal["id"]
            )


# ============================================================
# COUNT AND EXISTENCE TESTS
# ============================================================

class TestSignalCountAndExistence:

    def test_count_all(
        self,
        signal_repository,
    ):

        signal_repository.create(title="Signal A")
        signal_repository.create(title="Signal B")
        signal_repository.create(title="Signal C")

        assert signal_repository.count() == 3

    def test_count_by_classification(
        self,
        signal_repository,
    ):

        signal_repository.create(
            title="Signal A",
            classification="weak_signal",
        )

        signal_repository.create(
            title="Signal B",
            classification="weak_signal",
        )

        signal_repository.create(
            title="Signal C",
            classification="trend",
        )

        assert (
            signal_repository.count(
                classification="weak_signal"
            )
            == 2
        )

    def test_count_by_signal_type(
        self,
        signal_repository,
    ):

        signal_repository.create(
            title="Signal A",
            signal_type="technological",
        )

        signal_repository.create(
            title="Signal B",
            signal_type="technological",
        )

        assert (
            signal_repository.count(
                signal_type="technological"
            )
            == 2
        )

    def test_count_by_source(
        self,
        signal_repository,
    ):

        signal_repository.create(
            title="Signal A",
            source_name="Source A",
        )

        signal_repository.create(
            title="Signal B",
            source_name="Source A",
        )

        assert (
            signal_repository.count(
                source_name="Source A"
            )
            == 2
        )

    def test_exists(
        self,
        signal_repository,
        created_signal,
    ):

        assert signal_repository.exists(
            created_signal["id"]
        )

    def test_does_not_exist(
        self,
        signal_repository,
    ):

        assert not signal_repository.exists(
            "nonexistent"
        )
