"""LLM provider client wrapper delegating to modules.ai_generator."""

from modules.ai_generator import generate_ai_response
from modules.ai_generator import generate_ai_response_stream


def generate_response(
    prompt: str,
    max_tokens: int = 4000,
) -> tuple[str | None, str | None, str | None]:
    """Generate a completion using configured fallback providers (Gemini -> Groq -> Mistral)."""
    return generate_ai_response(prompt, max_tokens=max_tokens)


def stream_response(prompt: str, max_tokens: int = 4000):
    """Yield streaming events using the same configured provider fallback order."""
    yield from generate_ai_response_stream(prompt, max_tokens=max_tokens)


def generate_response_with_callback(prompt: str, max_tokens: int, callback):
    """Collect a streamed completion while forwarding provider events to a caller."""
    parts: list[str] = []
    provider = None
    error = None
    events = stream_response(prompt, max_tokens=max_tokens)
    for event in events:
        if callback(event) is False:
            close = getattr(events, "close", None)
            if close:
                close()
            error = "Generation was stopped."
            break
        if event.get("type") == "provider":
            provider = event.get("provider")
        elif event.get("type") == "delta":
            parts.append(event.get("content", ""))
        elif event.get("type") == "error":
            error = event.get("error") or "The response stream failed."
            break
    result = "".join(parts)
    if not result.strip() and not error:
        error = "The provider returned an empty response."
    return (result or None), error, provider


def stream_was_cancelled(callback) -> bool:
    """Return whether the owner of an agent stream has requested cancellation."""
    cancelled = getattr(callback, "cancelled", False)
    return bool(cancelled() if callable(cancelled) else cancelled)
