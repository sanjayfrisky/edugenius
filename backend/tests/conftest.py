
"""Pytest configuration that disables .env loading and external network calls."""

import os

import dotenv

# Prevent module-level load_dotenv() calls in backend.core.config and
# modules.ai_generator from reading .env or .env.local during test runs.
dotenv.load_dotenv = lambda *_args, **_kwargs: False

# Ensure LangSmith tracing and real provider/service credentials are disabled.
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"

for _env_var in (
    "LANGSMITH_API_KEY",
    "LANGCHAIN_API_KEY",
    "GEMINI_API_KEY",
    "GROQ_API_KEY",
    "MISTRAL_API_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
    "SUPABASE_SECRET_KEY",
    "GOOGLE_TOKEN_ENCRYPTION_KEY",
):
    os.environ.pop(_env_var, None)
