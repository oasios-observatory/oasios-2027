"""Tests for OASIOS Evolution Repository."""

import pytest

from database.database import Database, DatabaseError
from database.repositories.experiment_repository import (
    ExperimentRepository,
)
from database.repositories.parameter_repository import (
    ParameterRepository,
)
from database.repositories.evolution_repository import (
    EvolutionRepository,
)


@pytest.fixture
def database(tmp_path):
    db = Database(
        database_path=str(tmp_path / "test_evolution.db")
    )

    db.initialize()

    yield db

    db.close()


@pytest.fixture
def experiment(database):
    repository = ExperimentRepository(database)

    return repository.create(
        name="Evolution Test",
        generation_method="genetic",
        configuration={
            "population_size": 10,
            "mutation_rate": 0.1,
        },
    )


@pytest.fixture
def parameter_repository(database):
    return ParameterRepository(database)


@pytest.fixture
def parameter_sets(parameter_repository, experiment):
    return [
        parameter_repository.create(
            experiment_id=experiment["id"],
            generation_method="genetic",
            parameters={
                "temperature": 0.5 + index * 0.1,
                "creativity": 0.7,
            },
            random_seed=index,
        )
        for index in range(3)
    ]


@pytest.fixture
def repository(database):
    return EvolutionRepository(database)


@pytest.fixture
def sample_generation(
    repository,
    experiment,
):
    return repository.create_generation(
        experiment_id=experiment["id"],
        generation_number=0,
        population_size=3,
        configuration={
            "mutation_rate": 0.1,
            "crossover_rate": 0.8,
        },
        statistics={
            "average_fitness": 0.75,
            "best_fitness": 0.92,
        },
    )


@pytest.fixture
def sample_individual(
    repository,
    sample_generation,
    parameter_sets,
):
    return repository.create_individual(
        generation_id=sample_generation["id"],
        parameter_set_id=parameter_sets[0]["id"],
        fitness={
            "accuracy": 0.95,
            "stability": 0.88,
            "overall": 0.92,
        },
    )


# ============================================================
# INITIALIZATION
# ============================================================

def test_repository_initialization(database):
    repository = EvolutionRepository(database)

    assert repository.database is database


def test_invalid_database_instance():
    with pytest.raises(TypeError):
        EvolutionRepository("invalid")


# ============================================================
# GENERATION CREATION
# ============================================================

def test_create_generation(
    repository,
    experiment,
):
    generation = repository.create_generation(
        experiment_id=experiment["id"],
        generation_number=0,
        population_size=10,
    )

    assert generation is not None
    assert generation["experiment_id"] == experiment["id"]
    assert generation["generation_number"] == 0
    assert generation["population_size"] == 10


def test_create_generation_with_configuration(
    repository,
    experiment,
):
    configuration = {
        "mutation_rate": 0.15,
        "crossover_rate": 0.8,
    }

    generation = repository.create_generation(
        experiment_id=experiment["id"],
        generation_number=1,
        population_size=20,
        configuration=configuration,
    )

    assert generation["configuration"] == configuration


def test_create_generation_with_statistics(
    repository,
    experiment,
):
    statistics = {
        "average_fitness": 0.75,
        "best_fitness": 0.95,
        "worst_fitness": 0.35,
    }

    generation = repository.create_generation(
        experiment_id=experiment["id"],
        generation_number=0,
        population_size=10,
        statistics=statistics,
    )

    assert generation["statistics"] == statistics


def test_create_generation_generates_unique_ids(
    repository,
    experiment,
):
    first = repository.create_generation(
        experiment["id"], 0, 10
    )

    second = repository.create_generation(
        experiment["id"], 1, 10
    )

    assert first["id"] != second["id"]


def test_create_generation_rejects_duplicate_number(
    repository,
    sample_generation,
    experiment,
):
    with pytest.raises(DatabaseError):
        repository.create_generation(
            experiment_id=experiment["id"],
            generation_number=0,
            population_size=10,
        )


def test_create_generation_rejects_invalid_population(
    repository,
    experiment,
):
    with pytest.raises((ValueError, TypeError, DatabaseError)):
        repository.create_generation(
            experiment["id"], 0, 0
        )


def test_create_generation_rejects_invalid_number(
    repository,
    experiment,
):
    with pytest.raises((ValueError, TypeError, DatabaseError)):
        repository.create_generation(
            experiment["id"], -1, 10
        )


def test_create_generation_rejects_missing_experiment(
    repository,
):
    with pytest.raises(DatabaseError):
        repository.create_generation(
            experiment_id="missing-experiment",
            generation_number=0,
            population_size=10,
        )


# ============================================================
# GENERATION RETRIEVAL
# ============================================================

def test_get_generation_by_id(
    repository,
    sample_generation,
):
    result = repository.get_generation_by_id(
        sample_generation["id"]
    )

    assert result is not None
    assert result["id"] == sample_generation["id"]


def test_get_generation_by_id_returns_none(
    repository,
):
    assert repository.get_generation_by_id(
        "missing-id"
    ) is None


def test_get_generations_by_experiment(
    repository,
    experiment,
):
    repository.create_generation(
        experiment["id"], 0, 10
    )

    repository.create_generation(
        experiment["id"], 1, 10
    )

    generations = repository.get_generations_by_experiment(
        experiment["id"]
    )

    assert len(generations) == 2


def test_get_generations_are_ordered(
    repository,
    experiment,
):
    repository.create_generation(
        experiment["id"], 0, 10
    )

    repository.create_generation(
        experiment["id"], 1, 10
    )

    generations = repository.get_generations_by_experiment(
        experiment["id"]
    )

    assert [
        item["generation_number"]
        for item in generations
    ] == [0, 1]


def test_get_all_generations(
    repository,
    experiment,
):
    repository.create_generation(
        experiment["id"], 0, 10
    )

    repository.create_generation(
        experiment["id"], 1, 10
    )

    assert len(repository.get_all_generations()) == 2


# ============================================================
# GENERATION UPDATE
# ============================================================

def test_update_generation(
    repository,
    sample_generation,
):
    updated = repository.update_generation(
        sample_generation["id"],
        statistics={
            "average_fitness": 0.85,
            "best_fitness": 0.98,
        },
    )

    assert updated["statistics"]["average_fitness"] == 0.85


def test_update_generation_configuration(
    repository,
    sample_generation,
):
    configuration = {
        "mutation_rate": 0.2,
    }

    updated = repository.update_generation(
        sample_generation["id"],
        configuration=configuration,
    )

    assert updated["configuration"] == configuration


def test_update_missing_generation(repository):
    result = repository.update_generation(
        "missing-id",
        statistics={},
    )

    assert result is None


# ============================================================
# GENERATION DELETION
# ============================================================

def test_delete_generation(
    repository,
    sample_generation,
):
    result = repository.delete_generation(
        sample_generation["id"]
    )

    assert result is True

    assert repository.get_generation_by_id(
        sample_generation["id"]
    ) is None


def test_delete_missing_generation(repository):
    assert repository.delete_generation(
        "missing-id"
    ) is False


# ============================================================
# INDIVIDUAL CREATION
# ============================================================

def test_create_individual(
    repository,
    sample_generation,
    parameter_sets,
):
    individual = repository.create_individual(
        generation_id=sample_generation["id"],
        parameter_set_id=parameter_sets[0]["id"],
        fitness={
            "accuracy": 0.95,
            "overall": 0.92,
        },
    )

    assert individual is not None

    assert individual["generation_id"] == (
        sample_generation["id"]
    )

    assert individual["parameter_set_id"] == (
        parameter_sets[0]["id"]
    )

    assert individual["fitness"]["overall"] == 0.92


def test_create_individual_without_fitness(
    repository,
    sample_generation,
    parameter_sets,
):
    individual = repository.create_individual(
        sample_generation["id"],
        parameter_sets[0]["id"],
    )

    assert individual["fitness"] == {}


def test_create_individual_with_parents(
    repository,
    sample_generation,
    parameter_sets,
):
    parent_1 = repository.create_individual(
        sample_generation["id"],
        parameter_sets[0]["id"],
    )

    parent_2 = repository.create_individual(
        sample_generation["id"],
        parameter_sets[1]["id"],
    )

    child = repository.create_individual(
        generation_id=sample_generation["id"],
        parameter_set_id=parameter_sets[2]["id"],
        parent_1_id=parent_1["id"],
        parent_2_id=parent_2["id"],
    )

    assert child["parent_1_id"] == parent_1["id"]
    assert child["parent_2_id"] == parent_2["id"]


def test_create_individual_rejects_self_parent(
    repository,
    sample_generation,
    parameter_sets,
):
    with pytest.raises((ValueError, DatabaseError)):
        repository.create_individual(
            generation_id=sample_generation["id"],
            parameter_set_id=parameter_sets[0]["id"],
            parent_1_id="invalid-self-reference",
        )


def test_create_individual_rejects_missing_generation(
    repository,
    parameter_sets,
):
    with pytest.raises(DatabaseError):
        repository.create_individual(
            generation_id="missing-generation",
            parameter_set_id=parameter_sets[0]["id"],
        )


def test_create_individual_rejects_missing_parameter_set(
    repository,
    sample_generation,
):
    with pytest.raises(DatabaseError):
        repository.create_individual(
            generation_id=sample_generation["id"],
            parameter_set_id="missing-parameter",
        )


# ============================================================
# INDIVIDUAL RETRIEVAL
# ============================================================

def test_get_individual_by_id(
    repository,
    sample_individual,
):
    result = repository.get_individual_by_id(
        sample_individual["id"]
    )

    assert result is not None
    assert result["id"] == sample_individual["id"]


def test_get_individual_by_id_returns_none(
    repository,
):
    assert repository.get_individual_by_id(
        "missing-id"
    ) is None


def test_get_individuals_by_generation(
    repository,
    sample_generation,
    parameter_sets,
):
    for parameter_set in parameter_sets:
        repository.create_individual(
            sample_generation["id"],
            parameter_set["id"],
        )

    individuals = repository.get_individuals_by_generation(
        sample_generation["id"]
    )

    assert len(individuals) == 3


def test_get_all_individuals(
    repository,
    sample_generation,
    parameter_sets,
):
    for parameter_set in parameter_sets:
        repository.create_individual(
            sample_generation["id"],
            parameter_set["id"],
        )

    assert len(repository.get_all_individuals()) == 3


# ============================================================
# FITNESS AND RANKING
# ============================================================

def test_update_individual_fitness(
    repository,
    sample_individual,
):
    fitness = {
        "accuracy": 0.99,
        "stability": 0.95,
        "overall": 0.97,
    }

    updated = repository.update_individual_fitness(
        sample_individual["id"],
        fitness,
    )

    assert updated["fitness"] == fitness


def test_update_individual_rank(
    repository,
    sample_individual,
):
    updated = repository.update_individual_rank(
        sample_individual["id"],
        1,
    )

    assert updated["rank"] == 1


def test_update_individual_rank_rejects_zero(
    repository,
    sample_individual,
):
    with pytest.raises((ValueError, DatabaseError)):
        repository.update_individual_rank(
            sample_individual["id"],
            0,
        )


def test_get_ranked_individuals(
    repository,
    sample_generation,
    parameter_sets,
):
    individuals = []

    for parameter_set in parameter_sets:
        individuals.append(
            repository.create_individual(
                sample_generation["id"],
                parameter_set["id"],
            )
        )

    for rank, individual in enumerate(individuals, start=1):
        repository.update_individual_rank(
            individual["id"],
            rank,
        )

    ranked = repository.get_ranked_individuals(
        sample_generation["id"]
    )

    assert len(ranked) == 3

    assert [
        item["rank"]
        for item in ranked
    ] == [1, 2, 3]


# ============================================================
# PARENT RELATIONSHIPS
# ============================================================

def test_get_individual_children(
    repository,
    sample_generation,
    parameter_sets,
):
    parent = repository.create_individual(
        sample_generation["id"],
        parameter_sets[0]["id"],
    )

    child = repository.create_individual(
        generation_id=sample_generation["id"],
        parameter_set_id=parameter_sets[1]["id"],
        parent_1_id=parent["id"],
    )

    children = repository.get_individual_children(
        parent["id"]
    )

    assert len(children) == 1
    assert children[0]["id"] == child["id"]


def test_delete_parent_preserves_child(
    repository,
    sample_generation,
    parameter_sets,
):
    parent = repository.create_individual(
        sample_generation["id"],
        parameter_sets[0]["id"],
    )

    child = repository.create_individual(
        generation_id=sample_generation["id"],
        parameter_set_id=parameter_sets[1]["id"],
        parent_1_id=parent["id"],
    )

    repository.delete_individual(parent["id"])

    surviving_child = repository.get_individual_by_id(
        child["id"]
    )

    assert surviving_child is not None
    assert surviving_child["parent_1_id"] is None


# ============================================================
# INDIVIDUAL DELETION
# ============================================================

def test_delete_individual(
    repository,
    sample_individual,
):
    result = repository.delete_individual(
        sample_individual["id"]
    )

    assert result is True

    assert repository.get_individual_by_id(
        sample_individual["id"]
    ) is None


def test_delete_missing_individual(repository):
    assert repository.delete_individual(
        "missing-id"
    ) is False


# ============================================================
# COUNT AND EXISTENCE
# ============================================================

def test_count_generations(
    repository,
    experiment,
):
    repository.create_generation(
        experiment["id"], 0, 10
    )

    repository.create_generation(
        experiment["id"], 1, 10
    )

    assert repository.count_generations() == 2


def test_count_individuals(
    repository,
    sample_generation,
    parameter_sets,
):
    for parameter_set in parameter_sets:
        repository.create_individual(
            sample_generation["id"],
            parameter_set["id"],
        )

    assert repository.count_individuals() == 3


def test_generation_exists(
    repository,
    sample_generation,
):
    assert repository.generation_exists(
        sample_generation["id"]
    ) is True

    assert repository.generation_exists(
        "missing-id"
    ) is False


def test_individual_exists(
    repository,
    sample_individual,
):
    assert repository.individual_exists(
        sample_individual["id"]
    ) is True

    assert repository.individual_exists(
        "missing-id"
    ) is False


# ============================================================
# DATABASE INTEGRITY
# ============================================================

def test_database_integrity(
    repository,
    sample_individual,
):
    assert repository.database.integrity_check()

    assert repository.database.foreign_keys_enabled()

