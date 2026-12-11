import os
import re
import time

from dotenv import load_dotenv


load_dotenv()


def _generate_with_gemini(prompt, max_tokens, api_key, model):
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(max_output_tokens=max_tokens),
    )
    return response.text


def _generate_with_groq(prompt, max_tokens, api_key, model):
    from groq import Groq

    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=max_tokens,
    )
    return response.choices[0].message.content



def _generate_with_mistral(prompt, max_tokens, api_key, model):
    from langchain_mistralai import ChatMistralAI

    client = ChatMistralAI(
        model=model,
        api_key=api_key,
        max_tokens=max_tokens,
        temperature=0.3
    )

    response = client.invoke(prompt)
    return response.content


def _stream_with_gemini(prompt, max_tokens, api_key, model):
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response_stream = client.models.generate_content_stream(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(max_output_tokens=max_tokens),
    )
    for chunk in response_stream:
        text = getattr(chunk, "text", None)
        if text:
            yield text


def _stream_with_groq(prompt, max_tokens, api_key, model):
    from groq import Groq

    stream = Groq(api_key=api_key).chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=max_tokens,
        stream=True,
    )
    for chunk in stream:
        choices = getattr(chunk, "choices", None) or []
        if not choices:
            continue
        text = getattr(getattr(choices[0], "delta", None), "content", None)
        if text:
            yield text


def _stream_with_mistral(prompt, max_tokens, api_key, model):
    from langchain_mistralai import ChatMistralAI

    llm = ChatMistralAI(model=model, api_key=api_key, max_tokens=max_tokens, temperature=0.3)
    for chunk in llm.stream(prompt):
        content = getattr(chunk, "content", "")
        if isinstance(content, str) and content:
            yield content
        elif isinstance(content, list):
            for block in content:
                text = block.get("text") if isinstance(block, dict) else None
                if text:
                    yield text



_PROVIDERS = (
    {
        "name": "Gemini",
        "key_env": "GEMINI_API_KEY",
        "model_env": "GEMINI_MODEL",
        "default_model": "gemini-3.8-flash",
        "generate": _generate_with_gemini,
        "stream": _stream_with_gemini,
    },
    {
        "name": "Groq",
        "key_env": "GROQ_API_KEY",
        "model_env": "GROQ_MODEL",
        "default_model": "openai/gpt-oss-120b",
        "generate": _generate_with_groq,
        "stream": _stream_with_groq,
    },
    {
        "name": "Mistral",
        "key_env": "MISTRAL_API_KEY",
        "model_env": "MISTRAL_MODEL",
        "default_model": "mistral-small-latest",
        "generate": _generate_with_mistral,
        "stream": _stream_with_mistral,
    },
)


def _safe_error(error, api_key):
    message = str(error).strip() or error.__class__.__name__
    if api_key:
        message = message.replace(api_key, "[redacted]")
    # Provider exceptions can include account identifiers; keep those out of
    # API responses and logs while retaining the useful status and reason.
    message = re.sub(r"\borg_[A-Za-z0-9_-]+\b", "[redacted organization]", message)
    return f"{error.__class__.__name__}: {message}"


def _retry_delay(error):
    """Return a bounded delay for transient provider congestion/rate limits."""
    status_code = getattr(error, "status_code", None)
    message = str(error)
    if status_code == 429 or "rate_limit_exceeded" in message.lower():
        match = re.search(r"try again in\s+([0-9.]+)s", message, re.IGNORECASE)
        # Groq includes its reset estimate in the error. Cap the wait so a
        # single request cannot hold a web worker indefinitely.
        return min(float(match.group(1)), 45.0) if match else 5.0
    if status_code == 503 or "unavailable" in message.lower():
        return 2.0
    return None


def generate_ai_response(prompt, max_tokens=2000):
    """Generate a response with the first configured provider that succeeds.

    Returns (response_text, error_message, provider_name). The provider name is
    None when no provider succeeds.
    """
    failures = []
    configured_count = 0

    for provider in _PROVIDERS:
        api_key = os.getenv(provider["key_env"], "").strip()
        if not api_key:
            continue

        configured_count += 1
        model = os.getenv(provider["model_env"], provider["default_model"]).strip()
        if not model:
            model = provider["default_model"]

        try:
            result = None
            for attempt in range(2):
                try:
                    result = provider["generate"](prompt, max_tokens, api_key, model)
                    break
                except Exception as error:
                    delay = _retry_delay(error)
                    if attempt == 0 and delay is not None:
                        time.sleep(delay)
                        continue
                    raise
            if not isinstance(result, str) or not result.strip():
                raise ValueError("The provider returned an empty response.")
            return result.strip(), None, provider["name"]
        except Exception as error:
            failures.append(
                f"{provider['name']}: {_safe_error(error, api_key)}"
            )

    if configured_count == 0:
        return (
            None,
            "No AI provider API keys are configured. Add GEMINI_API_KEY, "
            "GROQ_API_KEY, or MISTRAL_API_KEY to your .env file.",
            None,
        )

    details = "\n".join(f"- {failure}" for failure in failures)
    return (
        None,
        "All configured AI providers failed. Check the provider keys and "
        "model settings, then try again.\n" + details,
        None,
    )


def generate_ai_response_stream(prompt, max_tokens=2000):
    """Yield provider, text delta, done, or safe error events for one answer.

    Provider fallback is allowed until the first text delta. Once text is sent,
    switching providers could duplicate or contradict visible answer content.
    """
    failures = []
    configured_count = 0

    for provider in _PROVIDERS:
        api_key = os.getenv(provider["key_env"], "").strip()
        if not api_key:
            continue
        configured_count += 1
        model = os.getenv(provider["model_env"], provider["default_model"]).strip()
        if not model:
            model = provider["default_model"]

        for attempt in range(2):
            has_output = False
            try:
                chunks = provider["stream"](prompt, max_tokens, api_key, model)
                for text in chunks:
                    if not isinstance(text, str) or not text:
                        continue
                    if not has_output:
                        has_output = True
                        yield {"type": "provider", "provider": provider["name"]}
                    yield {"type": "delta", "content": text}
                if not has_output:
                    raise ValueError("The provider returned an empty response.")
                yield {"type": "done"}
                return
            except Exception as error:
                if has_output:
                    yield {"type": "error", "error": "The response stream was interrupted."}
                    return
                delay = _retry_delay(error)
                if attempt == 0 and delay is not None:
                    time.sleep(delay)
                    continue
                failures.append(f"{provider['name']}: {_safe_error(error, api_key)}")
                break

    if configured_count == 0:
        message = "No AI provider API keys are configured."
    else:
        message = "All configured AI providers failed before response streaming began."
    yield {"type": "error", "error": message}
