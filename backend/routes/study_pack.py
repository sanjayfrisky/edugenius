"""Study pack generation endpoint."""

from fastapi import APIRouter, Depends, HTTPException

from backend.ai.agents import coordinate_study_pack
from backend.core.security import AuthenticatedUser, get_current_user
from backend.models.study_pack import (
    GenerateStudyPackRequest,
    GenerateStudyPackResponse,
    StudyPack,
)

router = APIRouter()


@router.post("/generate-study-pack", response_model=GenerateStudyPackResponse)
def create_study_pack(
    payload: GenerateStudyPackRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
):
    """Generate a complete study pack using the LangGraph Supervisor and subgraphs."""
    if not payload.lecture_text.strip():
        raise HTTPException(
            status_code=400,
            detail="Please provide lecture or syllabus content.",
        )

    study_pack, error, agent_providers = coordinate_study_pack(
        payload.lecture_text,
        payload.difficulty,
    )
    if error or not study_pack:
        raise HTTPException(
            status_code=502,
            detail=error or "Study pack generation failed.",
        )

    unique_providers = list(
        dict.fromkeys((agent_providers or {}).values())
    )
    provider_label = " + ".join(unique_providers) if unique_providers else "Unknown"

    return GenerateStudyPackResponse(
        study_pack=StudyPack(**study_pack),
        provider=provider_label,
        agent_providers=agent_providers,
    )
