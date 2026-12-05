-- ============================================================
-- OASIOS DATABASE SCHEMA
-- Version: 0.1.0
-- Database: SQLite
-- ============================================================

PRAGMA foreign_keys = ON;

-- ============================================================
-- 1. EXPERIMENTS
-- ============================================================

CREATE TABLE IF NOT EXISTS experiments (

    id TEXT PRIMARY KEY,

    name TEXT NOT NULL,

    description TEXT,

    generation_method TEXT NOT NULL,

    status TEXT NOT NULL DEFAULT 'pending',

    configuration_json TEXT NOT NULL DEFAULT '{}',

    random_seed INTEGER,

    created_at TEXT NOT NULL DEFAULT
        (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

    updated_at TEXT NOT NULL DEFAULT
        (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

    started_at TEXT,

    completed_at TEXT,

    CHECK (
        generation_method IN (
            'speculative',
            'evidence_based',
            'genetic'
        )
    ),

    CHECK (
        status IN (
            'pending',
            'running',
            'completed',
            'failed',
            'cancelled'
        )
    ),

    CHECK (json_valid(configuration_json))
);


-- ============================================================
-- 2. PARAMETER SETS
-- ============================================================

CREATE TABLE IF NOT EXISTS parameter_sets (

    id TEXT PRIMARY KEY,

    experiment_id TEXT NOT NULL,

    generation_method TEXT NOT NULL,

    parameters_json TEXT NOT NULL,

    generation_metadata_json TEXT NOT NULL DEFAULT '{}',

    excluded INTEGER NOT NULL DEFAULT 0,

    excluded_reason TEXT,

    random_seed INTEGER,

    created_at TEXT NOT NULL DEFAULT
        (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

    FOREIGN KEY (experiment_id)
        REFERENCES experiments(id)
        ON DELETE CASCADE,

    CHECK (
        generation_method IN (
            'speculative',
            'evidence_based',
            'genetic'
        )
    ),

    CHECK (json_valid(parameters_json)),

    CHECK (json_valid(generation_metadata_json))
);


-- ============================================================
-- 3. SIGNALS
-- ============================================================

CREATE TABLE IF NOT EXISTS signals (

    id TEXT PRIMARY KEY,

    title TEXT NOT NULL,

    description TEXT,

    source_name TEXT,

    source_url TEXT,

    publication_date TEXT,

    collection_date TEXT,

    signal_type TEXT,

    classification TEXT,

    relevance_score REAL,

    classification_confidence REAL,

    content TEXT,

    metadata_json TEXT NOT NULL DEFAULT '{}',

    content_hash TEXT,

    review_status_at_collection TEXT NOT NULL DEFAULT 'unreviewed',

    excluded INTEGER NOT NULL DEFAULT 0,

    excluded_reason TEXT,

    created_at TEXT NOT NULL DEFAULT
        (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

    CHECK (
        relevance_score IS NULL
        OR relevance_score BETWEEN 0.0 AND 1.0
    ),

    CHECK (
        classification_confidence IS NULL
        OR classification_confidence BETWEEN 0.0 AND 1.0
    ),

    CHECK (json_valid(metadata_json))
);


-- ============================================================
-- 4. PARAMETER SET / SIGNAL RELATIONSHIPS
-- ============================================================

CREATE TABLE IF NOT EXISTS parameter_set_signals (

    parameter_set_id TEXT NOT NULL,

    signal_id TEXT NOT NULL,

    influence_description TEXT,

    influence_weight REAL,

    PRIMARY KEY (
        parameter_set_id,
        signal_id
    ),

    FOREIGN KEY (parameter_set_id)
        REFERENCES parameter_sets(id)
        ON DELETE CASCADE,

    FOREIGN KEY (signal_id)
        REFERENCES signals(id)
        ON DELETE CASCADE
);


-- ============================================================
-- 5. SCENARIOS
-- ============================================================

CREATE TABLE IF NOT EXISTS scenarios (

    id TEXT PRIMARY KEY,

    experiment_id TEXT NOT NULL,

    parameter_set_id TEXT NOT NULL,

    title TEXT,

    summary TEXT,

    narrative TEXT,

    structured_data_json TEXT NOT NULL DEFAULT '{}',

    assembled_data_json TEXT NOT NULL DEFAULT '{}',

    excluded INTEGER NOT NULL DEFAULT 0,

    excluded_reason TEXT,

    generation_method TEXT NOT NULL,

    model_name TEXT,

    model_version TEXT,

    prompt_version TEXT,

    schema_version TEXT,

    random_seed INTEGER,

    parent_scenario_ids_json TEXT NOT NULL DEFAULT '[]',

    status TEXT NOT NULL DEFAULT 'draft',

    created_at TEXT NOT NULL DEFAULT
        (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

    updated_at TEXT NOT NULL DEFAULT
        (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

    validated_at TEXT,

    FOREIGN KEY (experiment_id)
        REFERENCES experiments(id)
        ON DELETE CASCADE,

    FOREIGN KEY (parameter_set_id)
        REFERENCES parameter_sets(id)
        ON DELETE CASCADE,

    CHECK (
        generation_method IN (
            'speculative',
            'evidence_based',
            'genetic'
        )
    ),

    CHECK (
        status IN (
            'draft',
            'validated',
            'rejected',
            'archived'
        )
    ),

    CHECK (json_valid(structured_data_json)),

    CHECK (json_valid(assembled_data_json)),

    CHECK (json_valid(parent_scenario_ids_json))
);


-- ============================================================
-- 6. SCENARIO / SIGNAL RELATIONSHIPS
-- ============================================================

CREATE TABLE IF NOT EXISTS scenario_signals (

    scenario_id TEXT NOT NULL,

    signal_id TEXT NOT NULL,

    relationship_description TEXT,

    PRIMARY KEY (
        scenario_id,
        signal_id
    ),

    FOREIGN KEY (scenario_id)
        REFERENCES scenarios(id)
        ON DELETE CASCADE,

    FOREIGN KEY (signal_id)
        REFERENCES signals(id)
        ON DELETE CASCADE
);


-- ============================================================
-- 7. VALIDATION RESULTS
-- ============================================================

CREATE TABLE IF NOT EXISTS validation_results (

    id TEXT PRIMARY KEY,

    scenario_id TEXT NOT NULL,

    validation_stage TEXT NOT NULL,

    validator_name TEXT NOT NULL,

    passed INTEGER NOT NULL,

    errors_json TEXT NOT NULL DEFAULT '[]',

    warnings_json TEXT NOT NULL DEFAULT '[]',

    correction_iteration INTEGER NOT NULL DEFAULT 0,

    execution_metadata_json TEXT NOT NULL DEFAULT '{}',

    created_at TEXT NOT NULL DEFAULT
        (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

    FOREIGN KEY (scenario_id)
        REFERENCES scenarios(id)
        ON DELETE CASCADE,

    CHECK (passed IN (0, 1)),

    CHECK (correction_iteration >= 0),

    CHECK (json_valid(errors_json)),

    CHECK (json_valid(warnings_json)),

    CHECK (json_valid(execution_metadata_json))
);


-- ============================================================
-- 8. EVOLUTIONARY GENERATIONS
-- ============================================================

CREATE TABLE IF NOT EXISTS evolutionary_generations (

    id TEXT PRIMARY KEY,

    experiment_id TEXT NOT NULL,

    generation_number INTEGER NOT NULL,

    population_size INTEGER NOT NULL,

    configuration_json TEXT NOT NULL DEFAULT '{}',

    statistics_json TEXT NOT NULL DEFAULT '{}',

    created_at TEXT NOT NULL DEFAULT
        (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

    FOREIGN KEY (experiment_id)
        REFERENCES experiments(id)
        ON DELETE CASCADE,

    UNIQUE (
        experiment_id,
        generation_number
    ),

    CHECK (generation_number >= 0),

    CHECK (population_size > 0),

    CHECK (json_valid(configuration_json)),

    CHECK (json_valid(statistics_json))
);


-- ============================================================
-- 9. EVOLUTIONARY INDIVIDUALS
-- ============================================================

CREATE TABLE IF NOT EXISTS evolutionary_individuals (

    id TEXT PRIMARY KEY,

    generation_id TEXT NOT NULL,

    parameter_set_id TEXT NOT NULL,

    parent_1_id TEXT,

    parent_2_id TEXT,

    fitness_json TEXT NOT NULL DEFAULT '{}',

    rank INTEGER,

    created_at TEXT NOT NULL DEFAULT
        (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

    updated_at TEXT NOT NULL DEFAULT
    (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

    FOREIGN KEY (generation_id)
        REFERENCES evolutionary_generations(id)
        ON DELETE CASCADE,

    FOREIGN KEY (parameter_set_id)
        REFERENCES parameter_sets(id)
        ON DELETE CASCADE,

    FOREIGN KEY (parent_1_id)
        REFERENCES evolutionary_individuals(id)
        ON DELETE SET NULL,

    FOREIGN KEY (parent_2_id)
        REFERENCES evolutionary_individuals(id)
        ON DELETE SET NULL,

    CHECK (rank IS NULL OR rank > 0),

    CHECK (parent_1_id IS NULL OR parent_1_id != id),

    CHECK (parent_2_id IS NULL OR parent_2_id != id),

    CHECK (json_valid(fitness_json))
);


-- ============================================================
-- 10. INDEXES
-- ============================================================

-- EXPERIMENTS

CREATE INDEX IF NOT EXISTS idx_experiments_status
ON experiments(status);

CREATE INDEX IF NOT EXISTS idx_experiments_created
ON experiments(created_at);


-- PARAMETER SETS

CREATE INDEX IF NOT EXISTS idx_parameter_sets_experiment
ON parameter_sets(experiment_id);

CREATE INDEX IF NOT EXISTS idx_parameter_sets_method
ON parameter_sets(generation_method);


-- SIGNALS

CREATE INDEX IF NOT EXISTS idx_signals_classification
ON signals(classification);

CREATE INDEX IF NOT EXISTS idx_signals_content_hash
ON signals(content_hash);


-- PARAMETER SET SIGNALS

CREATE INDEX IF NOT EXISTS idx_parameter_set_signals_signal
ON parameter_set_signals(signal_id);


-- SCENARIOS

CREATE INDEX IF NOT EXISTS idx_scenarios_experiment
ON scenarios(experiment_id);

CREATE INDEX IF NOT EXISTS idx_scenarios_parameter_set
ON scenarios(parameter_set_id);

CREATE INDEX IF NOT EXISTS idx_scenarios_status
ON scenarios(status);


-- SCENARIO SIGNALS

CREATE INDEX IF NOT EXISTS idx_scenario_signals_signal
ON scenario_signals(signal_id);


-- VALIDATION RESULTS

CREATE INDEX IF NOT EXISTS idx_validation_scenario
ON validation_results(scenario_id);

CREATE INDEX IF NOT EXISTS idx_validation_passed
ON validation_results(passed);


-- EVOLUTIONARY GENERATIONS

CREATE INDEX IF NOT EXISTS idx_evolution_experiment
ON evolutionary_generations(experiment_id);


-- EVOLUTIONARY INDIVIDUALS

CREATE INDEX IF NOT EXISTS idx_individual_generation
ON evolutionary_individuals(generation_id);

CREATE INDEX IF NOT EXISTS idx_individual_parameter_set
ON evolutionary_individuals(parameter_set_id);

CREATE INDEX IF NOT EXISTS idx_individual_parent_1
ON evolutionary_individuals(parent_1_id);

CREATE INDEX IF NOT EXISTS idx_individual_parent_2
ON evolutionary_individuals(parent_2_id);


-- ============================================================
-- END OF SCHEMA
-- ============================================================
