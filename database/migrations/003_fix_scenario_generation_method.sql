-- OASIOS Migration 003: Backfill scenario generation_method from parent experiment
UPDATE scenarios
SET generation_method = (
    SELECT experiments.generation_method
    FROM experiments
    WHERE experiments.id = scenarios.experiment_id
)
WHERE EXISTS (
    SELECT 1
    FROM experiments
    WHERE experiments.id = scenarios.experiment_id
      AND experiments.generation_method != scenarios.generation_method
);
