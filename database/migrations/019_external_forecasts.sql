-- OASIOS Migration 019: External Forecasts (Append-Only) & Human-Reviewed Claim Matching

INSERT OR IGNORE INTO source_registry (
    source_id, display_name, access_class, reviewed, review_date, reviewer,
    license, attribution, metadata_allowed, full_text_allowed, rate_limit_seconds
) VALUES
    ('polymarket', 'Polymarket', 'CONDITIONAL', 0, NULL, NULL, 'Conditional-Terms-Review', 'Polymarket (conditional on terms review).', 0, 0, 1.0),
    ('gjopen', 'Good Judgment Open', 'CONDITIONAL', 0, NULL, NULL, 'Conditional-Terms-Review', 'Good Judgment Open (conditional on terms review).', 0, 0, 1.0),
    ('infer', 'INFER Forecasting', 'CONDITIONAL', 0, NULL, NULL, 'Conditional-Terms-Review', 'INFER (conditional on terms review).', 0, 0, 1.0);

CREATE TABLE IF NOT EXISTS external_forecasts (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    question_text TEXT NOT NULL,
    probability REAL NOT NULL CHECK (probability >= 0.0 AND probability <= 1.0),
    as_of TEXT NOT NULL,
    retrieved_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    url TEXT NOT NULL,
    licence_note TEXT NOT NULL,
    matched_claim_id TEXT,
    match_quality TEXT CHECK (match_quality IS NULL OR match_quality IN ('exact', 'close', 'partial')),
    archetype TEXT,
    parameter_name TEXT,
    assessed_by TEXT NOT NULL DEFAULT 'external_forecast' CHECK (assessed_by = 'external_forecast'),
    CHECK (matched_claim_id IS NULL OR match_quality IS NOT NULL),
    FOREIGN KEY (source_id) REFERENCES source_registry(source_id) ON DELETE RESTRICT,
    FOREIGN KEY (matched_claim_id) REFERENCES forecast_claims(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_external_forecasts_source
    ON external_forecasts (source_id, as_of);

CREATE INDEX IF NOT EXISTS idx_external_forecasts_claim
    ON external_forecasts (matched_claim_id);

CREATE TRIGGER IF NOT EXISTS trg_external_forecasts_no_update
BEFORE UPDATE ON external_forecasts
BEGIN
    SELECT RAISE(ABORT, 'external_forecasts is append-only: updates are forbidden');
END;

CREATE TRIGGER IF NOT EXISTS trg_external_forecasts_no_delete
BEFORE DELETE ON external_forecasts
BEGIN
    SELECT RAISE(ABORT, 'external_forecasts is append-only: deletes are forbidden');
END;

CREATE TABLE IF NOT EXISTS external_forecast_matches (
    id TEXT PRIMARY KEY,
    external_forecast_id TEXT NOT NULL,
    claim_id TEXT NOT NULL,
    match_quality TEXT NOT NULL CHECK (match_quality IN ('exact', 'close', 'partial')),
    matched_by TEXT NOT NULL,
    matched_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    notes TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (external_forecast_id) REFERENCES external_forecasts(id) ON DELETE RESTRICT,
    FOREIGN KEY (claim_id) REFERENCES forecast_claims(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_external_forecast_matches_claim
    ON external_forecast_matches (claim_id, matched_at);
