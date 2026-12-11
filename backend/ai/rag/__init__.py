"""RAG (Retrieval-Augmented Generation) package for EduGenius AI."""

from backend.ai.rag.ingestion import (
    DocumentIngestionError,
    download_pdf_from_storage,
    extract_pdf_pages,
    ingest_document,
    validate_pdf_file,
)
from backend.ai.rag.chunking import chunk_document
from backend.ai.rag.batch_processor import process_chunk_batches
from backend.ai.rag.vector_store import (
    VectorStoreError,
    delete_document_chunks,
    get_document_chunks,
    replace_document_chunks,
    store_chunk_batch,
)
from backend.ai.rag.embeddings import (
    EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL,
    EmbeddingGenerationError,
    embed_text,
    embed_texts,
)
from backend.ai.rag.schemas import (
    DocumentChunk,
    ExtractedPage,
    IngestedDocument,
    IngestionResult,
    RetrievedChunk,
)
from backend.ai.rag.retriever import RetrievalError, retrieve_chunks
from backend.ai.rag.rag_chain import RAGChainError, answer_with_rag
from backend.ai.rag.text_cleaner import clean_page_text

__all__ = [
    "DocumentIngestionError",
    "DocumentChunk",
    "EmbeddingGenerationError",
    "EMBEDDING_DIMENSIONS",
    "EMBEDDING_MODEL",
    "ExtractedPage",
    "IngestedDocument",
    "IngestionResult",
    "RetrievedChunk",
    "RetrievalError",
    "RAGChainError",
    "answer_with_rag",
    "clean_page_text",
    "chunk_document",
    "process_chunk_batches",
    "VectorStoreError",
    "delete_document_chunks",
    "get_document_chunks",
    "replace_document_chunks",
    "retrieve_chunks",
    "store_chunk_batch",
    "download_pdf_from_storage",
    "embed_text",
    "embed_texts",
    "extract_pdf_pages",
    "ingest_document",
    "validate_pdf_file",
]
