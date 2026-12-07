-- Session 22: Additive tables for Multi-ASI parent composition attempts and composed scenarios.

CREATE TABLE IF NOT EXISTS composition_attempts (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    parent_ids TEXT NOT NULL,
    rule_version TEXT NOT NULL,
    horizon_gap REAL,
    emergence_offset REAL,
    overlap REAL,
    compat_result TEXT NOT NULL,
    rejection_reasons TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_composition_attempts_run_id
    ON composition_attempts(run_id);

CREATE TABLE IF NOT EXISTS composed_scenarios (
    scenario_id TEXT PRIMARY KEY,
    parent_ids TEXT NOT NULL,
    rule_version TEXT NOT NULL,
    interaction_params_json TEXT NOT NULL,
    config_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
