-- OASIOS Migration 022: Additive Multi-ASI Schema Version & Optional Parameter Block

ALTER TABLE parameter_sets
    ADD COLUMN schema_version TEXT NOT NULL DEFAULT '1.0';

ALTER TABLE parameter_sets
    ADD COLUMN multi_asi_json TEXT;

ALTER TABLE experiments
    ADD COLUMN schema_version TEXT NOT NULL DEFAULT '1.0';
