-- OASIOS Migration 011: Append-Only Causal Hypothesis Registry, Links & Association Tests

CREATE TABLE IF NOT EXISTS causal_hypotheses (
    id TEXT PRIMARY KEY,
    hypothesis_key TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    title TEXT NOT NULL,
    cause_type TEXT NOT NULL CHECK (cause_type IN ('indicator', 'signal_category', 'parameter', 'event')),
    cause_ref TEXT NOT NULL,
    effect_type TEXT NOT NULL CHECK (effect_type IN ('indicator', 'signal_category', 'parameter', 'event')),
    effect_ref TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('increases', 'decreases', 'shifts', 'unclear')),
    expected_lag_value REAL,
    expected_lag_unit TEXT,
    mechanism TEXT NOT NULL DEFAULT '',
    rationale TEXT NOT NULL DEFAULT '',
    evidence_basis TEXT NOT NULL CHECK (evidence_basis IN ('assumption', 'literature', 'empirical_association')),
    source_citation TEXT,
    author TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('proposed', 'active', 'retired', 'refuted')),
    supersedes_id TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY (supersedes_id) REFERENCES causal_hypotheses(id) ON DELETE RESTRICT
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_causal_hypotheses_key_version
    ON causal_hypotheses (hypothesis_key, version);

CREATE INDEX IF NOT EXISTS idx_causal_hypotheses_status
    ON causal_hypotheses (status);

CREATE TRIGGER IF NOT EXISTS trg_causal_hypotheses_no_update
BEFORE UPDATE ON causal_hypotheses
BEGIN
    SELECT RAISE(ABORT, 'causal_hypotheses is append-only: create a new version row');
END;

CREATE TRIGGER IF NOT EXISTS trg_causal_hypotheses_no_delete
BEFORE DELETE ON causal_hypotheses
BEGIN
    SELECT RAISE(ABORT, 'causal_hypotheses is append-only: rows cannot be deleted');
END;

CREATE TABLE IF NOT EXISTS hypothesis_links (
    id TEXT PRIMARY KEY,
    hypothesis_id TEXT NOT NULL,
    linked_type TEXT NOT NULL CHECK (linked_type IN ('influence_delta', 'signpost', 'claim', 'simulation_parameter')),
    linked_ref TEXT NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY (hypothesis_id) REFERENCES causal_hypotheses(id) ON DELETE RESTRICT
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_hypothesis_links_unique
    ON hypothesis_links (hypothesis_id, linked_type, linked_ref);

CREATE TABLE IF NOT EXISTS hypothesis_tests (
    id TEXT PRIMARY KEY,
    hypothesis_id TEXT NOT NULL,
    tested_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    snapshot_id TEXT,
    method TEXT NOT NULL,
    lag INTEGER NOT NULL DEFAULT 0,
    n INTEGER NOT NULL DEFAULT 0,
    statistic REAL,
    interval_low REAL,
    interval_high REAL,
    p_value_raw REAL,
    p_value_adjusted REAL,
    null_model TEXT NOT NULL,
    adequacy_cause_status TEXT,
    adequacy_effect_status TEXT,
    result_label TEXT NOT NULL CHECK (result_label IN ('consistent', 'not_consistent', 'insufficient_data')),
    notes TEXT,
    FOREIGN KEY (hypothesis_id) REFERENCES causal_hypotheses(id) ON DELETE RESTRICT,
    FOREIGN KEY (snapshot_id) REFERENCES corpus_snapshots(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_hypothesis_tests_hyp
    ON hypothesis_tests (hypothesis_id, tested_at);

CREATE TRIGGER IF NOT EXISTS trg_hypothesis_tests_no_update
BEFORE UPDATE ON hypothesis_tests
BEGIN
    SELECT RAISE(ABORT, 'hypothesis_tests is append-only: updates are forbidden');
END;

CREATE TRIGGER IF NOT EXISTS trg_hypothesis_tests_no_delete
BEFORE DELETE ON hypothesis_tests
BEGIN
    SELECT RAISE(ABORT, 'hypothesis_tests is append-only: deletes are forbidden');
END;
