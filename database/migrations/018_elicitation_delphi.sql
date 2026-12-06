-- OASIOS Migration 018: Expert Elicitation & Append-Only Delphi Rounds

CREATE TABLE IF NOT EXISTS panels (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS panel_members (
    id TEXT PRIMARY KEY,
    panel_id TEXT NOT NULL,
    pseudonymous_id TEXT NOT NULL,
    member_type TEXT NOT NULL CHECK (member_type IN ('human', 'llm')),
    model_family TEXT,
    model_digest TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE (panel_id, pseudonymous_id),
    CHECK (
        member_type != 'llm'
        OR (
            model_family IS NOT NULL AND length(trim(model_family)) > 0
            AND model_digest IS NOT NULL AND length(trim(model_digest)) > 0
        )
    ),
    FOREIGN KEY (panel_id) REFERENCES panels(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS elicitation_rounds (
    id TEXT PRIMARY KEY,
    panel_id TEXT NOT NULL,
    round_number INTEGER NOT NULL CHECK (round_number >= 1),
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
    instructions TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    closed_at TEXT,
    UNIQUE (panel_id, round_number),
    FOREIGN KEY (panel_id) REFERENCES panels(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS elicitation_questions (
    id TEXT PRIMARY KEY,
    panel_id TEXT NOT NULL,
    question_text TEXT NOT NULL,
    claim_id TEXT,
    archetype_id TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    CHECK (
        claim_id IS NOT NULL
        OR (archetype_id IS NOT NULL AND length(trim(archetype_id)) > 0)
    ),
    FOREIGN KEY (panel_id) REFERENCES panels(id) ON DELETE CASCADE,
    FOREIGN KEY (claim_id) REFERENCES forecast_claims(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS responses (
    id TEXT PRIMARY KEY,
    round_id TEXT NOT NULL,
    question_id TEXT NOT NULL,
    member_id TEXT NOT NULL,
    probability REAL CHECK (probability IS NULL OR (probability >= 0.0 AND probability <= 1.0)),
    range_low REAL CHECK (range_low IS NULL OR (range_low >= 0.0 AND range_low <= 1.0)),
    range_high REAL CHECK (range_high IS NULL OR (range_high >= 0.0 AND range_high <= 1.0)),
    rationale TEXT NOT NULL DEFAULT '',
    submitted_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    CHECK (
        probability IS NOT NULL
        OR (range_low IS NOT NULL AND range_high IS NOT NULL AND range_low <= range_high)
    ),
    UNIQUE (round_id, question_id, member_id),
    FOREIGN KEY (round_id) REFERENCES elicitation_rounds(id) ON DELETE RESTRICT,
    FOREIGN KEY (question_id) REFERENCES elicitation_questions(id) ON DELETE RESTRICT,
    FOREIGN KEY (member_id) REFERENCES panel_members(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_responses_round_question
    ON responses (round_id, question_id);

CREATE TRIGGER IF NOT EXISTS trg_responses_no_update
BEFORE UPDATE ON responses
BEGIN
    SELECT RAISE(ABORT, 'responses is append-only: updates are forbidden');
END;

CREATE TRIGGER IF NOT EXISTS trg_responses_no_delete
BEFORE DELETE ON responses
BEGIN
    SELECT RAISE(ABORT, 'responses is append-only: deletes are forbidden');
END;
