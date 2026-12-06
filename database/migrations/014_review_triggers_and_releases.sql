-- OASIOS Migration 014: Review Triggers & Scheduled Scenario Releases

CREATE TABLE IF NOT EXISTS review_triggers (
    id TEXT PRIMARY KEY,
    source_type TEXT NOT NULL CHECK (source_type IN ('trend', 'signpost')),
    source_id TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    snapshot_id TEXT,
    summary TEXT NOT NULL,
    interval_low REAL,
    interval_high REAL,
    adequacy_status TEXT,
    mdc_value REAL,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'accepted', 'dismissed')),
    reviewer TEXT,
    decided_at TEXT,
    decision_note TEXT,
    FOREIGN KEY (snapshot_id) REFERENCES corpus_snapshots(id) ON DELETE SET NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_review_triggers_open_unique
    ON review_triggers (source_type, source_id)
    WHERE status = 'open';

CREATE INDEX IF NOT EXISTS idx_review_triggers_status
    ON review_triggers (status, created_at);

CREATE TABLE IF NOT EXISTS scenario_releases (
    release_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    cadence TEXT NOT NULL CHECK (cadence IN ('monthly', 'quarterly')),
    snapshot_id TEXT NOT NULL,
    model_name TEXT NOT NULL,
    model_digest TEXT NOT NULL,
    influence_model_version TEXT NOT NULL,
    consistency_matrix_version TEXT,
    prompt_version TEXT NOT NULL,
    config_json TEXT NOT NULL DEFAULT '{}',
    experiment_ids_json TEXT NOT NULL DEFAULT '[]',
    parameter_sets_json TEXT NOT NULL DEFAULT '[]',
    scenario_count INTEGER NOT NULL DEFAULT 0,
    dry_run INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (snapshot_id) REFERENCES corpus_snapshots(id) ON DELETE RESTRICT
);

ALTER TABLE experiments
    ADD COLUMN release_id TEXT;

CREATE INDEX IF NOT EXISTS idx_experiments_release
    ON experiments (release_id);
