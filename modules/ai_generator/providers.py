import json
import os
from functools import lru_cache

import httpx

from .provider_state import (
    ProviderOutputTruncatedError,
    _capture_finish_reason,
    _capture_provider_usage,
    _is_truncated_finish_reason,
    _provider_http_timeout,
    _provider_timeouts,
    _raise_openrouter_http_error,
    _response_finish_reason,
    _track_client,
)


class _GeminiPhaseTimeoutClient(httpx.Client):
    """Preserve connect/read timeout phases despite Gemini's scalar request timeout."""

    def __init__(self, timeout: httpx.Timeout, **kwargs):
        self._phase_timeout = timeout
        super().__init__(timeout=timeout, **kwargs)

    def build_request(self, *args, **kwargs):
        # google-genai passes one scalar HttpOptions timeout on every request.
        if kwargs.get("timeout") is not None:
            kwargs["timeout"] = self._phase_timeout
        return super().build_request(*args, **kwargs)

def _generate_with_gemini(prompt, max_tokens, api_key, model):
    client = _gemini_client(api_key)
    from google.genai import types
    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(max_output_tokens=max_tokens),
    )
    _capture_provider_usage(response)
    finish_reason = _response_finish_reason(response)
    _capture_finish_reason(finish_reason)
    if _is_truncated_finish_reason(finish_reason):
        raise ProviderOutputTruncatedError("Gemini stopped at its output token limit.")
    return response.text

def _generate_with_groq(prompt, max_tokens, api_key, model):
    client = _groq_client(api_key)
    request = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_completion_tokens": max_tokens,
    }
    if "gpt-oss" in (model or "").casefold():
        request["reasoning_effort"] = "low"
    try:
        response = client.chat.completions.create(**request)
    except TypeError as exc:
        if "reasoning_effort" in str(exc) and "reasoning_effort" in request:
            request.pop("reasoning_effort", None)
        if "max_completion_tokens" in str(exc):
            request["max_tokens"] = request.pop("max_completion_tokens")
        elif "reasoning_effort" not in str(exc):
            raise
        response = client.chat.completions.create(**request)
    _capture_provider_usage(response)
    choice = response.choices[0]
    finish_reason = getattr(choice, "finish_reason", None)
    _capture_finish_reason(finish_reason)
    if _is_truncated_finish_reason(finish_reason):
        raise ProviderOutputTruncatedError("Groq stopped at its output token limit.")
    return choice.message.content

def _generate_with_mistral(prompt, max_tokens, api_key, model):
    client = _mistral_client(model, api_key, max_tokens)

    response = client.invoke(prompt)
    _capture_provider_usage(response)
    finish_reason = _response_finish_reason(response)
    _capture_finish_reason(finish_reason)
    if _is_truncated_finish_reason(finish_reason):
        raise ProviderOutputTruncatedError("Mistral stopped at its output token limit.")
    return response.content

def _stream_with_gemini(prompt, max_tokens, api_key, model):
    client = _gemini_client(api_key)
    from google.genai import types
    response_stream = client.models.generate_content_stream(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(max_output_tokens=max_tokens),
    )
    for chunk in response_stream:
        _capture_provider_usage(chunk)
        _capture_finish_reason(_response_finish_reason(chunk))
        text = getattr(chunk, "text", None)
        if text:
            yield text

def _stream_with_groq(prompt, max_tokens, api_key, model):
    client = _groq_client(api_key)
    request = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_completion_tokens": max_tokens,
        "stream": True,
    }
    try:
        stream = client.chat.completions.create(**request)
    except TypeError as exc:
        if "max_completion_tokens" not in str(exc):
            raise
        request["max_tokens"] = request.pop("max_completion_tokens")
        stream = client.chat.completions.create(**request)
    for chunk in stream:
        _capture_provider_usage(chunk)
        choices = getattr(chunk, "choices", None) or []
        if not choices:
            continue
        _capture_finish_reason(getattr(choices[0], "finish_reason", None))
        text = getattr(getattr(choices[0], "delta", None), "content", None)
        if text:
            yield text

def _stream_with_mistral(prompt, max_tokens, api_key, model):
    llm = _mistral_client(model, api_key, max_tokens)
    for chunk in llm.stream(prompt):
        _capture_provider_usage(chunk)
        _capture_finish_reason(_response_finish_reason(chunk))
        content = getattr(chunk, "content", "")
        if isinstance(content, str) and content:
            yield content
        elif isinstance(content, list):
            for block in content:
                text = block.get("text") if isinstance(block, dict) else None
                if text:
                    yield text

def _generate_with_openrouter(prompt, max_tokens, api_key, model):
    client = _openrouter_client(api_key)
    response = client.post(
        "/chat/completions",
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
        },
    )
    _raise_openrouter_http_error(response)
    payload = response.json()
    _capture_provider_usage(payload)
    choices = payload.get("choices") or []
    if not choices:
        raise ValueError("OpenRouter returned no completion choices.")
    choice = choices[0]
    finish_reason = choice.get("finish_reason")
    _capture_finish_reason(finish_reason)
    if _is_truncated_finish_reason(finish_reason):
        raise ProviderOutputTruncatedError("OpenRouter stopped at its output token limit.")
    message = choice.get("message") or {}
    return message.get("content")

def _stream_with_openrouter(prompt, max_tokens, api_key, model):
    client = _openrouter_client(api_key)
    with client.stream(
        "POST",
        "/chat/completions",
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "stream": True,
        },
    ) as response:
        _raise_openrouter_http_error(response)
        for raw_line in response.iter_lines():
            if not raw_line:
                continue
            line = raw_line.decode("utf-8") if isinstance(raw_line, bytes) else raw_line
            if not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if data_str == "[DONE]":
                break
            try:
                chunk = json.loads(data_str)
            except ValueError:
                continue
            _capture_provider_usage(chunk)
            choices = chunk.get("choices") or []
            if not choices:
                continue
            _capture_finish_reason(choices[0].get("finish_reason"))
            delta = choices[0].get("delta") or {}
            text = delta.get("content")
            if text:
                yield text

@lru_cache(maxsize=12)
def _gemini_client(api_key):
    from google import genai
    from google.genai import types
    return _track_client(genai.Client(api_key=api_key, http_options=_gemini_http_options(types)))

@lru_cache(maxsize=12)
def _groq_client(api_key):
    from groq import Groq
    timeout = _provider_http_timeout("Groq")
    return _track_client(Groq(api_key=api_key, timeout=timeout, max_retries=0))

@lru_cache(maxsize=12)
def _openrouter_client(api_key):
    import httpx
    base_url = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
    return _track_client(
        httpx.Client(
            base_url=base_url,
            timeout=_provider_http_timeout("OpenRouter"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "X-Title": "EduGenius AI",
            },
        )
    )

@lru_cache(maxsize=24)
def _mistral_client(model, api_key, max_tokens):
    from langchain_mistralai import ChatMistralAI
    return _track_client(ChatMistralAI(model=model, api_key=api_key, max_tokens=max_tokens,
                                       temperature=0.3, max_retries=0,
                                       timeout=int(_provider_timeouts("Mistral")["read"])))

def _gemini_http_options(types):
    """Apply distinct HTTPX connect/read timeouts and disable hidden SDK retries."""
    timeout_values = _provider_timeouts("Gemini")
    phase_timeout = httpx.Timeout(**timeout_values)
    options = {"timeout": int(timeout_values["read"] * 1000)}
    try:
        options["httpx_client"] = _track_client(_GeminiPhaseTimeoutClient(phase_timeout))
    except Exception as exc:
        # Keep the SDK's regular client fallback if a custom client cannot initialize.
        logger.warning("gemini_split_timeout_client_unavailable error_type=%s", type(exc).__name__)
    return types.HttpOptions(
        **options,
        retry_options=types.HttpRetryOptions(attempts=1),
    )
