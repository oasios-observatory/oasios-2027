-- OASIOS Migration 006: Collection Runs, Source Coverage View, Source Events & Collection Alerts

CREATE TABLE IF NOT EXISTS collection_runs (
    run_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    items_fetched INTEGER NOT NULL DEFAULT 0,
    items_kept INTEGER NOT NULL DEFAULT 0,
    items_rejected INTEGER NOT NULL DEFAULT 0,
    rejection_reasons_json TEXT NOT NULL DEFAULT '{}',
    duplicates_count INTEGER NOT NULL DEFAULT 0,
    rate_limit_events INTEGER NOT NULL DEFAULT 0,
    error_text TEXT,
    review_status_at_run TEXT NOT NULL,
    access_class_at_run TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_collection_runs_source_started
    ON collection_runs (source_id, started_at);

CREATE TABLE IF NOT EXISTS source_events (
    event_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    event_type TEXT NOT NULL CHECK (event_type IN ('query_change', 'connector_version_change', 'registry_change', 'other')),
    event_date TEXT NOT NULL,
    description TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_source_events_source_date
    ON source_events (source_id, event_date);

CREATE TABLE IF NOT EXISTS collection_alerts (
    alert_id TEXT PRIMARY KEY,
    run_id TEXT,
    source_id TEXT NOT NULL,
    alert_type TEXT NOT NULL CHECK (alert_type IN ('zero_items', 'error_run', 'coverage_anomaly')),
    severity TEXT NOT NULL DEFAULT 'warning',
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'acknowledged', 'resolved')),
    message TEXT NOT NULL,
    details_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    resolved_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_collection_alerts_status_source
    ON collection_alerts (status, source_id);

CREATE VIEW IF NOT EXISTS source_coverage AS
SELECT
    source_id,
    strftime('%Y-W%W', started_at) AS iso_week,
    COUNT(*) AS run_count,
    COALESCE(SUM(items_fetched), 0) AS items_fetched,
    COALESCE(SUM(items_kept), 0) AS items_kept,
    COALESCE(SUM(items_rejected), 0) AS items_rejected,
    COALESCE(SUM(duplicates_count), 0) AS duplicates_count,
    COALESCE(SUM(rate_limit_events), 0) AS rate_limit_events
FROM collection_runs
GROUP BY source_id, strftime('%Y-W%W', started_at);
