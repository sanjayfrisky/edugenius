import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Ensure project root is on sys.path so `modules.*` and `backend.*` imports resolve
# cleanly regardless of the working directory used to launch Uvicorn.
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.core.config import get_settings  # noqa: E402
from backend.routes import router  # noqa: E402

settings = get_settings()

app = FastAPI(
    title="EduGenius AI API",
    description="FastAPI wrapper around EduGenius AI study guide modules and LangGraph agents.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
