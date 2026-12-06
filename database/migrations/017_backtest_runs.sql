-- OASIOS Migration 017: Backtest Runs & As-Of Outcome Comparisons

CREATE TABLE IF NOT EXISTS backtest_runs (
    id TEXT PRIMARY KEY,
    plan_hash TEXT NOT NULL,
    plan_json TEXT NOT NULL,
    snapshot_id TEXT,
    as_of_dates_json TEXT NOT NULL DEFAULT '[]',
    horizon_days INTEGER NOT NULL,
    excluded_backfilled_count INTEGER NOT NULL DEFAULT 0,
    summary_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY (snapshot_id) REFERENCES corpus_snapshots(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_backtest_runs_plan_hash
    ON backtest_runs (plan_hash, created_at);

CREATE TABLE IF NOT EXISTS backtest_outcomes (
    id TEXT PRIMARY KEY,
    backtest_run_id TEXT NOT NULL,
    as_of_date TEXT NOT NULL,
    item_type TEXT NOT NULL CHECK (item_type IN ('trend', 'signpost')),
    item_id TEXT NOT NULL,
    indicator_id TEXT NOT NULL,
    flagged INTEGER NOT NULL CHECK (flagged IN (0, 1)),
    status_label TEXT NOT NULL,
    adequacy_status TEXT,
    outcome TEXT NOT NULL CHECK (
        outcome IN ('hit', 'miss', 'false_alarm', 'correct_non_flag', 'insufficient_future_data')
    ),
    later_observed_count INTEGER NOT NULL DEFAULT 0,
    details_json TEXT NOT NULL DEFAULT '{}',
    FOREIGN KEY (backtest_run_id) REFERENCES backtest_runs(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_backtest_outcomes_run
    ON backtest_outcomes (backtest_run_id, as_of_date);
