"""LLM provider client wrapper delegating to modules.ai_generator."""

from backend.core.tracing import clean_trace_text, trace_operation
from modules.ai_generator import (
    generate_ai_response,
    generate_ai_response_stream,
    get_last_provider_metrics,
)


def generate_response(
    prompt: str,
    max_tokens: int = 4000,
    provider_order: str | None = None,
    agent_name: str = "unknown",
) -> tuple[str | None, str | None, str | None]:
    """Generate a completion using configured fallback providers (Gemini -> Groq -> Mistral)."""
    with trace_operation(
        "llm_generate_response",
        run_type="llm",
        inputs={
            "prompt": clean_trace_text(prompt, max_chars=800),
            "max_tokens": max_tokens,
            "provider_order": provider_order,
            "agent": agent_name,
        },
    ) as span:
        if provider_order is None:
            result, error, provider = generate_ai_response(prompt, max_tokens=max_tokens, agent_name=agent_name)
        else:
            result, error, provider = generate_ai_response(
                prompt,
                max_tokens=max_tokens,
                provider_order=provider_order,
                agent_name=agent_name,
            )
        metrics = get_last_provider_metrics()
        span.set_outputs(
            {
                "provider": provider,
                "error": error,
                "response_chars": len(result or ""),
                "input_tokens": metrics.get("input_tokens"),
                "output_tokens": metrics.get("output_tokens"),
                "queue_wait_ms": metrics.get("queue_wait_ms"),
                "retry_duration_ms": metrics.get("retry_duration_ms"),
                "fallback_duration_ms": metrics.get("fallback_duration_ms"),
                "retry_count": metrics.get("retry_count"),
                "fallback_count": metrics.get("fallback_count"),
            }
        )
        return result, error, provider


def stream_response(
    prompt: str,
    max_tokens: int = 4000,
    provider_order: str | None = None,
    agent_name: str = "unknown",
):
    """Yield streaming events using the same configured provider fallback order."""
    if provider_order is None:
        yield from generate_ai_response_stream(prompt, max_tokens=max_tokens, agent_name=agent_name)
    else:
        yield from generate_ai_response_stream(
            prompt,
            max_tokens=max_tokens,
            provider_order=provider_order,
            agent_name=agent_name,
        )


def generate_response_with_callback(
    prompt: str, max_tokens: int, callback, agent_name: str = "unknown"
):
    """Collect a streamed completion while forwarding provider events to a caller."""
    with trace_operation(
        "llm_stream_response",
        run_type="llm",
        inputs={"prompt": clean_trace_text(prompt, max_chars=800), "max_tokens": max_tokens, "agent": agent_name},
    ) as span:
        parts: list[str] = []
        provider = None
        error = None
        events = stream_response(prompt, max_tokens=max_tokens, agent_name=agent_name)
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
        metrics = get_last_provider_metrics()
        span.set_outputs(
            {
                "provider": provider,
                "error": error,
                "response_chars": len(result),
                "input_tokens": metrics.get("input_tokens"),
                "output_tokens": metrics.get("output_tokens"),
                "queue_wait_ms": metrics.get("queue_wait_ms"),
                "retry_duration_ms": metrics.get("retry_duration_ms"),
                "fallback_duration_ms": metrics.get("fallback_duration_ms"),
                "retry_count": metrics.get("retry_count"),
                "fallback_count": metrics.get("fallback_count"),
            }
        )
        return (result or None), error, provider


def stream_was_cancelled(callback) -> bool:
    """Return whether the owner of an agent stream has requested cancellation."""
    cancelled = getattr(callback, "cancelled", False)
    return bool(cancelled() if callable(cancelled) else cancelled)
