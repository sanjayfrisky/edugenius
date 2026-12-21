"""Study pack generation endpoint."""

from contextvars import copy_context
import inspect
from queue import Queue
from threading import BoundedSemaphore, Event, Thread
from contextvars import copy_context

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from backend.ai.agents import coordinate_study_pack
from backend.core.security import AuthenticatedUser, get_current_user
from backend.models.study_pack import (
    GenerateStudyPackRequest,
    GenerateStudyPackResponse,
    StudyPack,
)
from backend.utils.sse import encode_sse
from modules.ai_generator import RateLimitBackendError, UserRateLimitError, enforce_user_rate_limit

router = APIRouter()
_STUDY_PACK_STREAM_SLOTS = BoundedSemaphore(4)


def _stream_study_pack(lecture_text: str, difficulty: str, user_id: str = ""):
    if not _STUDY_PACK_STREAM_SLOTS.acquire(blocking=False):
        yield encode_sse({"type": "error", "error": "Study-pack streaming is busy. Please try again shortly."})
        return

    events: Queue[dict | None] = Queue()
    cancelled = Event()

    def publish(event: dict) -> bool:
        if cancelled.is_set():
            return False
        events.put({"type": "agent_event", **event})
        return True

    publish.cancelled = cancelled.is_set

    def run_generation() -> None:
        try:
            kwargs = {"stream_callback": publish}
            if "user_id" in inspect.signature(coordinate_study_pack).parameters:
                kwargs["user_id"] = user_id
            study_pack, error, agent_providers = coordinate_study_pack(
                lecture_text,
                difficulty,
                **kwargs,
            )
            if error or not study_pack:
                events.put({"type": "error", "error": error or "Study pack generation failed."})
            else:
                providers = list(dict.fromkeys((agent_providers or {}).values()))
                result = GenerateStudyPackResponse(
                    study_pack=StudyPack(**study_pack),
                    provider=" + ".join(providers) if providers else "Unknown",
                    agent_providers=agent_providers,
                )
                events.put({"type": "final", "response": result.model_dump(mode="json")})
                events.put({"type": "done"})
        except Exception:
            events.put({"type": "error", "error": "Study pack generation failed."})
        finally:
            events.put(None)
            _STUDY_PACK_STREAM_SLOTS.release()

    context = copy_context()
    worker = Thread(target=context.run, args=(run_generation,), name="study-pack-stream", daemon=True)
    try:
        worker.start()
    except Exception:
        _STUDY_PACK_STREAM_SLOTS.release()
        yield encode_sse({"type": "error", "error": "Study-pack streaming could not be started."})
        return
    try:
        while True:
            event = events.get()
            if event is None:
                break
            yield encode_sse(event)
    finally:
        cancelled.set()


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

    try:
        enforce_user_rate_limit(_user)
    except UserRateLimitError as exc:
        raise HTTPException(
            status_code=429,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except RateLimitBackendError as exc:
        raise HTTPException(status_code=503, detail="Rate limiting is temporarily unavailable.") from exc

    if payload.stream:
        return StreamingResponse(
            _stream_study_pack(payload.lecture_text, payload.difficulty, user_id=_user.user_id),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
        )

    call_kwargs = {}
    if "user_id" in inspect.signature(coordinate_study_pack).parameters:
        call_kwargs["user_id"] = _user.user_id
    study_pack, error, agent_providers = coordinate_study_pack(
        payload.lecture_text,
        payload.difficulty,
        **call_kwargs,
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
