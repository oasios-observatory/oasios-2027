"""Tests for OASIOS Genetic Algorithm subsystem and GeneticParameterGenerator."""

from __future__ import annotations

import random
from typing import Any

import pytest

from database.database import Database
from database.repositories.experiment_repository import ExperimentRepository
from database.repositories.parameter_repository import ParameterRepository
from genetic_algorithm.crossover import CrossoverError, ParameterCrossover
from genetic_algorithm.evolution_manager import EvolutionError, EvolutionManager
from genetic_algorithm.fitness import FitnessEvaluator, FitnessWeights
from genetic_algorithm.mutation import MutationError, ParameterMutation
from genetic_algorithm.population import PopulationError, PopulationManager
from genetic_algorithm.selection import ParentSelection, SelectionError
from parameter_engine.genetic_generator import GeneticParameterGenerator
from parameter_engine.parameter_generator import ParameterGenerationError
from parameter_engine.parameter_validator import ParameterValidator


def make_sample_individual(
    *,
    horizon_years: int = 12,
    rsi_rate: float = 0.4,
    market_structure: str = "oligopoly",
    frontier_actor_count: int = 4,
    corrigibility: str = "conditionally_stable",
    deception_risk: float = 0.25,
    takeoff_speed: str = "moderate_years",
) -> dict[str, Any]:
    """Build a schema-valid ASIParameterConfiguration dictionary for testing."""
    return {
        "ai_capability_progression": {
            "pace": "steady",
            "recursive_self_improvement_rate": rsi_rate,
            "horizon_years": horizon_years,
        },
        "technological_development": {
            "compute_scaling": "exponential",
            "algorithmic_efficiency_gain": 0.45,
            "hardware_bottleneck": "energy",
        },
        "ai_architecture": {
            "paradigm": "hybrid_collective",
            "agentic_autonomy": 0.55,
            "interpretability_level": 0.6,
        },
        "economic_transformation": {
            "automation_displacement": 0.5,
            "productivity_multiplier": 4.5,
            "distribution_model": "public_compute_dividends",
        },
        "governance_regime": {
            "regulatory_model": "national_licensing",
            "enforcement_capacity": 0.65,
            "international_coordination": "multilateral_partial",
        },
        "alignment_and_control": {
            "alignment_maturity": 0.6,
            "corrigibility": corrigibility,
            "deception_risk": deception_risk,
        },
        "geopolitical_competition": {
            "race_intensity": 0.55,
            "polarity": "multipolar",
            "espionage_and_proliferation": "moderate_leakage",
        },
        "human_ai_relationship": {
            "integration_mode": "cognitive_augmentation",
            "human_agency_preservation": 0.7,
            "societal_trust": 0.65,
        },
        "technological_concentration": {
            "market_structure": market_structure,
            "open_source_viability": 0.5,
            "frontier_actor_count": frontier_actor_count,
        },
        "asi_emergence": {
            "emergence_mode": "distributed_collective_intelligence",
            "takeoff_speed": takeoff_speed,
            "strategic_decisiveness": 0.5,
        },
    }


def test_population_manager_initialization_and_replay() -> None:
    validator = ParameterValidator()
    pop_mgr = PopulationManager(validator=validator)

    pop_a = pop_mgr.initialize_population(size=5, seed=42)
    pop_b = pop_mgr.initialize_population(size=5, seed=42)

    assert len(pop_a) == 5
    assert pop_a == pop_b
    for ind in pop_a:
        assert validator.validate(ind).valid

    seeded = [make_sample_individual(horizon_years=15)]
    combined = pop_mgr.initialize_population(size=3, seed=7, seed_individuals=seeded)
    assert len(combined) == 3
    assert combined[0]["ai_capability_progression"]["horizon_years"] == 15

    with pytest.raises(PopulationError):
        pop_mgr.initialize_population(size=0, seed=1)


def test_fitness_evaluator_bounds_and_consistency_penalty() -> None:
    evaluator = FitnessEvaluator(weights=FitnessWeights())
    valid_ind = make_sample_individual()
    inconsistent_ind = make_sample_individual(
        market_structure="monopoly",
        frontier_actor_count=12,
        corrigibility="verified_corrigible",
        deception_risk=0.9,
    )

    valid_eval = evaluator.evaluate(
        valid_ind, reference_population=[valid_ind, inconsistent_ind]
    )
    bad_eval = evaluator.evaluate(
        inconsistent_ind, reference_population=[valid_ind, inconsistent_ind]
    )

    for key in (
        "novelty",
        "diversity",
        "consistency",
        "plausibility",
        "strategic_significance",
        "fitness",
    ):
        assert 0.0 <= valid_eval[key] <= 1.0
        assert 0.0 <= bad_eval[key] <= 1.0

    assert bad_eval["consistency"] < valid_eval["consistency"]


def test_selection_operators_and_errors() -> None:
    selector = ParentSelection()
    pop = [
        make_sample_individual(horizon_years=5),
        make_sample_individual(horizon_years=15),
        make_sample_individual(horizon_years=25),
    ]
    scores = [0.1, 0.9, 0.5]

    elites = selector.select_elites(pop, scores, elite_count=2)
    assert len(elites) == 2
    assert elites[0]["ai_capability_progression"]["horizon_years"] == 15

    rng = random.Random(123)
    picked = selector.tournament_select(pop, scores, tournament_size=2, rng=rng)
    assert ParameterValidator().validate(picked).valid

    roulette_picked = selector.roulette_select(pop, scores, rng=random.Random(123))
    assert ParameterValidator().validate(roulette_picked).valid

    with pytest.raises(SelectionError):
        selector.tournament_select([], [], tournament_size=2)
    with pytest.raises(SelectionError):
        selector.tournament_select(pop, [0.5], tournament_size=2)


def test_crossover_and_mutation_preserve_validity() -> None:
    validator = ParameterValidator()
    crossover = ParameterCrossover(crossover_rate=1.0)
    mutation = ParameterMutation(mutation_rate=1.0, sigma=0.15)

    parent_a = make_sample_individual(
        horizon_years=8,
        rsi_rate=0.2,
        market_structure="monopoly",
        frontier_actor_count=10,
        corrigibility="verified_corrigible",
        deception_risk=0.85,
    )
    parent_b = make_sample_individual(horizon_years=20, rsi_rate=0.8)

    child_a, child_b = crossover.uniform_crossover(
        parent_a, parent_b, rng=random.Random(99)
    )
    blended = crossover.arithmetic_blend(
        parent_a, parent_b, alpha=0.4, rng=random.Random(99)
    )
    mutated_a = mutation.mutate(child_a, rng=random.Random(99))
    mutated_b = mutation.mutate(child_b, rng=random.Random(99))
    mutated_blend = mutation.mutate(blended, rng=random.Random(99))

    for candidate in (mutated_a, mutated_b, mutated_blend):
        res = validator.validate(candidate)
        assert res.valid, f"Expected valid candidate, got errors: {res.errors}"

    with pytest.raises(CrossoverError):
        crossover.uniform_crossover(parent_a, "not-a-dict")  # type: ignore[arg-type]
    with pytest.raises(MutationError):
        mutation.mutate("not-a-dict")  # type: ignore[arg-type]


def test_evolution_manager_reproducible_run() -> None:
    validator = ParameterValidator()
    manager = EvolutionManager(validator=validator, elite_count=1, tournament_size=2)

    run_one = manager.run_evolution(population_size=6, generations=3, seed=2026)
    run_two = manager.run_evolution(population_size=6, generations=3, seed=2026)

    assert len(run_one.generations) == 3
    assert run_one.best_fitness == pytest.approx(run_two.best_fitness)
    assert run_one.final_population == run_two.final_population
    assert validator.validate(run_one.best_individual).valid

    with pytest.raises(EvolutionError):
        manager.run_evolution(population_size=4, generations=0, seed=1)


def test_genetic_parameter_generator_and_repository_persistence(tmp_path) -> None:
    db_path = tmp_path / "test_ga.db"
    db = Database(database_path=str(db_path))
    db.initialize()

    exp_repo = ExperimentRepository(db)
    param_repo = ParameterRepository(db)
    validator = ParameterValidator()

    exp_record = exp_repo.create(
        name="GA Parameter Test",
        description="Verify genetic parameter generation and persistence",
        generation_method="genetic",
        random_seed=77,
    )
    experiment_id = exp_record["id"]

    pop_mgr = PopulationManager(validator=validator)
    seed_pop = pop_mgr.initialize_population(size=4, seed=77)

    gen = GeneticParameterGenerator(
        validator=validator,
        parameter_repository=param_repo,
    )

    params_a = gen.generate_parameters(random_seed=501, population=seed_pop)
    params_b = gen.generate_parameters(random_seed=501, population=seed_pop)
    assert params_a == params_b
    assert validator.validate(params_a).valid

    persisted = gen.generate_and_persist(
        experiment_id=experiment_id,
        random_seed=502,
        population=seed_pop,
        metadata={"generation_index": 1},
    )
    assert persisted["id"]
    assert persisted["experiment_id"] == experiment_id
    assert persisted["generation_method"] == "genetic"
    assert validator.validate(persisted["parameters"]).valid

    with pytest.raises(ParameterGenerationError):
        gen.generate_parameters(random_seed=1, population=[])
