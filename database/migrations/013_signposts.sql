-- OASIOS Migration 013: Signposts & Append-Only Signpost Status Evaluations

CREATE TABLE IF NOT EXISTS signposts (
    id TEXT PRIMARY KEY,
    signpost_key TEXT NOT NULL,
    archetype_id TEXT NOT NULL,
    indicator_id TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('supports', 'against')),
    condition_type TEXT NOT NULL DEFAULT 'threshold' CHECK (condition_type IN ('threshold', 'trend')),
    threshold_operator TEXT NOT NULL DEFAULT '>=' CHECK (threshold_operator IN ('>=', '>', '<=', '<')),
    threshold_value REAL NOT NULL,
    rationale TEXT NOT NULL DEFAULT '',
    hypothesis_id TEXT,
    claim_id TEXT,
    defined_by TEXT NOT NULL DEFAULT '',
    defined_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    version INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'active')),
    discriminating_score INTEGER NOT NULL DEFAULT 0,
    is_non_discriminating INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (hypothesis_id) REFERENCES causal_hypotheses(id) ON DELETE SET NULL,
    FOREIGN KEY (claim_id) REFERENCES forecast_claims(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_signposts_archetype_status
    ON signposts (archetype_id, status);

CREATE TABLE IF NOT EXISTS signpost_status (
    id TEXT PRIMARY KEY,
    signpost_id TEXT NOT NULL,
    evaluated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    snapshot_id TEXT,
    status TEXT NOT NULL CHECK (status IN ('triggered', 'not_triggered', 'uncertain', 'insufficient_data')),
    evidence_value REAL,
    interval_low REAL,
    interval_high REAL,
    uncertainty_label TEXT,
    trend_result_id TEXT,
    adequacy_status TEXT,
    adequacy_label TEXT,
    inputs_json TEXT NOT NULL DEFAULT '{}',
    FOREIGN KEY (signpost_id) REFERENCES signposts(id) ON DELETE RESTRICT,
    FOREIGN KEY (snapshot_id) REFERENCES corpus_snapshots(id) ON DELETE SET NULL,
    FOREIGN KEY (trend_result_id) REFERENCES trend_results(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_signpost_status_sp_eval
    ON signpost_status (signpost_id, evaluated_at);

CREATE TRIGGER IF NOT EXISTS trg_signpost_status_no_update
BEFORE UPDATE ON signpost_status
BEGIN
    SELECT RAISE(ABORT, 'signpost_status is append-only: updates are forbidden');
END;

CREATE TRIGGER IF NOT EXISTS trg_signpost_status_no_delete
BEFORE DELETE ON signpost_status
BEGIN
    SELECT RAISE(ABORT, 'signpost_status is append-only: deletes are forbidden');
END;
