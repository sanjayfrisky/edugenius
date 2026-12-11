"""Authenticated ingestion job progress endpoint."""

from fastapi import APIRouter, Depends, HTTPException

from backend.core.security import AuthenticatedUser, get_current_user
from backend.db.crud import fetch_ingestion_job
from backend.models.ingestion import IngestionJobStatus

router = APIRouter(prefix="/ingestion", tags=["Ingestion"])


@router.get("/jobs/{job_id}", response_model=IngestionJobStatus)
def get_ingestion_job_status(
    job_id: str,
    authenticated_user: AuthenticatedUser = Depends(get_current_user),
) -> IngestionJobStatus:
    """Return progress only when the job belongs to the signed-in user."""
    job = fetch_ingestion_job(authenticated_user, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Ingestion job not found.")
    return IngestionJobStatus.model_validate(job)
