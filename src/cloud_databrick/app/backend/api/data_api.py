"""Data preview and export API routes."""

from loguru import logger
from fastapi import APIRouter, Depends, HTTPException, Query

from databricks.sdk import WorkspaceClient

from ..core.dependencies import get_workspace_client, get_current_user
from ..core.config import settings
from ..models import CurrentUserResponse, FileDataResponse
from ..repositories.dbsql_repo import DBSQLRepository
from ..services.data_service import DataService
from ..services.file_service import FileService

router = APIRouter(prefix="/api", tags=["data"])


def get_dbsql_repo(
    wc: WorkspaceClient = Depends(get_workspace_client),
) -> DBSQLRepository:
    """Create DBSQL repository."""
    logger.debug("Creating DBSQLRepository for data request")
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
    """Create file service."""
    logger.debug("Creating FileService for data request")
    service = FileService(workspace_client=wc, dbsql_repo=repo)
    logger.debug("FileService created")
    return service


def get_data_service(repo: DBSQLRepository = Depends(get_dbsql_repo)) -> DataService:
    """Create data service."""
    logger.debug("Creating DataService")
    service = DataService(dbsql_repo=repo)
    logger.debug("DataService created")
    return service


@router.get("/files/{file_id}/data", response_model=FileDataResponse)
async def get_file_data(
    file_id: str,
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=500),
    sort_by: str | None = Query(None),
    sort_order: str = Query("asc"),
    current_user: CurrentUserResponse = Depends(get_current_user),
    file_service: FileService = Depends(get_file_service),
    data_service: DataService = Depends(get_data_service),
):
    """
    Get paginated preview of file data.

    Reads from the Delta table created during ingestion.
    """
    logger.info(f"=== GET /api/files/{file_id}/data: user={current_user.user_id} ===")
    logger.debug(
        f"Params: page={page}, limit={limit}, sort_by={sort_by}, sort_order={sort_order}"
    )

    file_meta = file_service.get_file(file_id, current_user.user_id)
    if not file_meta:
        logger.warning(f"Data preview rejected - file not found: file_id={file_id}")
        raise HTTPException(status_code=404, detail="File not found")

    status = file_meta.get("status")
    logger.debug(f"File status: {status}")
    if status != "processed":
        logger.warning(f"Data preview rejected - file not ready: status={status}")
        raise HTTPException(status_code=400, detail=f"File not ready (status={status})")

    delta_table_path = file_meta.get("delta_table_path")
    logger.debug(f"Delta table path: {delta_table_path}")
    if not delta_table_path:
        logger.warning("Data preview rejected - no delta table")
        raise HTTPException(status_code=400, detail="File has no Delta table")

    logger.debug("Calling data_service.get_data_preview")
    result = data_service.get_data_preview(
        table_path=delta_table_path,
        page=page,
        limit=limit,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    logger.info(f" Data preview returned: {len(result.get('data', []))} rows")
    return FileDataResponse(**result)
