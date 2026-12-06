-- OASIOS Migration 020: Quantitative Simulation Runs & Calibration Labels

CREATE TABLE IF NOT EXISTS simulation_runs (
    id TEXT PRIMARY KEY,
    scenario_id TEXT,
    model_name TEXT NOT NULL CHECK (model_name IN ('system_dynamics', 'agent_race')),
    model_version TEXT NOT NULL,
    config_hash TEXT NOT NULL,
    random_seed INTEGER NOT NULL,
    calibrated INTEGER NOT NULL DEFAULT 0 CHECK (calibrated IN (0, 1)),
    calibration_label TEXT NOT NULL DEFAULT 'uncalibrated'
        CHECK (calibration_label IN ('uncalibrated', 'calibrated')),
    parameters_json TEXT NOT NULL,
    trajectory_json TEXT NOT NULL,
    indicator_comparison_json TEXT NOT NULL DEFAULT '{}',
    unlinked_parameters_json TEXT NOT NULL DEFAULT '[]',
    missing_source_notes_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    CHECK ((calibrated = 0 AND calibration_label = 'uncalibrated') OR (calibrated = 1 AND calibration_label = 'calibrated')),
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_simulation_runs_scenario
    ON simulation_runs (scenario_id, created_at);

CREATE INDEX IF NOT EXISTS idx_simulation_runs_model
    ON simulation_runs (model_name, model_version, config_hash);
