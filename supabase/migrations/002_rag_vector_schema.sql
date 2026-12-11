-- Phase 1: Vector Database Setup for EduGenius AI RAG Pipeline
-- Enables pgvector and creates document_chunks + ingestion_jobs with HNSW index and RLS.

-- 1. Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- 2. Create document_chunks table (768-dim embeddings for gemini-embedding-001)
CREATE TABLE IF NOT EXISTS public.document_chunks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id uuid NOT NULL REFERENCES public.study_documents(id) ON DELETE CASCADE,
    user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    chunk_index integer NOT NULL CHECK (chunk_index >= 0),
    content text NOT NULL,
    page_number integer,
    embedding vector(768) NOT NULL,
    embedding_model text NOT NULL DEFAULT 'gemini-embedding-001',
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    content_hash text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_document_chunks_doc_idx UNIQUE (document_id, chunk_index),
    CONSTRAINT uq_document_chunks_doc_hash UNIQUE (document_id, content_hash)
);

-- 3. Create ingestion_jobs table for batch progress tracking & resumability
CREATE TABLE IF NOT EXISTS public.ingestion_jobs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id uuid NOT NULL REFERENCES public.study_documents(id) ON DELETE CASCADE,
    user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'processing', 'completed', 'failed', 'partial')),
    total_chunks integer NOT NULL DEFAULT 0,
    processed_chunks integer NOT NULL DEFAULT 0,
    failed_chunks integer NOT NULL DEFAULT 0,
    error_message text,
    started_at timestamptz,
    completed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- 4. Indexes for fast filtering and HNSW cosine similarity search
CREATE INDEX IF NOT EXISTS idx_document_chunks_document_id
    ON public.document_chunks (document_id);

CREATE INDEX IF NOT EXISTS idx_document_chunks_user_id
    ON public.document_chunks (user_id);

CREATE INDEX IF NOT EXISTS idx_document_chunks_embedding_hnsw
    ON public.document_chunks USING hnsw (embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS idx_ingestion_jobs_document_id
    ON public.ingestion_jobs (document_id);

CREATE INDEX IF NOT EXISTS idx_ingestion_jobs_user_status
    ON public.ingestion_jobs (user_id, status, created_at DESC);

-- 5. Enable Row Level Security (RLS)
ALTER TABLE public.document_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ingestion_jobs ENABLE ROW LEVEL SECURITY;

-- 6. Idempotent RLS policies restricting access to the authenticated document owner
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'document_chunks'
          AND policyname = 'Users can view own document chunks'
    ) THEN
        CREATE POLICY "Users can view own document chunks"
            ON public.document_chunks FOR SELECT
            USING (auth.uid() = user_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'document_chunks'
          AND policyname = 'Users can insert own document chunks'
    ) THEN
        CREATE POLICY "Users can insert own document chunks"
            ON public.document_chunks FOR INSERT
            WITH CHECK (auth.uid() = user_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'document_chunks'
          AND policyname = 'Users can update own document chunks'
    ) THEN
        CREATE POLICY "Users can update own document chunks"
            ON public.document_chunks FOR UPDATE
            USING (auth.uid() = user_id)
            WITH CHECK (auth.uid() = user_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'document_chunks'
          AND policyname = 'Users can delete own document chunks'
    ) THEN
        CREATE POLICY "Users can delete own document chunks"
            ON public.document_chunks FOR DELETE
            USING (auth.uid() = user_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'ingestion_jobs'
          AND policyname = 'Users can view own ingestion jobs'
    ) THEN
        CREATE POLICY "Users can view own ingestion jobs"
            ON public.ingestion_jobs FOR SELECT
            USING (auth.uid() = user_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'ingestion_jobs'
          AND policyname = 'Users can insert own ingestion jobs'
    ) THEN
        CREATE POLICY "Users can insert own ingestion jobs"
            ON public.ingestion_jobs FOR INSERT
            WITH CHECK (auth.uid() = user_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'ingestion_jobs'
          AND policyname = 'Users can update own ingestion jobs'
    ) THEN
        CREATE POLICY "Users can update own ingestion jobs"
            ON public.ingestion_jobs FOR UPDATE
            USING (auth.uid() = user_id)
            WITH CHECK (auth.uid() = user_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'ingestion_jobs'
          AND policyname = 'Users can delete own ingestion jobs'
    ) THEN
        CREATE POLICY "Users can delete own ingestion jobs"
            ON public.ingestion_jobs FOR DELETE
            USING (auth.uid() = user_id);
    END IF;
END $$;
