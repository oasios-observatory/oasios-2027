-- OASIOS Migration 007: Forecast Claims, Append-Only Resolutions & Scenario Epistemic Defaults

ALTER TABLE scenarios
    ADD COLUMN epistemic_status TEXT NOT NULL DEFAULT 'imagined'
    CHECK (epistemic_status IN ('imagined', 'evidence_supported', 'predicted', 'resolved'));

ALTER TABLE scenarios
    ADD COLUMN assessed_by TEXT NOT NULL DEFAULT 'llm'
    CHECK (assessed_by IN ('llm', 'human_expert', 'external_forecast', 'observed_outcome'));

CREATE TABLE IF NOT EXISTS forecast_claims (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    indicator TEXT NOT NULL,
    threshold_value REAL NOT NULL,
    threshold_unit TEXT NOT NULL,
    threshold_direction TEXT NOT NULL CHECK (threshold_direction IN ('>=', '>', '<=', '<', '==', '!=')),
    resolution_date TEXT NOT NULL,
    resolution_source TEXT NOT NULL,
    predicted_outcome TEXT NOT NULL,
    predicted_probability REAL CHECK (
        predicted_probability IS NULL
        OR (predicted_probability >= 0.0 AND predicted_probability <= 1.0)
    ),
    baseline_method TEXT NOT NULL CHECK (baseline_method IN ('base_rate', 'naive_extrapolation', 'last_value')),
    baseline_value REAL,
    scenario_id TEXT,
    archetype TEXT,
    epistemic_status TEXT NOT NULL DEFAULT 'predicted'
        CHECK (epistemic_status IN ('imagined', 'evidence_supported', 'predicted', 'resolved')),
    assessed_by TEXT NOT NULL DEFAULT 'human_expert'
        CHECK (assessed_by IN ('llm', 'human_expert', 'external_forecast', 'observed_outcome')),
    model_digest TEXT,
    prompt_hash TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    created_by TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_forecast_claims_resolution_date
    ON forecast_claims (resolution_date);

CREATE TRIGGER IF NOT EXISTS trg_forecast_claims_no_update
BEFORE UPDATE ON forecast_claims
BEGIN
    SELECT RAISE(ABORT, 'forecast_claims rows are immutable after creation');
END;

CREATE TRIGGER IF NOT EXISTS trg_forecast_claims_no_delete
BEFORE DELETE ON forecast_claims
BEGIN
    SELECT RAISE(ABORT, 'forecast_claims rows cannot be deleted');
END;

CREATE TABLE IF NOT EXISTS claim_resolutions (
    id TEXT PRIMARY KEY,
    claim_id TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('occurred', 'did_not_occur', 'ambiguous', 'unresolvable')),
    observed_value REAL,
    resolved_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    source_url TEXT NOT NULL,
    recorded_by TEXT NOT NULL,
    notes TEXT,
    supersedes_id TEXT,
    FOREIGN KEY (claim_id) REFERENCES forecast_claims(id) ON DELETE RESTRICT,
    FOREIGN KEY (supersedes_id) REFERENCES claim_resolutions(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_claim_resolutions_claim_resolved
    ON claim_resolutions (claim_id, resolved_at);

CREATE TRIGGER IF NOT EXISTS trg_claim_resolutions_no_update
BEFORE UPDATE ON claim_resolutions
BEGIN
    SELECT RAISE(ABORT, 'claim_resolutions is append-only: updates are forbidden');
END;

CREATE TRIGGER IF NOT EXISTS trg_claim_resolutions_no_delete
BEFORE DELETE ON claim_resolutions
BEGIN
    SELECT RAISE(ABORT, 'claim_resolutions is append-only: deletes are forbidden');
END;
