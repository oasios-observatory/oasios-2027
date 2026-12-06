-- OASIOS Migration 010: Indicator Adequacy Evaluations & Backfill Flags (Additive Only)

ALTER TABLE indicator_observations
    ADD COLUMN backfilled INTEGER DEFAULT 0;

ALTER TABLE indicator_observations
    ADD COLUMN source_published_at TEXT;

CREATE TABLE IF NOT EXISTS indicator_adequacy (
    id TEXT PRIMARY KEY,
    indicator_id TEXT NOT NULL,
    evaluated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    snapshot_id TEXT,
    n_observations INTEGER NOT NULL,
    n_realtime INTEGER NOT NULL DEFAULT 0,
    n_backfilled INTEGER NOT NULL DEFAULT 0,
    history_start TEXT,
    history_days INTEGER NOT NULL DEFAULT 0,
    expected_interval_days REAL NOT NULL,
    median_interval_days REAL,
    missing_rate REAL NOT NULL DEFAULT 0.0,
    revision_rate REAL NOT NULL DEFAULT 0.0,
    seasonality_period INTEGER,
    seasonality_strength REAL,
    seasonality_status TEXT NOT NULL DEFAULT 'not testable',
    noise_level REAL,
    mdc_value REAL,
    mdc_unit TEXT,
    mdc_per TEXT NOT NULL DEFAULT 'per year',
    mdc_method TEXT NOT NULL,
    mdc_alpha REAL NOT NULL,
    mdc_power REAL NOT NULL,
    mdc_runs INTEGER NOT NULL,
    mdc_seed INTEGER NOT NULL,
    adequacy_status TEXT NOT NULL CHECK (adequacy_status IN ('adequate', 'marginal', 'insufficient')),
    reasons_json TEXT NOT NULL DEFAULT '[]',
    thresholds_json TEXT NOT NULL DEFAULT '{}',
    FOREIGN KEY (indicator_id) REFERENCES indicators(id) ON DELETE RESTRICT,
    FOREIGN KEY (snapshot_id) REFERENCES corpus_snapshots(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_indicator_adequacy_ind_eval
    ON indicator_adequacy (indicator_id, evaluated_at);

CREATE TRIGGER IF NOT EXISTS trg_indicator_adequacy_no_update
BEFORE UPDATE ON indicator_adequacy
BEGIN
    SELECT RAISE(ABORT, 'indicator_adequacy is append-only: updates are forbidden');
END;

CREATE TRIGGER IF NOT EXISTS trg_indicator_adequacy_no_delete
BEFORE DELETE ON indicator_adequacy
BEGIN
    SELECT RAISE(ABORT, 'indicator_adequacy is append-only: deletes are forbidden');
END;
