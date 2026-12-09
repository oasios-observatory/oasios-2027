-- OASIOS Migration 025: Time-Series Workbench (Immutable Series Definitions, Backfill Observations, Plans, Runs)

CREATE TABLE IF NOT EXISTS series_definitions (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    source_type TEXT NOT NULL CHECK (source_type IN ('indicator', 'signal_query', 'derived')),
    source_reference TEXT NOT NULL,
    query_text TEXT,
    classifier_version TEXT,
    frequency TEXT NOT NULL CHECK (frequency IN ('daily', 'weekly', 'monthly', 'quarterly', 'annual')),
    transformation TEXT NOT NULL DEFAULT 'none' CHECK (transformation IN ('none', 'log', 'share_of_source')),
    time_basis TEXT NOT NULL DEFAULT 'publication_date' CHECK (time_basis IN ('publication_date', 'event_date', 'collected_at')),
    mode TEXT NOT NULL DEFAULT 'retrospective' CHECK (mode IN ('retrospective', 'real_time')),
    created_by TEXT NOT NULL,
    definition_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE (name, version)
);

CREATE TRIGGER IF NOT EXISTS trg_series_definitions_immutable
BEFORE UPDATE ON series_definitions
BEGIN
    SELECT RAISE(ABORT, 'series_definitions are immutable; create a new version instead');
END;

CREATE TABLE IF NOT EXISTS series_observations (
    id TEXT PRIMARY KEY,
    series_id TEXT NOT NULL,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    value REAL NOT NULL,
    mode TEXT NOT NULL DEFAULT 'retrospective' CHECK (mode IN ('retrospective', 'real_time')),
    backfilled INTEGER NOT NULL DEFAULT 1,
    source_url TEXT,
    fetched_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY (series_id) REFERENCES series_definitions(id) ON DELETE CASCADE,
    UNIQUE (series_id, period_start, period_end, mode)
);

CREATE INDEX IF NOT EXISTS idx_series_obs_series_period
    ON series_observations (series_id, period_start);

CREATE TABLE IF NOT EXISTS workbench_plans (
    id TEXT PRIMARY KEY,
    question TEXT NOT NULL,
    series_id TEXT NOT NULL,
    recipe TEXT NOT NULL,
    parameters_json TEXT NOT NULL DEFAULT '{}',
    cutoff_date TEXT,
    no_effect_criterion TEXT NOT NULL,
    plan_hash TEXT NOT NULL,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY (series_id) REFERENCES series_definitions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS workbench_runs (
    id TEXT PRIMARY KEY,
    series_id TEXT NOT NULL,
    recipe TEXT NOT NULL,
    plan_id TEXT,
    plan_hash TEXT,
    planned_status TEXT NOT NULL CHECK (planned_status IN ('planned', 'exploratory, unplanned')),
    snapshot_id TEXT,
    data_version TEXT NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('retrospective', 'real_time')),
    adequacy_status TEXT NOT NULL,
    n INTEGER NOT NULL,
    result_json TEXT NOT NULL,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY (series_id) REFERENCES series_definitions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS forecast_baseline_runs (
    id TEXT PRIMARY KEY,
    series_id TEXT NOT NULL,
    method TEXT NOT NULL CHECK (method IN ('naive', 'drift', 'seasonal_naive')),
    horizon INTEGER NOT NULL DEFAULT 1,
    rmse REAL,
    mae REAL,
    latest_forecast REAL,
    n_origins INTEGER NOT NULL DEFAULT 0,
    workbench_run_id TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY (series_id) REFERENCES series_definitions(id) ON DELETE CASCADE
);
