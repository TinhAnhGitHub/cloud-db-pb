"""Chat API routes — SSE streaming to agent endpoint."""

from loguru import logger
from fastapi import APIRouter, Depends, HTTPException
from starlette.responses import StreamingResponse

from ..core.dependencies import get_current_user, get_file_service, get_chat_service
from ..models import (
    ChatDeleteResponse,
    CurrentUserResponse,
    ChatMessageRequest,
    SessionCreateRequest,
    ChatSessionSummary,
)
from ..services.chat_service import ChatService
from ..services.file_service import FileService
from ..services.flush_worker import flush_worker

router = APIRouter(prefix="/api/chat", tags=["chat"])


# ── Session management ─────────────────────────────────────────


@router.post("/sessions", response_model=ChatSessionSummary)
async def create_session(
    body: SessionCreateRequest,
    current_user: CurrentUserResponse = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service),
):
    logger.info(f"=== POST /api/chat/sessions: user={current_user.user_id} ===")
    session = chat_service.create_session(
        user_id=current_user.user_id,
        title=body.title,
        file_ids=body.file_ids,
        table_paths=body.table_paths,
    )
    return session


@router.get("/sessions")
async def list_sessions(
    current_user: CurrentUserResponse = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service),
):
    logger.info(f"=== GET /api/chat/sessions: user={current_user.user_id} ===")
    sessions = chat_service.list_sessions(user_id=current_user.user_id)
    return {"sessions": sessions}


@router.get("/sessions/{session_id}")
async def get_session(
    session_id: str,
    current_user: CurrentUserResponse = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service),
):
    logger.info(
        f"=== GET /api/chat/sessions/{session_id}: user={current_user.user_id} ==="
    )
    session = chat_service.get_session(session_id, current_user.user_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@router.delete("/sessions/{session_id}", response_model=ChatDeleteResponse)
async def delete_session(
    session_id: str,
    current_user: CurrentUserResponse = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service),
):
    logger.info(
        f"=== DELETE /api/chat/sessions/{session_id}: user={current_user.user_id} ==="
    )
    deleted = chat_service.delete_session(session_id, current_user.user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Session not found")
    return deleted


@router.get("/sessions/{session_id}/thread")
async def get_thread(
    session_id: str,
    current_user: CurrentUserResponse = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service),
):
    logger.info(f"=== GET /api/chat/sessions/{session_id}/thread ===")
    thread = chat_service.get_thread(session_id, current_user.user_id)
    if not thread:
        raise HTTPException(status_code=404, detail="Session not found")
    return thread


@router.get("/sessions/{session_id}/events")
async def get_events(
    session_id: str,
    current_user: CurrentUserResponse = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service),
):
    logger.info(f"=== GET /api/chat/sessions/{session_id}/events ===")
    events = chat_service.get_events(session_id, current_user.user_id)
    return {"events": events}


# ── Image serving ─────────────────────────────────────────────────


@router.get("/images")
async def get_image(
    path: str,
    current_user: CurrentUserResponse = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service),
):
    """Serve an image from UC Volume as a base64 data-URL dict.

    Query param ``path`` should be a full volume path, e.g.
    ``/Volumes/ae_eco_datacatalog_dev/kfv/data_analyst_images/user/session/chart.png``.
    """
    logger.info(f"=== GET /api/chat/images?path={path} ===")
    images = chat_service.resolve_image_paths([path])
    if not images:
        raise HTTPException(status_code=404, detail="Image not found")
    return images[0]


# ── Message streaming ──────────────────────────────────────────


@router.post("/sessions/{session_id}/message")
async def session_chat_message(
    session_id: str,
    body: ChatMessageRequest,
    current_user: CurrentUserResponse = Depends(get_current_user),
    file_service: FileService = Depends(get_file_service),
    chat_service: ChatService = Depends(get_chat_service),
):
    """
    Send a chat message within an existing session and stream agent response via SSE.

    SSE event types:
    - message_start: {id, role}
    - content_start: {type}
    - content_delta: {text}
    - tool_call_start: {name, call_id}
    - tool_call: {name, call_id, arguments}
    - tool_result: {call_id, output}
    - content_stop: {}
    - message_stop: {}
    - error: {message}
    """
    logger.info(
        f"=== POST /api/chat/sessions/{session_id}/message: "
        f"user={current_user.user_id}, file_ids={body.file_ids} ==="
    )

    # Verify session ownership
    session = chat_service.get_session(session_id, current_user.user_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Resolve file IDs to Delta table paths
    resolved_file_ids = body.file_ids or session.selected_file_ids
    if not resolved_file_ids and not session.selected_table_paths:
        raise HTTPException(status_code=400, detail="At least one file_id is required")

    delta_table_paths: list[str] = []
    for fid in resolved_file_ids:
        logger.debug(f"Fetching file metadata for chat: file_id={fid}")
        file_meta = file_service.get_file_for_chat(fid, current_user.user_id)
        if not file_meta:
            logger.warning(f"Chat rejected - file not found: file_id={fid}")
            raise HTTPException(status_code=404, detail=f"File not found: {fid}")

        status = file_meta.get("status")
        if status != "processed":
            logger.warning(
                f"Chat rejected - file not ready: file_id={fid}, status={status}"
            )
            raise HTTPException(
                status_code=400, detail=f"File {fid} not ready (status={status})"
            )

        delta_table_path = file_meta.get("delta_table_path")
        if not delta_table_path:
            logger.warning(f"Chat rejected - no delta table path for file_id={fid}")
            raise HTTPException(
                status_code=400, detail=f"File {fid} has no Delta table"
            )

        delta_table_paths.append(delta_table_path)

    if not delta_table_paths:
        delta_table_paths = list(session.selected_table_paths)

    logger.info(
        f"Starting SSE stream for session {session_id}: "
        f"file_ids={resolved_file_ids}, tables={delta_table_paths}"
    )

    sse_generator, recorder = await chat_service.session_chat_message(
        session_id=session_id,
        user_id=current_user.user_id,
        message=body.message,
        file_ids=resolved_file_ids,
        delta_table_paths=delta_table_paths,
    )

    flush_worker.enqueue(recorder)

    return StreamingResponse(
        sse_generator,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


# ── Legacy bridge (migration step) ──────────────────────────────


@router.post("/message")
async def chat_message(
    body: ChatMessageRequest,
    current_user: CurrentUserResponse = Depends(get_current_user),
    file_service: FileService = Depends(get_file_service),
    chat_service: ChatService = Depends(get_chat_service),
):
    """
    Legacy chat endpoint — forwards to session-based flow.
    Will be removed after frontend migration.
    """
    logger.warning(
        "DEPRECATED: POST /api/chat/message called — use POST /api/chat/sessions/{id}/message"
    )

    if not body.file_ids:
        raise HTTPException(status_code=400, detail="At least one file_id is required")

    # Resolve file IDs to Delta table paths
    delta_table_paths: list[str] = []
    for fid in body.file_ids:
        file_meta = file_service.get_file_for_chat(fid, current_user.user_id)
        if not file_meta:
            raise HTTPException(status_code=404, detail=f"File not found: {fid}")
        status = file_meta.get("status")
        if status != "processed":
            raise HTTPException(
                status_code=400, detail=f"File {fid} not ready (status={status})"
            )
        delta_table_path = file_meta.get("delta_table_path")
        if not delta_table_path:
            raise HTTPException(
                status_code=400, detail=f"File {fid} has no Delta table"
            )
        delta_table_paths.append(delta_table_path)

    # Create or reuse session
    if body.session_id:
        session = chat_service.get_session(body.session_id, current_user.user_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        sse_generator, recorder = await chat_service.session_chat_message(
            session_id=body.session_id,
            user_id=current_user.user_id,
            message=body.message,
            file_ids=body.file_ids,
            delta_table_paths=delta_table_paths,
        )
    else:
        session = chat_service.create_session(
            user_id=current_user.user_id,
            title=body.message[:80],
            file_ids=body.file_ids,
            table_paths=delta_table_paths,
        )
        sse_generator, recorder = await chat_service.session_chat_message(
            session_id=session.session_id,
            user_id=current_user.user_id,
            message=body.message,
            file_ids=body.file_ids,
            delta_table_paths=delta_table_paths,
        )

    flush_worker.enqueue(recorder)

    return StreamingResponse(
        sse_generator,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
