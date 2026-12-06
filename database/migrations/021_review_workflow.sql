-- OASIOS Migration 021: API Review Workflow Decisions (Hide-on-Reject, Non-Destructive)

CREATE TABLE IF NOT EXISTS review_decisions (
    id TEXT PRIMARY KEY,
    item_type TEXT NOT NULL CHECK (item_type IN ('scenario', 'entity_mention', 'hypothesis', 'trigger')),
    item_id TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('approved', 'annotated', 'rejected')),
    reviewer TEXT NOT NULL,
    annotation TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_review_decisions_item
    ON review_decisions (item_type, item_id, created_at);
