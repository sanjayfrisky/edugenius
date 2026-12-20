-- Require child rows and their parent documents to share an owner.
-- Replaces the eight owner-only policies from 002_rag_vector_schema.sql.
-- This migration is version-controlled only; review before hosted application.

BEGIN;

ALTER TABLE public.document_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ingestion_jobs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users can view own document chunks" ON public.document_chunks;
DROP POLICY IF EXISTS "Users can insert own document chunks" ON public.document_chunks;
DROP POLICY IF EXISTS "Users can update own document chunks" ON public.document_chunks;
DROP POLICY IF EXISTS "Users can delete own document chunks" ON public.document_chunks;

CREATE POLICY "Users can view own document chunks"
    ON public.document_chunks FOR SELECT TO authenticated
    USING (
        auth.uid() = user_id
        AND EXISTS (
            SELECT 1 FROM public.study_documents AS parent
            WHERE parent.id = document_chunks.document_id
              AND parent.user_id = auth.uid()
        )
    );

CREATE POLICY "Users can insert own document chunks"
    ON public.document_chunks FOR INSERT TO authenticated
    WITH CHECK (
        auth.uid() = user_id
        AND EXISTS (
            SELECT 1 FROM public.study_documents AS parent
            WHERE parent.id = document_chunks.document_id
              AND parent.user_id = auth.uid()
        )
    );

CREATE POLICY "Users can update own document chunks"
    ON public.document_chunks FOR UPDATE TO authenticated
    USING (
        auth.uid() = user_id
        AND EXISTS (
            SELECT 1 FROM public.study_documents AS parent
            WHERE parent.id = document_chunks.document_id
              AND parent.user_id = auth.uid()
        )
    )
    WITH CHECK (
        auth.uid() = user_id
        AND EXISTS (
            SELECT 1 FROM public.study_documents AS parent
            WHERE parent.id = document_chunks.document_id
              AND parent.user_id = auth.uid()
        )
    );

CREATE POLICY "Users can delete own document chunks"
    ON public.document_chunks FOR DELETE TO authenticated
    USING (
        auth.uid() = user_id
        AND EXISTS (
            SELECT 1 FROM public.study_documents AS parent
            WHERE parent.id = document_chunks.document_id
              AND parent.user_id = auth.uid()
        )
    );

DROP POLICY IF EXISTS "Users can view own ingestion jobs" ON public.ingestion_jobs;
DROP POLICY IF EXISTS "Users can insert own ingestion jobs" ON public.ingestion_jobs;
DROP POLICY IF EXISTS "Users can update own ingestion jobs" ON public.ingestion_jobs;
DROP POLICY IF EXISTS "Users can delete own ingestion jobs" ON public.ingestion_jobs;

CREATE POLICY "Users can view own ingestion jobs"
    ON public.ingestion_jobs FOR SELECT TO authenticated
    USING (
        auth.uid() = user_id
        AND EXISTS (
            SELECT 1 FROM public.study_documents AS parent
            WHERE parent.id = ingestion_jobs.document_id
              AND parent.user_id = auth.uid()
        )
    );

CREATE POLICY "Users can insert own ingestion jobs"
    ON public.ingestion_jobs FOR INSERT TO authenticated
    WITH CHECK (
        auth.uid() = user_id
        AND EXISTS (
            SELECT 1 FROM public.study_documents AS parent
            WHERE parent.id = ingestion_jobs.document_id
              AND parent.user_id = auth.uid()
        )
    );

CREATE POLICY "Users can update own ingestion jobs"
    ON public.ingestion_jobs FOR UPDATE TO authenticated
    USING (
        auth.uid() = user_id
        AND EXISTS (
            SELECT 1 FROM public.study_documents AS parent
            WHERE parent.id = ingestion_jobs.document_id
              AND parent.user_id = auth.uid()
        )
    )
    WITH CHECK (
        auth.uid() = user_id
        AND EXISTS (
            SELECT 1 FROM public.study_documents AS parent
            WHERE parent.id = ingestion_jobs.document_id
              AND parent.user_id = auth.uid()
        )
    );

CREATE POLICY "Users can delete own ingestion jobs"
    ON public.ingestion_jobs FOR DELETE TO authenticated
    USING (
        auth.uid() = user_id
        AND EXISTS (
            SELECT 1 FROM public.study_documents AS parent
            WHERE parent.id = ingestion_jobs.document_id
              AND parent.user_id = auth.uid()
        )
    );

COMMIT;
