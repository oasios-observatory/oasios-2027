-- OASIOS Migration 012: Append-Only Trend Results Table

CREATE TABLE IF NOT EXISTS trend_results (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    snapshot_id TEXT,
    evaluated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    scope TEXT NOT NULL CHECK (scope IN ('world_indicator', 'world_coverage_signal', 'tool_health')),
    series_id TEXT NOT NULL,
    method TEXT NOT NULL,
    n INTEGER NOT NULL,
    parameters_json TEXT NOT NULL DEFAULT '{}',
    statistic REAL,
    change_size REAL,
    interval_low REAL,
    interval_high REAL,
    interval_label TEXT NOT NULL DEFAULT 'conditional on the model structure',
    p_value_raw REAL,
    p_value_adjusted REAL,
    correction_method TEXT NOT NULL DEFAULT 'benjamini_hochberg',
    null_false_positive_rate REAL,
    adequacy_status TEXT,
    adequacy_label TEXT,
    mdc_value REAL,
    below_mdc INTEGER NOT NULL DEFAULT 0,
    survives_correction INTEGER NOT NULL DEFAULT 0,
    status_label TEXT NOT NULL CHECK (
        status_label IN ('trend_detected', 'not_significant', 'below_detectable_change', 'insufficient_data')
    ),
    changepoints_json TEXT NOT NULL DEFAULT '[]',
    burst_windows_json TEXT NOT NULL DEFAULT '[]',
    source_events_json TEXT NOT NULL DEFAULT '[]',
    notes TEXT,
    FOREIGN KEY (snapshot_id) REFERENCES corpus_snapshots(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_trend_results_run_scope
    ON trend_results (run_id, scope);

CREATE INDEX IF NOT EXISTS idx_trend_results_series
    ON trend_results (series_id, evaluated_at);

CREATE TRIGGER IF NOT EXISTS trg_trend_results_no_update
BEFORE UPDATE ON trend_results
BEGIN
    SELECT RAISE(ABORT, 'trend_results is append-only: updates are forbidden');
END;

CREATE TRIGGER IF NOT EXISTS trg_trend_results_no_delete
BEFORE DELETE ON trend_results
BEGIN
    SELECT RAISE(ABORT, 'trend_results is append-only: deletes are forbidden');
END;
