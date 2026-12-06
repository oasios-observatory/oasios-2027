-- OASIOS Migration 016: Knowledge Graph (Entities, Mentions, and Reviewed Relations)

CREATE TABLE IF NOT EXISTS entities (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL CHECK (type IN ('lab', 'model', 'chip', 'law', 'benchmark', 'organization', 'other')),
    canonical_name TEXT NOT NULL,
    external_id TEXT,
    aliases_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE (type, canonical_name)
);

CREATE INDEX IF NOT EXISTS idx_entities_type_name
    ON entities (type, canonical_name);

CREATE TABLE IF NOT EXISTS entity_mentions (
    id TEXT PRIMARY KEY,
    entity_id TEXT NOT NULL,
    signal_id TEXT,
    scenario_id TEXT,
    indicator_id TEXT,
    span TEXT NOT NULL DEFAULT '',
    matched_text TEXT NOT NULL DEFAULT '',
    method TEXT NOT NULL CHECK (method IN ('rule', 'llm', 'human')),
    confidence REAL NOT NULL DEFAULT 1.0 CHECK (confidence >= 0.0 AND confidence <= 1.0),
    resolution_status TEXT NOT NULL DEFAULT 'resolved'
        CHECK (resolution_status IN ('resolved', 'pending_review', 'rejected')),
    assessed_by TEXT NOT NULL
        CHECK (assessed_by IN ('llm', 'human_expert', 'external_forecast', 'observed_outcome', 'rule')),
    model_digest TEXT,
    prompt_hash TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    CHECK (signal_id IS NOT NULL OR scenario_id IS NOT NULL OR indicator_id IS NOT NULL),
    CHECK (
        assessed_by != 'llm'
        OR (
            model_digest IS NOT NULL AND length(trim(model_digest)) > 0
            AND prompt_hash IS NOT NULL AND length(trim(prompt_hash)) > 0
        )
    ),
    CHECK (assessed_by != 'llm' OR resolution_status IN ('pending_review', 'rejected')),
    FOREIGN KEY (entity_id) REFERENCES entities(id) ON DELETE CASCADE,
    FOREIGN KEY (signal_id) REFERENCES signals(id) ON DELETE CASCADE,
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE,
    FOREIGN KEY (indicator_id) REFERENCES indicators(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_entity_mentions_entity
    ON entity_mentions (entity_id, resolution_status);

CREATE INDEX IF NOT EXISTS idx_entity_mentions_signal
    ON entity_mentions (signal_id);

CREATE INDEX IF NOT EXISTS idx_entity_mentions_scenario
    ON entity_mentions (scenario_id);

CREATE INDEX IF NOT EXISTS idx_entity_mentions_indicator
    ON entity_mentions (indicator_id);

CREATE TABLE IF NOT EXISTS entity_relations (
    id TEXT PRIMARY KEY,
    from_entity_id TEXT NOT NULL,
    to_entity_id TEXT NOT NULL,
    relation_type TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT '',
    assessed_by TEXT NOT NULL
        CHECK (assessed_by IN ('human_expert', 'external_forecast', 'observed_outcome', 'rule')),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    CHECK (from_entity_id != to_entity_id),
    UNIQUE (from_entity_id, to_entity_id, relation_type, source),
    FOREIGN KEY (from_entity_id) REFERENCES entities(id) ON DELETE CASCADE,
    FOREIGN KEY (to_entity_id) REFERENCES entities(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_entity_relations_from
    ON entity_relations (from_entity_id);

CREATE INDEX IF NOT EXISTS idx_entity_relations_to
    ON entity_relations (to_entity_id);
