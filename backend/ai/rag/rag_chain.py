"""Retrieval-augmented answer generation with source attribution."""

from typing import Any, Callable

from backend.ai.llm_client import generate_response, stream_response
from backend.ai.rag.prompts import DEFAULT_CONTEXT_CHAR_LIMIT, build_context, build_rag_prompt
from backend.ai.rag.retriever import retrieve_chunks
from backend.ai.rag.schemas import RetrievedChunk


class RAGChainError(RuntimeError):
    """Raised when a grounded response cannot be produced."""


def answer_with_rag(
    authenticated_user: Any,
    question: str,
    *,
    document_id: str | None = None,
    top_k: int = 5,
    difficulty: str = "Beginner",
    max_context_chars: int = DEFAULT_CONTEXT_CHAR_LIMIT,
    retrieval_fn: Callable[..., list[RetrievedChunk]] = retrieve_chunks,
    llm_fn: Callable[..., tuple[str | None, str | None, str | None]] = generate_response,
    document_lookup_fn: Callable[..., dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    """Retrieve private study excerpts and generate an answer with citations."""
    if not question or not question.strip():
        raise ValueError("A question is required.")
    if max_context_chars < 1:
        raise ValueError("max_context_chars must be greater than zero")

    try:
        chunks = retrieval_fn(
            authenticated_user,
            question.strip(),
            top_k=top_k,
            document_id=document_id,
        )
    except Exception as exc:
        raise RAGChainError("Could not search the selected study material.") from exc

    if not chunks:
        return {
            "answer": "I couldn't find relevant information in the selected study material. Try rephrasing your question or selecting another document.",
            "provider": "retrieval",
            "sources": [],
            "retrieved_chunks": [],
        }

    names: dict[str, str] = {}
    labeled: list[tuple[str, str]] = []
    source_rows: list[dict[str, Any]] = []
    for number, chunk in enumerate(chunks, start=1):
        if chunk.document_id not in names:
            name = (
                chunk.metadata.get("document_name")
                or chunk.metadata.get("file_name")
                or chunk.metadata.get("title")
            )
            if not name:
                if document_lookup_fn is None:
                    from backend.db.crud import fetch_study_document

                    document_lookup_fn = fetch_study_document
                doc_row = document_lookup_fn(authenticated_user, chunk.document_id)
                name = (doc_row or {}).get("title") or (doc_row or {}).get("file_name") or chunk.document_id
            names[chunk.document_id] = str(name)
        label = f"[S{number}] {names[chunk.document_id]} — page {chunk.page_number or 'unknown'}"
        labeled.append((label, chunk.content))
        source_rows.append(
            {
                "source_id": f"S{number}",
                "chunk_id": chunk.chunk_id,
                "document_id": chunk.document_id,
                "document_name": names[chunk.document_id],
                "page_number": chunk.page_number,
                "similarity": chunk.similarity,
            }
        )

    context, used_count = build_context(labeled, max_chars=max_context_chars)
    if used_count == 0:
        return {
            "answer": "I couldn't find relevant information in the selected study material. Try rephrasing your question or selecting another document.",
            "provider": "retrieval",
            "sources": [],
            "retrieved_chunks": [],
        }
    source_rows = source_rows[:used_count]
    used_chunks = chunks[:used_count]
    prompt = build_rag_prompt(question, context, difficulty=difficulty)
    try:
        answer, error, provider = llm_fn(prompt, max_tokens=1500)
    except Exception as exc:
        raise RAGChainError("Answer generation failed.") from exc
    if error or not answer or not answer.strip():
        raise RAGChainError("Answer generation failed. Please try again.")
    return {
        "answer": answer.strip(),
        "provider": provider or "Unknown",
        "sources": source_rows,
        "retrieved_chunks": used_chunks,
    }


def stream_answer_with_rag(
    authenticated_user: Any,
    question: str,
    *,
    document_id: str | None = None,
    top_k: int = 5,
    difficulty: str = "Beginner",
    max_context_chars: int = DEFAULT_CONTEXT_CHAR_LIMIT,
    retrieval_fn: Callable[..., list[RetrievedChunk]] = retrieve_chunks,
):
    """Yield source metadata and model text deltas for an authenticated RAG answer."""
    if not question or not question.strip():
        raise ValueError("A question is required.")
    try:
        chunks = retrieval_fn(
            authenticated_user,
            question.strip(),
            top_k=top_k,
            document_id=document_id,
        )
    except Exception as exc:
        raise RAGChainError("Could not search the selected study material.") from exc

    if not chunks:
        yield {"type": "sources", "sources": []}
        yield {
            "type": "delta",
            "content": "I couldn't find relevant information in the selected study material. Try rephrasing your question or selecting another document.",
        }
        yield {"type": "provider", "provider": "retrieval"}
        yield {"type": "done"}
        return

    names: dict[str, str] = {}
    labeled: list[tuple[str, str]] = []
    sources: list[dict[str, Any]] = []
    for index, chunk in enumerate(chunks, start=1):
        if chunk.document_id not in names:
            name = (
                chunk.metadata.get("document_name")
                or chunk.metadata.get("file_name")
                or chunk.metadata.get("title")
            )
            if not name:
                from backend.db.crud import fetch_study_document

                row = fetch_study_document(authenticated_user, chunk.document_id)
                name = (row or {}).get("title") or (row or {}).get("file_name") or chunk.document_id
            names[chunk.document_id] = str(name)
        page_label = str(chunk.page_number) if chunk.page_number else "unknown"
        labeled.append((f"[S{index}] {names[chunk.document_id]} — page {page_label}", chunk.content))
        sources.append({
            "source_id": f"S{index}",
            "chunk_id": chunk.chunk_id,
            "document_id": chunk.document_id,
            "document_name": names[chunk.document_id],
            "page_number": chunk.page_number,
            "similarity": chunk.similarity,
        })

    context, used_count = build_context(labeled, max_chars=max_context_chars)
    if used_count == 0:
        yield {"type": "sources", "sources": []}
        yield {"type": "delta", "content": "I couldn't find relevant information in the selected study material."}
        yield {"type": "provider", "provider": "retrieval"}
        yield {"type": "done"}
        return
    yield {"type": "sources", "sources": sources[:used_count]}
    prompt = build_rag_prompt(question, context, difficulty=difficulty)
    try:
        for event in stream_response(prompt, max_tokens=1500):
            yield event
            if event.get("type") in {"done", "error"}:
                return
    except Exception as exc:
        raise RAGChainError("Answer generation failed.") from exc
