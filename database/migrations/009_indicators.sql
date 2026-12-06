-- OASIOS Migration 009: World Indicators & Append-Only Observations

CREATE TABLE IF NOT EXISTS indicators (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    definition TEXT NOT NULL,
    unit TEXT NOT NULL,
    source_id TEXT NOT NULL,
    update_frequency TEXT NOT NULL,
    expected_next_update TEXT,
    direction_note TEXT NOT NULL,
    licence_note TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'blocked_until_reviewed'
        CHECK (status IN ('active', 'blocked_until_reviewed', 'inactive')),
    blocked_reason TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY (source_id) REFERENCES source_registry(source_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS indicator_observations (
    id TEXT PRIMARY KEY,
    indicator_id TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    value REAL NOT NULL,
    source_url TEXT NOT NULL,
    snapshot_id TEXT,
    fetched_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    content_hash TEXT NOT NULL,
    FOREIGN KEY (indicator_id) REFERENCES indicators(id) ON DELETE RESTRICT,
    FOREIGN KEY (snapshot_id) REFERENCES corpus_snapshots(id) ON DELETE SET NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_indicator_obs_dedup
    ON indicator_observations (indicator_id, period_start, period_end, content_hash);

CREATE INDEX IF NOT EXISTS idx_indicator_obs_indicator_time
    ON indicator_observations (indicator_id, observed_at);

CREATE TRIGGER IF NOT EXISTS trg_indicator_observations_no_update
BEFORE UPDATE ON indicator_observations
BEGIN
    SELECT RAISE(ABORT, 'indicator_observations is append-only: updates are forbidden');
END;

CREATE TRIGGER IF NOT EXISTS trg_indicator_observations_no_delete
BEFORE DELETE ON indicator_observations
BEGIN
    SELECT RAISE(ABORT, 'indicator_observations is append-only: deletes are forbidden');
END;

-- Widen collection_alerts.alert_type CHECK constraint to include 'indicator_stale'
CREATE TABLE IF NOT EXISTS collection_alerts_v2 (
    alert_id TEXT PRIMARY KEY,
    run_id TEXT,
    source_id TEXT NOT NULL,
    alert_type TEXT NOT NULL CHECK (alert_type IN ('zero_items', 'error_run', 'coverage_anomaly', 'indicator_stale')),
    severity TEXT NOT NULL DEFAULT 'warning',
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'acknowledged', 'resolved')),
    message TEXT NOT NULL,
    details_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    resolved_at TEXT
);

INSERT INTO collection_alerts_v2
    SELECT alert_id, run_id, source_id, alert_type, severity, status, message, details_json, created_at, resolved_at
    FROM collection_alerts;

DROP TABLE collection_alerts;
ALTER TABLE collection_alerts_v2 RENAME TO collection_alerts;

CREATE INDEX IF NOT EXISTS idx_collection_alerts_status_source
    ON collection_alerts (status, source_id);
