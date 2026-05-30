"""Settings API routes — user profile persisted in UC."""

from loguru import logger
from fastapi import APIRouter, Depends, HTTPException


from ..core.dependencies import get_current_user, get_dbsql_repo
from ..models import CurrentUserResponse, SettingsResponse, SettingsUpdateRequest
from ..repositories.dbsql_repo import DBSQLRepository

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("", response_model=SettingsResponse)
async def get_settings(
    current_user: CurrentUserResponse = Depends(get_current_user),
    repo: DBSQLRepository = Depends(get_dbsql_repo),
) -> SettingsResponse:
    logger.info(f"=== GET /api/settings: user_id={current_user.user_id} ===")

    row = repo.get_user_settings(current_user.user_id)

    if row:
        logger.info(f"Settings found in DB for user_id={current_user.user_id}")
        return SettingsResponse(
            user_id=row.get("user_id", current_user.user_id),
            display_name=row.get("display_name") or current_user.display_name,
            email=row.get("email") or current_user.email,
            avatar_url=row.get("avatar_url") or current_user.avatar_url,
            updated_at=row.get("updated_at"),
        )

    logger.info(
        f"No DB row for user_id={current_user.user_id}, creating from auth profile"
    )
    try:
        repo.upsert_user_settings(
            user_id=current_user.user_id,
            display_name=current_user.display_name,
            email=current_user.email,
            avatar_url=current_user.avatar_url,
        )
        logger.info(f"Settings created for user_id={current_user.user_id}")
    except Exception as e:
        logger.error(f"Failed to create settings: {e}")

    return SettingsResponse(
        user_id=current_user.user_id,
        display_name=current_user.display_name,
        email=current_user.email,
        avatar_url=current_user.avatar_url,
    )


@router.put("", response_model=SettingsResponse)
async def update_settings(
    body: SettingsUpdateRequest,
    current_user: CurrentUserResponse = Depends(get_current_user),
    repo: DBSQLRepository = Depends(get_dbsql_repo),
) -> SettingsResponse:
    logger.info(f"=== PUT /api/settings: user_id={current_user.user_id} ===")

    display_name = body.display_name or current_user.display_name
    email = body.email or current_user.email
    avatar_url = body.avatar_url or current_user.avatar_url

    try:
        repo.upsert_user_settings(
            user_id=current_user.user_id,
            display_name=display_name,
            email=email,
            avatar_url=avatar_url,
        )
        logger.info(f"Settings upserted for user_id={current_user.user_id}")
    except Exception as e:
        logger.error(f"Failed to upsert settings: {e}")
        raise HTTPException(status_code=500, detail="Failed to save settings") from e

    return SettingsResponse(
        user_id=current_user.user_id,
        display_name=display_name,
        email=email,
        avatar_url=avatar_url,
    )
