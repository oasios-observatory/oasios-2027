from __future__ import annotations

import random
from typing import Any

from genetic_algorithm.crossover import ParameterCrossover
from genetic_algorithm.evolution_manager import EvolutionManager
from genetic_algorithm.fitness import FitnessEvaluator
from genetic_algorithm.mutation import ParameterMutation
from genetic_algorithm.population import PopulationManager
from genetic_algorithm.selection import ParentSelection
from parameter_engine.genetic_generator import GeneticParameterGenerator
from parameter_engine.parameter_validator import ParameterValidator
from parameter_engine.speculative_generator import SpeculativeParameterGenerator


def _scalar_fitness(eval_result: Any) -> float:
    if isinstance(eval_result, (int, float)):
        return float(eval_result)
    if isinstance(eval_result, dict):
        for key in ("overall", "total", "fitness", "score"):
            if key in eval_result and isinstance(eval_result[key], (int, float)):
                return float(eval_result[key])
        numeric_vals = [
            float(v) for v in eval_result.values() if isinstance(v, (int, float))
        ]
        if numeric_vals:
            return sum(numeric_vals) / len(numeric_vals)
    raise TypeError(f"Unsupported fitness evaluation output: {type(eval_result)!r}")


def test_genetic_operators_preserve_schema_and_determinism():
    validator = ParameterValidator()
    spec_gen = SpeculativeParameterGenerator(validator=validator)
    rng = random.Random(50)

    pop_mgr = PopulationManager(validator=validator, speculative_generator=spec_gen)
    pop = pop_mgr.initialize_population(size=6, seed=50)
    assert len(pop) == 6
    for ind in pop:
        assert validator.validate(ind).valid

    fitness_eval = FitnessEvaluator()
    raw_evals = [fitness_eval.evaluate(ind, reference_population=pop) for ind in pop]
    scores = [_scalar_fitness(res) for res in raw_evals]
    assert len(scores) == len(pop)

    selector = ParentSelection()
    picked = selector.tournament_select(pop, scores, tournament_size=3, rng=rng)
    assert isinstance(picked, dict)
    elites = selector.select_elites(pop, scores, elite_count=2)
    assert len(elites) == 2

    crossover = ParameterCrossover(crossover_rate=0.8)
    child_a, child_b = crossover.uniform_crossover(pop[0], pop[1], rng=rng)
    assert validator.validate(child_a).valid
    assert validator.validate(child_b).valid

    blended = crossover.arithmetic_blend(pop[0], pop[1], alpha=0.5, rng=rng)
    assert validator.validate(blended).valid

    mutator = ParameterMutation(mutation_rate=0.5, sigma=0.15)
    mutated = mutator.mutate(child_a, rng=rng)
    assert validator.validate(mutated).valid


def test_genetic_parameter_generator_seed_reproducibility():
    validator = ParameterValidator()
    spec_gen = SpeculativeParameterGenerator(validator=validator)
    seed_pop = [spec_gen.generate_parameters(random_seed=100 + i) for i in range(4)]

    gen_a = GeneticParameterGenerator(validator=validator)
    gen_b = GeneticParameterGenerator(validator=validator)

    out_a1 = gen_a.generate_parameters(random_seed=777, population=seed_pop)
    out_a2 = gen_a.generate_parameters(random_seed=777, population=seed_pop)
    out_b1 = gen_b.generate_parameters(random_seed=777, population=seed_pop)

    assert validator.validate(out_a1).valid
    assert out_a1 == out_a2 == out_b1


def test_evolution_manager_steps_generations_deterministically():
    validator = ParameterValidator()
    spec_gen = SpeculativeParameterGenerator(validator=validator)

    def _make_manager() -> EvolutionManager:
        return EvolutionManager(
            config=None,
            logger_manager=None,
            validator=validator,
            population_manager=PopulationManager(
                validator=validator,
                speculative_generator=spec_gen,
            ),
            fitness_evaluator=FitnessEvaluator(),
            selector=ParentSelection(),
            crossover=ParameterCrossover(crossover_rate=0.8),
            mutation=ParameterMutation(mutation_rate=0.25, sigma=0.15),
            elite_count=1,
            tournament_size=3,
            max_validation_retries=3,
        )

    mgr_1 = _make_manager()
    mgr_2 = _make_manager()

    run_1 = mgr_1.run_evolution(population_size=6, generations=2, seed=99)
    run_2 = mgr_2.run_evolution(population_size=6, generations=2, seed=99)

    assert run_1.generations == run_2.generations
    assert run_1.final_population == run_2.final_population
    assert run_1.best_fitness == run_2.best_fitness
    assert len(run_1.generations) == 2
    assert len(run_1.final_population) == 6
    assert all(validator.validate(cfg).valid for cfg in run_1.final_population)
