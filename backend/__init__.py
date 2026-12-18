"""EduGenius backend package defaults."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Load project .env before deciding tracing defaults so LangSmith settings are respected.
_ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(_ROOT_DIR / ".env")

if not (os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")):
    os.environ.setdefault("LANGCHAIN_TRACING_V2", "false")
    os.environ.setdefault("LANGSMITH_TRACING", "false")
