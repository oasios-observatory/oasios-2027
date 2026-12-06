-- OASIOS Migration 015: Wild-Card Perturbation Runs & Robustness Profiles

CREATE TABLE IF NOT EXISTS wildcard_runs (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    wildcard_id TEXT NOT NULL,
    scenario_id TEXT,
    parameter_set_id TEXT,
    archetype_id TEXT NOT NULL,
    original_parameters_json TEXT NOT NULL,
    perturbed_parameters_json TEXT NOT NULL,
    matrix_version TEXT NOT NULL,
    validator_valid INTEGER NOT NULL DEFAULT 1,
    validator_errors_json TEXT NOT NULL DEFAULT '[]',
    coherence_status TEXT NOT NULL CHECK (coherence_status IN ('coherent', 'conditional', 'incoherent')),
    broken_pairs_json TEXT NOT NULL DEFAULT '[]',
    conditional_pairs_json TEXT NOT NULL DEFAULT '[]'
);

CREATE INDEX IF NOT EXISTS idx_wildcard_runs_run_arch
    ON wildcard_runs (run_id, archetype_id);

CREATE INDEX IF NOT EXISTS idx_wildcard_runs_wc
    ON wildcard_runs (wildcard_id, coherence_status);
