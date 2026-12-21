"""Backward-compatible public interface for AI generation and provider controls."""

from .generator import generate_ai_response, generate_ai_response_stream
from .provider_state import (
    OpenRouterHTTPError,
    ProviderCancelledError,
    ProviderOutputTruncatedError,
    ProviderQueueTimeoutError,
    PromptBudgetExceededError,
    close_provider_clients,
    clear_provider_metrics,
    get_last_provider_metrics,
    get_provider_availability,
    get_provider_metrics,
    revalidate_provider,
)
from .rate_limiter import (
    RateLimitBackendError,
    UserRateLimitError,
    clear_user_rate_limits,
    enforce_user_rate_limit,
)

__all__ = [
    "OpenRouterHTTPError",
    "ProviderCancelledError",
    "ProviderOutputTruncatedError",
    "ProviderQueueTimeoutError",
    "PromptBudgetExceededError",
    "RateLimitBackendError",
    "UserRateLimitError",
    "clear_provider_metrics",
    "clear_user_rate_limits",
    "close_provider_clients",
    "enforce_user_rate_limit",
    "generate_ai_response",
    "generate_ai_response_stream",
    "get_last_provider_metrics",
    "get_provider_availability",
    "get_provider_metrics",
    "revalidate_provider",
]
