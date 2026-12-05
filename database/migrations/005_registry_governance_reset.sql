-- OASIOS Migration 005: Reset unreviewed sources, require named reviewer, align CONDITIONAL access classes
ALTER TABLE source_registry ADD COLUMN reviewer TEXT;

UPDATE source_registry
   SET reviewed = 0,
       review_date = NULL,
       reviewer = NULL
 WHERE source_id NOT IN ('arxiv', 'metaculus');

UPDATE source_registry
   SET access_class = 'OPEN',
       metadata_allowed = 1,
       full_text_allowed = 0,
       reviewed = 1,
       review_date = COALESCE(review_date, '2026-12-04'),
       reviewer = COALESCE(NULLIF(TRIM(reviewer), ''), 'human_maintainer')
 WHERE source_id = 'arxiv';

UPDATE source_registry
   SET access_class = 'EXCLUDED',
       reviewed = 1,
       review_date = COALESCE(review_date, '2026-12-04'),
       reviewer = COALESCE(NULLIF(TRIM(reviewer), ''), 'human_maintainer')
 WHERE source_id = 'metaculus';

UPDATE source_registry
   SET access_class = 'CONDITIONAL'
 WHERE source_id IN (
     'semantic_scholar',
     'iea',
     'patentsview',
     'github',
     'huggingface',
     'gdelt',
     'openreview',
     'oecd_ai'
 );
