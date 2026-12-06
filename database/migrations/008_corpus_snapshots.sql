-- OASIOS Migration 008: Corpus Snapshots & Snapshot Provenance Tracking

CREATE TABLE IF NOT EXISTS corpus_snapshots (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    label TEXT,
    signal_count INTEGER NOT NULL DEFAULT 0,
    registry_state_hash TEXT NOT NULL,
    taxonomy_version TEXT NOT NULL,
    classifier_version TEXT NOT NULL,
    influence_model_version TEXT NOT NULL,
    schema_version TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    file_path TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_corpus_snapshots_created_at
    ON corpus_snapshots (created_at);

ALTER TABLE experiments
    ADD COLUMN snapshot_id TEXT;

CREATE INDEX IF NOT EXISTS idx_experiments_snapshot
    ON experiments (snapshot_id);

CREATE TABLE IF NOT EXISTS report_runs (
    id TEXT PRIMARY KEY,
    snapshot_id TEXT,
    report_type TEXT NOT NULL,
    output_path TEXT NOT NULL,
    sections_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY (snapshot_id) REFERENCES corpus_snapshots(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS analysis_runs (
    id TEXT PRIMARY KEY,
    snapshot_id TEXT,
    summary_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY (snapshot_id) REFERENCES corpus_snapshots(id) ON DELETE SET NULL
);
