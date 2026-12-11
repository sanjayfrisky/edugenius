"""Owner-scoped persistence helpers for pgvector document chunks."""

from typing import Any

from backend.db.crud import (
    delete_document_chunks as _delete_document_chunks,
    fetch_document_chunks as _fetch_document_chunks,
    upsert_document_chunks,
)
from backend.models.db import DocumentChunkRecord

EMBEDDING_DIMENSIONS = 768


class VectorStoreError(ValueError):
    """Raised when a chunk cannot safely be stored in the vector table."""


def _validate_records(
    authenticated_user: Any,
    document_id: str,
    records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    validated: list[dict[str, Any]] = []
    indexes: set[int] = set()
    hashes: set[str] = set()
    for raw in records:
        if raw.get("document_id") != document_id:
            raise VectorStoreError("Chunk document_id does not match the requested document.")
        if raw.get("user_id") != authenticated_user.user_id:
            raise VectorStoreError("Chunk user_id does not match the authenticated user.")
        embedding = raw.get("embedding")
        if not isinstance(embedding, (list, tuple)) or len(embedding) != EMBEDDING_DIMENSIONS:
            raise VectorStoreError(f"Each embedding must contain exactly {EMBEDDING_DIMENSIONS} values.")
        index = raw.get("chunk_index")
        content_hash = raw.get("content_hash")
        if index in indexes:
            raise VectorStoreError("Chunk indexes must be unique within a batch.")
        if content_hash in hashes:
            raise VectorStoreError("Chunk content hashes must be unique within a batch.")
        indexes.add(index)
        hashes.add(content_hash)
        validated.append({**raw, "embedding": [float(value) for value in embedding]})
    return validated


def store_chunk_batch(
    authenticated_user: Any,
    records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Validate and upsert one chunk batch using the authenticated user's client."""
    if not records:
        return []
    document_ids = {record.get("document_id") for record in records}
    if len(document_ids) != 1 or None in document_ids:
        raise VectorStoreError("A chunk batch must belong to exactly one document.")
    document_id = next(iter(document_ids))
    safe_records = _validate_records(authenticated_user, document_id, records)
    return upsert_document_chunks(authenticated_user, safe_records)


def get_document_chunks(
    authenticated_user: Any,
    document_id: str,
) -> list[DocumentChunkRecord]:
    """Return ordered stored chunk records for an owned document."""
    rows = _fetch_document_chunks(authenticated_user, document_id)
    return [DocumentChunkRecord.model_validate(row) for row in rows]


def delete_document_chunks(authenticated_user: Any, document_id: str) -> int:
    """Delete all vector chunks for an owned document."""
    return _delete_document_chunks(authenticated_user, document_id)


def replace_document_chunks(
    authenticated_user: Any,
    document_id: str,
    records: list[dict[str, Any]],
    *,
    batch_size: int = 20,
) -> int:
    """Replace a document's index in batches, clearing stale chunks first."""
    if batch_size < 1:
        raise ValueError("batch_size must be at least one")
    safe_records = _validate_records(authenticated_user, document_id, records)
    indexes = [record["chunk_index"] for record in safe_records]
    hashes = [record["content_hash"] for record in safe_records]
    if len(set(indexes)) != len(indexes) or len(set(hashes)) != len(hashes):
        raise VectorStoreError("Replacement chunk indexes and hashes must be unique.")

    delete_document_chunks(authenticated_user, document_id)
    inserted = 0
    for offset in range(0, len(safe_records), batch_size):
        inserted += len(store_chunk_batch(authenticated_user, safe_records[offset : offset + batch_size]))
    return inserted
