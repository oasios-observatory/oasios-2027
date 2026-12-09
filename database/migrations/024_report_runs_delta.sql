-- OASIOS Migration 024: Report Runs Scope, Summary & Findings for Delta Tracking

ALTER TABLE report_runs ADD COLUMN scope TEXT NOT NULL DEFAULT 'reviewed_only';
ALTER TABLE report_runs ADD COLUMN summary_json TEXT NOT NULL DEFAULT '{}';
ALTER TABLE report_runs ADD COLUMN findings_json TEXT NOT NULL DEFAULT '[]';
