"""
OASIOS Full Cross-Repository Integration Tests.

Tests coordinated persistence and relational integrity across:
    - Database
    - ExperimentRepository
    - ParameterRepository
    - ScenarioRepository
    - SignalRepository
    - EvolutionRepository

Verifies:
    - End-to-end experiment -> parameter set -> scenario -> validation lifecycle
    - Bidirectional signal relationships with parameter sets and scenarios
    - Signal deletion protection and cascade cleanup on parent deletion
    - Multi-generation evolutionary lineage, ranking, and parent deletion behavior
    - Cross-experiment isolation constraints
    - Multi-repository atomic transactions (commit and rollback)
    - Durability across separate Database connection instances
    - SQLite foreign-key and database integrity checks
"""

import sqlite3
from pathlib import Path

import pytest

import database.database as database_module
from database.database import (
    Database,
    DatabaseError,
    DatabaseTransactionError,
)
from database.repositories.evolution_repository import (
    EvolutionRepository,
)
from database.repositories.experiment_repository import (
    ExperimentRepository,
)
from database.repositories.parameter_repository import (
    ParameterRepository,
)
from database.repositories.scenario_repository import (
    ScenarioRepository,
)
from database.repositories.signal_repository import (
    SignalRepository,
)

# ============================================================
# FIXTURES
# ============================================================


@pytest.fixture
def schema_path() -> Path:
    """Resolve the authoritative project schema.sql path."""
    path = Path(database_module.__file__).resolve().parent / "schema.sql"
    if not path.exists():
        pytest.fail(f"Database schema not found: {path}")
    return path


@pytest.fixture
def db_file(tmp_path: Path) -> Path:
    """Return path to an isolated SQLite database file."""
    return tmp_path / "integration_oasios.db"


@pytest.fixture
def database(db_file: Path, schema_path: Path):
    """Initialize and yield an isolated SQLite Database instance."""
    db = Database(
        database_path=str(db_file),
        schema_path=str(schema_path),
    )
    try:
        db.initialize()
        yield db
    finally:
        db.close()


@pytest.fixture
def repositories(database: Database) -> dict:
    """Instantiate all five repositories sharing one Database connection."""
    return {
        "database": database,
        "experiments": ExperimentRepository(database),
        "parameters": ParameterRepository(database),
        "scenarios": ScenarioRepository(database),
        "signals": SignalRepository(database),
        "evolution": EvolutionRepository(database),
    }


@pytest.fixture
def experiment(repositories: dict) -> dict:
    """Create a baseline experiment."""
    return repositories["experiments"].create(
        name="Full Integration Experiment",
        description="End-to-end persistence verification.",
        generation_method="evidence_based",
        configuration={
            "max_scenarios": 5,
            "correction_limit": 2,
        },
        random_seed=2026,
    )


@pytest.fixture
def parameter_set(repositories: dict, experiment: dict) -> dict:
    """Create a baseline parameter set linked to the experiment."""
    return repositories["parameters"].create(
        experiment_id=experiment["id"],
        generation_method="evidence_based",
        parameters={
            "compute_scaling": "exponential",
            "governance_regime": "polycentric",
            "alignment_tax": 0.35,
        },
        generation_metadata={
            "source": "integration_fixture",
            "version": "0.1.0",
        },
        random_seed=2026,
    )


# ============================================================
# 1. SCENARIO & VALIDATION LIFECYCLE
# ============================================================


class TestScenarioAndValidationIntegration:
    """Test Experiment -> ParameterSet -> Scenario -> ValidationResult flow."""

    def test_full_scenario_creation_and_validation_lifecycle(
        self,
        repositories: dict,
        experiment: dict,
        parameter_set: dict,
    ) -> None:
        """Scenarios should persist provenance and multi-stage validation history."""
        scenarios: ScenarioRepository = repositories["scenarios"]

        scenario = scenarios.create(
            experiment_id=experiment["id"],
            parameter_set_id=parameter_set["id"],
            generation_method="evidence_based",
            title="Polycentric Compute Governance 2031",
            summary="Distributed verification prevents unilateral breakout.",
            narrative="In 2031, international compute registries...",
            structured_data={
                "timeline_year": 2031,
                "asi_emergence": False,
                "key_actors": ["Consortium A", "Open Audits"],
            },
            assembled_data={
                "schema_version": "0.1.0",
                "complete": True,
            },
            model_name="Gemma3:4b",
            model_version="latest",
            prompt_version="v1.0",
            schema_version="0.1.0",
            random_seed=2026,
        )

        assert scenario["id"] is not None
        assert scenario["status"] == "draft"
        assert scenario["validated_at"] is None
        assert scenario["experiment_id"] == experiment["id"]
        assert scenario["parameter_set_id"] == parameter_set["id"]

        # Record initial structural validation failure
        v1 = scenarios.add_validation_result(
            scenario_id=scenario["id"],
            validation_stage="structural",
            validator_name="StructuralValidator",
            passed=False,
            errors=["Missing economic_impact field"],
            warnings=["Short narrative length"],
            correction_iteration=0,
            execution_metadata={"duration_ms": 14},
        )
        assert v1["passed"] is False
        assert v1["errors"] == ["Missing economic_impact field"]

        # Record post-correction validation pass
        v2 = scenarios.add_validation_result(
            scenario_id=scenario["id"],
            validation_stage="consistency",
            validator_name="ConsistencyValidator",
            passed=True,
            errors=[],
            warnings=[],
            correction_iteration=1,
            execution_metadata={"duration_ms": 42},
        )
        assert v2["passed"] is True
        assert v2["correction_iteration"] == 1

        # Transition scenario status to validated
        validated = scenarios.validate(scenario["id"])
        assert validated is not None
        assert validated["status"] == "validated"
        assert validated["validated_at"] is not None

        # Verify retrieval across experiment, parameter set, status, and validation history
        by_exp = scenarios.get_by_experiment(experiment["id"])
        by_param = scenarios.get_by_parameter_set(parameter_set["id"])
        by_status = scenarios.get_by_status("validated")
        history = scenarios.get_validation_results(scenario["id"])
        latest = scenarios.get_latest_validation_result(scenario["id"])

        assert len(by_exp) == 1
        assert len(by_param) == 1
        assert len(by_status) == 1
        assert len(history) == 2
        assert latest["id"] == v2["id"]
        assert latest["passed"] is True

    def test_scenario_rejects_mismatched_or_missing_foreign_keys(
        self,
        repositories: dict,
        experiment: dict,
        parameter_set: dict,
    ) -> None:
        """Scenario creation must enforce experiment and parameter_set foreign keys."""
        scenarios: ScenarioRepository = repositories["scenarios"]

        with pytest.raises(DatabaseError):
            scenarios.create(
                experiment_id="missing-experiment-id",
                parameter_set_id=parameter_set["id"],
                generation_method="speculative",
            )

        with pytest.raises(DatabaseError):
            scenarios.create(
                experiment_id=experiment["id"],
                parameter_set_id="missing-parameter-set-id",
                generation_method="speculative",
            )

        assert scenarios.count() == 0

    def test_deleting_parameter_set_cascades_scenarios_and_validations(
        self,
        database: Database,
        repositories: dict,
        experiment: dict,
        parameter_set: dict,
    ) -> None:
        """Deleting a parameter set must cascade to its scenarios and validation results."""
        scenarios: ScenarioRepository = repositories["scenarios"]
        parameters: ParameterRepository = repositories["parameters"]

        scenario = scenarios.create(
            experiment_id=experiment["id"],
            parameter_set_id=parameter_set["id"],
            generation_method="evidence_based",
            title="Cascade Test Scenario",
        )
        validation = scenarios.add_validation_result(
            scenario_id=scenario["id"],
            validation_stage="structural",
            validator_name="StructuralValidator",
            passed=True,
        )

        assert parameters.delete(parameter_set["id"]) is True
        assert scenarios.get_by_id(scenario["id"]) is None
        assert scenarios.get_validation_result(validation["id"]) is None
        assert (
            database.fetchone(
                "SELECT 1 FROM validation_results WHERE id = ?",
                (validation["id"],),
            )
            is None
        )


# ============================================================
# 2. BIDIRECTIONAL SIGNAL RELATIONSHIPS & INTEGRITY
# ============================================================


class TestSignalCrossRepositoryIntegration:
    """Test SignalRepository integration with ParameterRepository and ScenarioRepository."""

    def test_bidirectional_signal_links_across_parameters_and_scenarios(
        self,
        repositories: dict,
        experiment: dict,
        parameter_set: dict,
    ) -> None:
        """Signals should link to both parameter sets and scenarios and query from both sides."""
        signals_repo: SignalRepository = repositories["signals"]
        params_repo: ParameterRepository = repositories["parameters"]
        scenarios_repo: ScenarioRepository = repositories["scenarios"]

        signal = signals_repo.create(
            title="Frontier Training Cluster Interconnect Breakthrough",
            description="Optical interconnects reduce cross-datacenter latency.",
            source_name="arXiv Preprint",
            source_url="https://example.org/paper",
            signal_type="technological",
            classification="compute_infrastructure",
            relevance_score=0.91,
            confidence_score=0.88,
            content="Detailed technical signal content for SHA-256 hashing.",
            metadata={"domain": "hardware", "verified": True},
        )

        # Deduplication check via identical content
        duplicate = signals_repo.create(
            title="Duplicate Title Ignored",
            content="Detailed technical signal content for SHA-256 hashing.",
        )
        assert duplicate["id"] == signal["id"]
        assert signals_repo.count() == 1

        scenario = scenarios_repo.create(
            experiment_id=experiment["id"],
            parameter_set_id=parameter_set["id"],
            generation_method="evidence_based",
            title="Distributed Training Scenario",
        )

        # Link signal to parameter set and scenario
        assert (
            params_repo.add_signal(
                parameter_set_id=parameter_set["id"],
                signal_id=signal["id"],
                influence_description="Shifts compute distribution parameter.",
                influence_weight=0.8,
            )
            is True
        )

        assert (
            scenarios_repo.add_signal(
                scenario_id=scenario["id"],
                signal_id=signal["id"],
                relationship_description="Primary technological catalyst.",
            )
            is True
        )

        # Query from ParameterRepository and ScenarioRepository
        param_signals = params_repo.get_signals(parameter_set["id"])
        scenario_signals = scenarios_repo.get_signals(scenario["id"])
        assert len(param_signals) == 1
        assert param_signals[0]["id"] == signal["id"]
        assert param_signals[0]["influence_weight"] == 0.8

        assert len(scenario_signals) == 1
        assert scenario_signals[0]["id"] == signal["id"]
        assert (
            scenario_signals[0]["relationship_description"]
            == "Primary technological catalyst."
        )

        # Query reverse relationships from SignalRepository
        linked_params = signals_repo.get_parameter_sets(signal["id"])
        linked_scenarios = signals_repo.get_scenarios(signal["id"])
        assert len(linked_params) == 1
        assert linked_params[0]["id"] == parameter_set["id"]
        assert linked_params[0]["parameters"]["compute_scaling"] == "exponential"

        assert len(linked_scenarios) == 1
        assert linked_scenarios[0]["id"] == scenario["id"]
        assert linked_scenarios[0]["title"] == "Distributed Training Scenario"

    def test_signal_deletion_blocked_while_linked_and_allowed_after_unlink(
        self,
        repositories: dict,
        experiment: dict,
        parameter_set: dict,
    ) -> None:
        """SignalRepository.delete must block deletion until parameter/scenario links are removed."""
        signals_repo: SignalRepository = repositories["signals"]
        params_repo: ParameterRepository = repositories["parameters"]
        scenarios_repo: ScenarioRepository = repositories["scenarios"]

        signal = signals_repo.create(
            title="Protected Signal",
            content="Unique protected signal content.",
        )
        scenario = scenarios_repo.create(
            experiment_id=experiment["id"],
            parameter_set_id=parameter_set["id"],
            generation_method="evidence_based",
            title="Signal Linked Scenario",
        )

        params_repo.add_signal(parameter_set["id"], signal["id"])
        scenarios_repo.add_signal(scenario["id"], signal["id"])

        # Blocked due to parameter_set_signals link
        with pytest.raises(sqlite3.IntegrityError):
            signals_repo.delete(signal["id"])

        # Remove parameter link; still blocked due to scenario_signals link
        assert params_repo.remove_signal(parameter_set["id"], signal["id"]) is True
        with pytest.raises(sqlite3.IntegrityError):
            signals_repo.delete(signal["id"])

        # Remove scenario link; deletion now succeeds
        assert scenarios_repo.remove_signal(scenario["id"], signal["id"]) is True
        assert signals_repo.delete(signal["id"]) is True
        assert signals_repo.get_by_id(signal["id"]) is None


# ============================================================
# 3. EVOLUTIONARY LINEAGE & CROSS-REPOSITORY CONSTRAINTS
# ============================================================


class TestEvolutionaryCrossRepositoryIntegration:
    """Test EvolutionRepository integration with ExperimentRepository and ParameterRepository."""

    def test_multi_generation_lineage_ranking_and_parent_deletion(
        self,
        repositories: dict,
    ) -> None:
        """Verify 3-generation lineage, ranking, history, and child preservation on parent delete."""
        exp_repo: ExperimentRepository = repositories["experiments"]
        param_repo: ParameterRepository = repositories["parameters"]
        evo_repo: EvolutionRepository = repositories["evolution"]

        evo_exp = exp_repo.create(
            name="Genetic Trajectory Search",
            generation_method="genetic",
            random_seed=99,
        )

        # Create parameter sets for Gen 0 (2 parents), Gen 1 (1 child), Gen 2 (1 grandchild)
        p0_a = param_repo.create(
            experiment_id=evo_exp["id"],
            generation_method="genetic",
            parameters={"mutation_rate": 0.1, "gene": "A"},
        )
        p0_b = param_repo.create(
            experiment_id=evo_exp["id"],
            generation_method="genetic",
            parameters={"mutation_rate": 0.1, "gene": "B"},
        )
        p1_c = param_repo.create(
            experiment_id=evo_exp["id"],
            generation_method="genetic",
            parameters={"mutation_rate": 0.1, "gene": "AB"},
        )
        p2_d = param_repo.create(
            experiment_id=evo_exp["id"],
            generation_method="genetic",
            parameters={"mutation_rate": 0.05, "gene": "AB*"},
        )

        # Generation 0
        gen0 = evo_repo.create_generation(
            experiment_id=evo_exp["id"],
            generation_number=0,
            population_size=2,
            configuration={"selection": "tournament"},
        )
        ind0_a = evo_repo.create_individual(
            generation_id=gen0["id"],
            parameter_set_id=p0_a["id"],
            fitness={"novelty": 0.7, "consistency": 0.9, "total": 0.80},
        )
        ind0_b = evo_repo.create_individual(
            generation_id=gen0["id"],
            parameter_set_id=p0_b["id"],
            fitness={"novelty": 0.85, "consistency": 0.85, "total": 0.85},
        )
        assert (
            evo_repo.assign_ranks(
                gen0["id"],
                {ind0_b["id"]: 1, ind0_a["id"]: 2},
            )
            is True
        )

        best_gen0 = evo_repo.get_best_individuals(gen0["id"], limit=1)
        assert len(best_gen0) == 1
        assert best_gen0[0]["id"] == ind0_b["id"]

        # Generation 1 (offspring of ind0_a and ind0_b)
        gen1 = evo_repo.create_generation(
            experiment_id=evo_exp["id"],
            generation_number=1,
            population_size=1,
        )
        ind1_c = evo_repo.create_individual(
            generation_id=gen1["id"],
            parameter_set_id=p1_c["id"],
            parent_1_id=ind0_a["id"],
            parent_2_id=ind0_b["id"],
            fitness={"novelty": 0.9, "consistency": 0.9, "total": 0.90},
            rank=1,
        )

        # Generation 2 (offspring of ind1_c)
        gen2 = evo_repo.create_generation(
            experiment_id=evo_exp["id"],
            generation_number=2,
            population_size=1,
        )
        ind2_d = evo_repo.create_individual(
            generation_id=gen2["id"],
            parameter_set_id=p2_d["id"],
            parent_1_id=ind1_c["id"],
            fitness={"novelty": 0.95, "consistency": 0.92, "total": 0.935},
            rank=1,
        )

        # Verify recursive ancestry for ind2_d (depth 1: ind1_c; depth 2: ind0_a, ind0_b)
        ancestors = evo_repo.get_ancestors(ind2_d["id"])
        ancestor_depths = {a["id"]: a["ancestry_depth"] for a in ancestors}
        assert ancestor_depths == {
            ind1_c["id"]: 1,
            ind0_a["id"]: 2,
            ind0_b["id"]: 2,
        }

        # Verify generation history aggregation
        history = evo_repo.get_generation_history(evo_exp["id"])
        assert [g["generation_number"] for g in history] == [0, 1, 2]
        assert history[0]["actual_population"] == 2
        assert history[0]["best_rank"] == 1
        assert history[0]["worst_rank"] == 2

        # Deleting parent ind0_a must preserve child ind1_c and nullify parent_1_id
        assert evo_repo.delete_individual(ind0_a["id"]) is True
        preserved_child = evo_repo.get_individual_by_id(ind1_c["id"])
        assert preserved_child is not None
        assert preserved_child["parent_1_id"] is None
        assert preserved_child["parent_2_id"] == ind0_b["id"]

    def test_evolution_rejects_cross_experiment_parameter_set_and_parents(
        self,
        repositories: dict,
        experiment: dict,
        parameter_set: dict,
    ) -> None:
        """EvolutionRepository must reject parameter sets or parents from another experiment."""
        exp_repo: ExperimentRepository = repositories["experiments"]
        param_repo: ParameterRepository = repositories["parameters"]
        evo_repo: EvolutionRepository = repositories["evolution"]

        other_exp = exp_repo.create(
            name="Other Genetic Experiment",
            generation_method="genetic",
        )
        other_param = param_repo.create(
            experiment_id=other_exp["id"],
            generation_method="genetic",
            parameters={"x": 1},
        )
        other_gen = evo_repo.create_generation(
            experiment_id=other_exp["id"],
            generation_number=0,
            population_size=1,
        )
        other_ind = evo_repo.create_individual(
            generation_id=other_gen["id"],
            parameter_set_id=other_param["id"],
        )

        gen = evo_repo.create_generation(
            experiment_id=experiment["id"],
            generation_number=0,
            population_size=1,
        )

        # Mismatched parameter_set experiment
        with pytest.raises(DatabaseTransactionError) as exc_info:
            evo_repo.create_individual(
                generation_id=gen["id"],
                parameter_set_id=other_param["id"],
            )
        assert isinstance(exc_info.value.__cause__, ValueError)

        # Mismatched parent experiment
        with pytest.raises(DatabaseTransactionError) as exc_info:
            evo_repo.create_individual(
                generation_id=gen["id"],
                parameter_set_id=parameter_set["id"],
                parent_1_id=other_ind["id"],
            )
        assert isinstance(exc_info.value.__cause__, ValueError)


# ============================================================
# 4. TRANSACTIONS & CONNECTION DURABILITY
# ============================================================


class TestCrossRepositoryTransactionsAndPersistence:
    """Test atomic multi-repository transactions and persistence across connections."""

    def test_atomic_multi_repository_rollback_on_failure(
        self,
        database: Database,
        repositories: dict,
    ) -> None:
        """A failure mid-workflow must roll back inserts across all repositories."""
        exp_repo: ExperimentRepository = repositories["experiments"]
        param_repo: ParameterRepository = repositories["parameters"]
        scenario_repo: ScenarioRepository = repositories["scenarios"]
        signal_repo: SignalRepository = repositories["signals"]

        with pytest.raises(DatabaseTransactionError):
            with database.transaction():
                exp = exp_repo.create(
                    name="Atomic Rollback Experiment",
                    generation_method="evidence_based",
                )
                sig = signal_repo.create(
                    title="Atomic Rollback Signal",
                    content="Transient signal content.",
                )
                pset = param_repo.create(
                    experiment_id=exp["id"],
                    generation_method="evidence_based",
                    parameters={"alpha": 0.5},
                )
                param_repo.add_signal(pset["id"], sig["id"])
                scen = scenario_repo.create(
                    experiment_id=exp["id"],
                    parameter_set_id=pset["id"],
                    generation_method="evidence_based",
                    title="Atomic Rollback Scenario",
                )
                scenario_repo.add_signal(scen["id"], sig["id"])
                scenario_repo.add_validation_result(
                    scenario_id=scen["id"],
                    validation_stage="structural",
                    validator_name="StructuralValidator",
                    passed=True,
                )

                raise RuntimeError("Simulated pipeline abort.")

        assert exp_repo.count() == 0
        assert param_repo.count() == 0
        assert scenario_repo.count() == 0
        assert signal_repo.count() == 0

    def test_persistence_across_separate_database_connections(
        self,
        db_file: Path,
        schema_path: Path,
    ) -> None:
        """Data committed in one Database instance must be readable in a subsequent connection."""
        db1 = Database(
            database_path=str(db_file),
            schema_path=str(schema_path),
        )
        db1.initialize()

        try:
            exp1 = ExperimentRepository(db1).create(
                name="Persistent Experiment",
                generation_method="genetic",
                random_seed=777,
            )
            sig1 = SignalRepository(db1).create(
                title="Persistent Signal",
                content="Durable signal content across connections.",
            )
            pset1 = ParameterRepository(db1).create(
                experiment_id=exp1["id"],
                generation_method="genetic",
                parameters={"depth": 4},
            )
            ParameterRepository(db1).add_signal(pset1["id"], sig1["id"])
            scen1 = ScenarioRepository(db1).create(
                experiment_id=exp1["id"],
                parameter_set_id=pset1["id"],
                generation_method="genetic",
                title="Persistent Scenario",
            )
            ScenarioRepository(db1).validate(scen1["id"])
            gen1 = EvolutionRepository(db1).create_generation(
                experiment_id=exp1["id"],
                generation_number=0,
                population_size=1,
            )
            ind1 = EvolutionRepository(db1).create_individual(
                generation_id=gen1["id"],
                parameter_set_id=pset1["id"],
                fitness={"score": 0.99},
                rank=1,
            )
        finally:
            db1.close()

        # Reopen fresh Database connection on the same file
        db2 = Database(
            database_path=str(db_file),
            schema_path=str(schema_path),
        )
        try:
            assert db2.foreign_keys_enabled() is True
            assert db2.integrity_check() is True

            loaded_exp = ExperimentRepository(db2).get_by_id(exp1["id"])
            loaded_pset = ParameterRepository(db2).get_by_id(pset1["id"])
            loaded_scen = ScenarioRepository(db2).get_by_id(scen1["id"])
            loaded_sig = SignalRepository(db2).get_by_id(sig1["id"])
            loaded_ind = EvolutionRepository(db2).get_individual_by_id(ind1["id"])

            assert loaded_exp is not None
            assert loaded_exp["random_seed"] == 777
            assert loaded_pset["parameters"] == {"depth": 4}
            assert loaded_scen["status"] == "validated"
            assert loaded_sig["title"] == "Persistent Signal"
            assert loaded_ind["fitness"] == {"score": 0.99}
            assert loaded_ind["rank"] == 1
            assert db2.fetchall("PRAGMA foreign_key_check") == []
        finally:
            db2.close()
