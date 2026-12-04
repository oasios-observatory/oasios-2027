-- OASIOS Migration 002: Resumable run checkpoints
CREATE TABLE IF NOT EXISTS run_checkpoints (
    experiment_id TEXT NOT NULL,
    scenario_index INTEGER NOT NULL,
    seed INTEGER,
    parameter_set_id TEXT,
    scenario_id TEXT,
    status TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    PRIMARY KEY (experiment_id, scenario_index),
    FOREIGN KEY (experiment_id) REFERENCES experiments(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_run_checkpoints_exp
ON run_checkpoints(experiment_id, status);
