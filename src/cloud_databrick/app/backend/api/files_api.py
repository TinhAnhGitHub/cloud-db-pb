"""Files API routes — CRUD operations for file management."""

from loguru import logger
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from starlette.responses import StreamingResponse

from databricks.sdk import WorkspaceClient

from ..core.dependencies import get_workspace_client, get_current_user
from ..core.config import settings
from ..models import CurrentUserResponse, FileMetadata, FileListResponse
from ..repositories.dbsql_repo import DBSQLRepository
from ..services.file_service import FileService

router = APIRouter(prefix="/api/files", tags=["files"])


def get_dbsql_repo(
    wc: WorkspaceClient = Depends(get_workspace_client),
) -> DBSQLRepository:
    """Create DBSQL repository with workspace client."""
    logger.debug("Creating DBSQLRepository for request")
    repo = DBSQLRepository(
        workspace_client=wc,
        warehouse_id=settings.warehouse_id,
        catalog=settings.uc_catalog,
        schema=settings.uc_schema,
    )
    logger.debug("DBSQLRepository created")
    return repo


def get_file_service(
    wc: WorkspaceClient = Depends(get_workspace_client),
    repo: DBSQLRepository = Depends(get_dbsql_repo),
) -> FileService:
    """Create file service with dependencies."""
    logger.debug("Creating FileService for request")
    service = FileService(workspace_client=wc, dbsql_repo=repo)
    logger.debug("FileService created")
    return service


@router.post("/upload-multi")
async def upload_files_multi(
    files: list[UploadFile] = File(...),
    current_user: CurrentUserResponse = Depends(get_current_user),
    file_service: FileService = Depends(get_file_service),
):
    """
    Upload multiple CSV files with SSE progress streaming.

    Returns SSE stream with real-time progress events:
    - upload_start: {file_ids, total}
    - file_uploaded: {file_id, filename, volume_path}
    - job_started: {file_id, run_id, status}
    - file_complete: {file_id, status, delta_table_path, row_count}
    - file_error: {file_id, message}
    - upload_complete: {success, errors, files}
    """
    logger.info(
        f"=== POST /api/files/upload-multi: user={current_user.user_id}, count={len(files)} ==="
    )

    file_data = []
    for i, f in enumerate(files):
        content = await f.read()
        filename = f.filename or f"file_{i}.csv"
        file_size = len(content)
        logger.debug(f"File #{i}: {filename}, size={file_size} bytes")
        file_data.append((filename, content, file_size))

    if len(file_data) == 0:
        logger.warning("No files provided for multi-upload")
        raise HTTPException(status_code=400, detail="No files provided")

    total_size = sum(size for _, _, size in file_data)
    max_multi_size = 500 * 1024 * 1024  # 500MB
    logger.debug(f"Total upload size: {total_size / (1024 * 1024):.2f} MB")

    if total_size > max_multi_size:
        logger.warning(
            f"Multi-upload too large: {total_size / (1024 * 1024):.1f}MB > 500MB"
        )
        raise HTTPException(status_code=400, detail="Total size exceeds 500MB limit")

    logger.info(f"Starting SSE stream for {len(file_data)} files")
    sse_generator = file_service.generate_upload_sse(
        user_id=current_user.user_id,
        files=file_data,
    )

    logger.debug("Returning StreamingResponse for SSE")
    return StreamingResponse(
        sse_generator,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@router.get("", response_model=FileListResponse)
async def list_files(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    status: str | None = Query(None),
    search: str | None = Query(None),
    current_user: CurrentUserResponse = Depends(get_current_user),
    file_service: FileService = Depends(get_file_service),
):
    """
    List uploaded files for the current user.

    Supports pagination, status filtering, and filename search.
    """
    logger.info(
        f"=== GET /api/files: user={current_user.user_id}, page={page}, limit={limit} ==="
    )
    logger.debug(f"Filters: status={status}, search={search}")

    result = file_service.list_files(
        user_id=current_user.user_id,
        page=page,
        limit=limit,
        status=status,
        search=search,
    )
    logger.info(
        f" List returned: {len(result.get('files', []))} files, total={result.get('total')}"
    )
    return FileListResponse(**result)


@router.get("/{file_id}", response_model=FileMetadata)
async def get_file(
    file_id: str,
    current_user: CurrentUserResponse = Depends(get_current_user),
    file_service: FileService = Depends(get_file_service),
):
    """
    Get metadata for a specific file.

    Also polls job status if file is currently processing.
    """
    logger.info(f"=== GET /api/files/{file_id}: user={current_user.user_id} ===")

    result = file_service.get_file(file_id, current_user.user_id)
    if not result:
        logger.warning(
            f"File not found: file_id={file_id}, user={current_user.user_id}"
        )
        raise HTTPException(status_code=404, detail="File not found")
    logger.info(f" File found: file_id={file_id}, status={result.get('status')}")
    return FileMetadata(**result)


@router.delete("/{file_id}")
async def delete_file(
    file_id: str,
    current_user: CurrentUserResponse = Depends(get_current_user),
    file_service: FileService = Depends(get_file_service),
):
    """
    Delete a file and all associated data.

    - Deletes Delta table
    - Deletes Volume file
    - Deletes metadata record
    """
    logger.info(f"=== DELETE /api/files/{file_id}: user={current_user.user_id} ===")

    try:
        result = file_service.delete_file(file_id, current_user.user_id)
        logger.info(f" File deleted: file_id={file_id}")
        return result
    except ValueError as e:
        logger.warning(f"Delete failed - file not found: {e}")
        raise HTTPException(status_code=404, detail=str(e))
