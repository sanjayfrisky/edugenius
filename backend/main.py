import sys
from contextlib import asynccontextmanager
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
from backend.utils.performance import PerformanceMiddleware  # noqa: E402
from modules.ai_generator import close_provider_clients  # noqa: E402
from backend.workers.ingestion_dispatcher import ingestion_dispatcher  # noqa: E402


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Drain accepted ingestion jobs and release provider clients on shutdown."""
    try:
        yield
    finally:
        from starlette.concurrency import run_in_threadpool

        await run_in_threadpool(ingestion_dispatcher.shutdown)
        await run_in_threadpool(close_provider_clients)

settings = get_settings()

app = FastAPI(
    title="EduGenius AI API",
    description="FastAPI wrapper around EduGenius AI study guide modules and LangGraph agents.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(PerformanceMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(router)
