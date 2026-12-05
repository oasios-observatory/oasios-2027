-- OASIOS Migration 004: Source Registry, Run Records, Review Status & Exclusions
CREATE TABLE IF NOT EXISTS source_registry (
    source_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    access_class TEXT NOT NULL CHECK (access_class IN ('OPEN', 'CONDITIONAL', 'EXCLUDED')),
    reviewed INTEGER NOT NULL DEFAULT 0,
    review_date TEXT,
    license TEXT,
    attribution TEXT,
    terms_url TEXT,
    metadata_allowed INTEGER NOT NULL DEFAULT 1,
    full_text_allowed INTEGER NOT NULL DEFAULT 0,
    rate_limit_seconds REAL DEFAULT 1.0,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS scrape_runs (
    run_id TEXT PRIMARY KEY,
    sources_json TEXT NOT NULL,
    allow_unreviewed INTEGER NOT NULL DEFAULT 0,
    collected_count INTEGER NOT NULL DEFAULT 0,
    persisted_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
