"""Supabase table and column schema constants."""


class Tables:
    PROFILES = "profiles"
    STUDY_DOCUMENTS = "study_documents"
    STUDY_PACKS = "study_packs"
    CONVERSATIONS = "conversations"
    MESSAGES = "messages"
    DOCUMENT_CHUNKS = "document_chunks"
    INGESTION_JOBS = "ingestion_jobs"


class Columns:
    ID = "id"
    USER_ID = "user_id"
    DOCUMENT_ID = "document_id"
    CREATED_AT = "created_at"
