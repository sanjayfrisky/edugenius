
"""Centralized environment variable loading and application settings."""

from dataclasses import dataclass
from functools import lru_cache
import os
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[2]

# Load backend .env and frontend .env.local once at startup.
load_dotenv(ROOT_DIR / ".env")
load_dotenv(ROOT_DIR / "frontend" / ".env.local")

_DEFAULT_CORS_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]

_PROVIDER_ENV_MAP = (
    ("Gemini", "GEMINI_API_KEY"),
    ("Groq", "GROQ_API_KEY"),
    ("OpenRouter", "OPENROUTER_API_KEY"),
)


def _first_env(*names: str, default: str = "") -> str:
    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return value
    return default


def _normalize_url(url: str) -> str:
    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}"
    return url.rstrip("/")


@dataclass(frozen=True)
class Settings:
    """Immutable application settings loaded from environment variables."""

    cors_origins: tuple[str, ...]
    supabase_url: str
    supabase_publishable_key: str
    supabase_secret_key: str
    google_token_encryption_key: str
    supabase_jwt_audience: str
    gemini_api_key: str
    groq_api_key: str
    openrouter_api_key: str = ""
    openrouter_model: str = "nvidia/nemotron-3-super-120b-a12b:free"
    mistral_api_key: str = ""
    google_drive_client_id: str = ""
    google_drive_client_secret: str = ""
    google_drive_redirect_uri: str = ""
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""
    google_oauth_redirect_uri: str = ""
    langsmith_tracing: bool = False
    langsmith_project: str = "edugenius-ai"

    @property
    def configured_providers(self) -> list[str]:
        return [
            name
            for name, env_var in _PROVIDER_ENV_MAP
            if os.getenv(env_var, "").strip()
        ]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    extra_origins = [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "").split(",")
        if origin.strip()
    ]
    supabase_url = _normalize_url(
        _first_env("SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_URL")
    )
    supabase_key = _first_env(
        "SUPABASE_PUBLISHABLE_KEY",
        "SUPABASE_ANON_KEY",
        "SUPABASE_KEY",
        "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY",
        "NEXT_PUBLIC_SUPABASE_ANON_KEY",
    )
    supabase_secret_key = _first_env("SUPABASE_SECRET_KEY")
    google_token_encryption_key = _first_env(
        "GOOGLE_TOKEN_ENCRYPTION_KEY"
    )
    google_drive_redirect_uri = _first_env("GOOGLE_DRIVE_REDIRECT_URI")
    if not google_drive_redirect_uri:
        render_external_url = _normalize_url(_first_env("RENDER_EXTERNAL_URL"))
        if render_external_url:
            google_drive_redirect_uri = (
                f"{render_external_url}/api/google-drive/callback"
            )

    langsmith_flag = _first_env(
        "LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", default="false"
    ).lower()
    langsmith_key = _first_env("LANGSMITH_API_KEY", "LANGCHAIN_API_KEY")

    return Settings(
        cors_origins=tuple(_DEFAULT_CORS_ORIGINS + extra_origins),
        supabase_url=supabase_url,
        supabase_publishable_key=supabase_key,
        supabase_secret_key=supabase_secret_key,
        google_token_encryption_key=google_token_encryption_key,
        supabase_jwt_audience=_first_env(
            "SUPABASE_JWT_AUDIENCE", default="authenticated"
        ),
        gemini_api_key=_first_env("GEMINI_API_KEY"),
        groq_api_key=_first_env("GROQ_API_KEY"),
        openrouter_api_key=_first_env("OPENROUTER_API_KEY"),
        openrouter_model=_first_env(
            "OPENROUTER_MODEL",
            default="nvidia/nemotron-3-super-120b-a12b:free",
        ),
        mistral_api_key=_first_env("MISTRAL_API_KEY"),
        google_drive_client_id=_first_env("GOOGLE_DRIVE_CLIENT_ID"),
        google_drive_client_secret=_first_env("GOOGLE_DRIVE_CLIENT_SECRET"),
        google_drive_redirect_uri=google_drive_redirect_uri,
        google_oauth_client_id=_first_env("GOOGLE_OAUTH_CLIENT_ID"),
        google_oauth_client_secret=_first_env("GOOGLE_OAUTH_CLIENT_SECRET"),
        google_oauth_redirect_uri=_first_env("GOOGLE_OAUTH_REDIRECT_URI"),
        langsmith_tracing=(
            langsmith_flag in {"1", "true", "yes", "on"} and bool(langsmith_key)
        ),
        langsmith_project=_first_env(
            "LANGSMITH_PROJECT", default="edugenius-ai"
        ),
    )
