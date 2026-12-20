-- Add bounded, non-sensitive diagnostics for future ingestion jobs.
-- Existing rows are left untouched; this migration is not applied automatically.

BEGIN;

ALTER TABLE public.ingestion_jobs
    ADD COLUMN IF NOT EXISTS current_stage text,
    ADD COLUMN IF NOT EXISTS failed_stage text,
    ADD COLUMN IF NOT EXISTS error_category text,
    ADD COLUMN IF NOT EXISTS diagnostic_message text;

COMMIT;
