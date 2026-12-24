"""API router aggregator for all backend endpoint modules."""

from fastapi import APIRouter

from backend.routes.chat import router as chat_router
from backend.routes.export import router as export_router
from backend.routes.google_drive import router as google_drive_router
from backend.routes.health import router as health_router
from backend.routes.ingestion import router as ingestion_router
from backend.routes.pdf import router as pdf_router
from backend.routes.rag import router as rag_router
from backend.routes.study_pack import router as study_pack_router

router = APIRouter(prefix="/api", tags=["EduGenius AI"])
router.include_router(health_router)
router.include_router(chat_router)
router.include_router(study_pack_router)
router.include_router(pdf_router)
router.include_router(ingestion_router)
router.include_router(rag_router)
router.include_router(export_router)
router.include_router(google_drive_router)

__all__ = ["router"]
