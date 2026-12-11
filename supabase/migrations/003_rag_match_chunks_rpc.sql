-- Phase 7: authenticated cosine-similarity search over document_chunks.
-- The function runs with caller privileges (SECURITY INVOKER), and the explicit
-- auth.uid() filter is kept in addition to the table's RLS policy.

CREATE OR REPLACE FUNCTION public.match_document_chunks(
    query_embedding vector(768),
    match_count integer DEFAULT 5,
    similarity_threshold double precision DEFAULT 0.0,
    filter_document_id uuid DEFAULT NULL
)
RETURNS TABLE (
    chunk_id uuid,
    document_id uuid,
    user_id uuid,
    chunk_index integer,
    content text,
    page_number integer,
    metadata jsonb,
    content_hash text,
    similarity double precision
)
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
BEGIN
    IF query_embedding IS NULL OR vector_dims(query_embedding) <> 768 THEN
        RAISE EXCEPTION 'query_embedding must contain 768 dimensions';
    END IF;
    IF match_count < 1 OR match_count > 100 THEN
        RAISE EXCEPTION 'match_count must be between 1 and 100';
    END IF;
    IF similarity_threshold < -1.0 OR similarity_threshold > 1.0 THEN
        RAISE EXCEPTION 'similarity_threshold must be between -1 and 1';
    END IF;

    RETURN QUERY
    SELECT
        dc.id AS chunk_id,
        dc.document_id,
        dc.user_id,
        dc.chunk_index,
        dc.content,
        dc.page_number,
        dc.metadata,
        dc.content_hash,
        (1.0 - (dc.embedding <=> query_embedding))::double precision AS similarity
    FROM public.document_chunks AS dc
    WHERE dc.user_id = (SELECT auth.uid())
      AND (filter_document_id IS NULL OR dc.document_id = filter_document_id)
      AND (1.0 - (dc.embedding <=> query_embedding)) >= similarity_threshold
    ORDER BY dc.embedding <=> query_embedding ASC, dc.id ASC
    LIMIT match_count;
END;
$$;

REVOKE ALL ON FUNCTION public.match_document_chunks(vector(768), integer, double precision, uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.match_document_chunks(vector(768), integer, double precision, uuid) FROM anon;
GRANT EXECUTE ON FUNCTION public.match_document_chunks(vector(768), integer, double precision, uuid) TO authenticated;
