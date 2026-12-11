"""LLM provider client wrapper delegating to modules.ai_generator."""

from modules.ai_generator import generate_ai_response


def generate_response(
    prompt: str,
    max_tokens: int = 4000,
) -> tuple[str | None, str | None, str | None]:
    """Generate a completion using configured fallback providers (Gemini -> Groq -> Mistral)."""
    return generate_ai_response(prompt, max_tokens=max_tokens)
