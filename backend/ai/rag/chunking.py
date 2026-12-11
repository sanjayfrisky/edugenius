"""Deterministic recursive text chunking for extracted PDF pages."""

import hashlib

from backend.ai.rag.schemas import DocumentChunk, IngestedDocument

DEFAULT_CHUNK_SIZE = 1000
DEFAULT_CHUNK_OVERLAP = 150


def _split_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    """Split at natural boundaries where possible, with bounded character fallback."""
    if len(text) <= chunk_size:
        return [text.strip()] if text.strip() else []

    # Select the strongest separator that occurs in this text, then recursively
    # split oversized pieces using weaker separators, like LangChain's recursive splitter.
    target_size = chunk_size - overlap
    for separator in ("\n\n", "\n", ". ", " ", ""):
        if separator and separator not in text:
            continue
        parts = text.split(separator) if separator else list(text)
        pieces: list[str] = []
        current = ""
        for part in parts:
            candidate = part if not current else current + separator + part
            if len(candidate) <= target_size:
                current = candidate
                continue
            if current:
                pieces.append(current)
            if len(part) > target_size:
                pieces.extend(_split_text(part, chunk_size, overlap))
                current = ""
            else:
                current = part
        if current:
            pieces.append(current)

        # Add overlap from the preceding piece while preserving the size bound.
        result: list[str] = []
        for piece in pieces:
            piece = piece.strip()
            if not piece:
                continue
            if result and overlap:
                prefix = result[-1][-overlap:]
                room = chunk_size - len(piece)
                if room > 0:
                    piece = (prefix[-room:].rstrip() + " " + piece).strip()
            if piece and (not result or piece != result[-1]):
                result.append(piece)
        return result
    return []


def chunk_document(
    document: IngestedDocument,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[DocumentChunk]:
    """Chunk each extracted page and return unique, indexed source chunks."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be non-negative and smaller than chunk_size")

    chunks: list[DocumentChunk] = []
    seen: set[str] = set()
    for page in document.pages:
        for content in _split_text(page.text.strip(), chunk_size, chunk_overlap):
            content = content.strip()
            if not content:
                continue
            content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
            if content_hash in seen:
                continue
            seen.add(content_hash)
            chunks.append(
                DocumentChunk(
                    document_id=document.document_id,
                    user_id=document.user_id,
                    chunk_index=len(chunks),
                    content=content,
                    page_number=page.page_number,
                    metadata={**document.metadata, **page.metadata},
                    content_hash=content_hash,
                )
            )
    return chunks
