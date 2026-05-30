"""Authentication API routes."""

from loguru import logger
from fastapi import APIRouter, Depends

from ..core.dependencies import get_current_user
from ..models import CurrentUserResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/me", response_model=CurrentUserResponse)
async def get_me(
    current_user: CurrentUserResponse = Depends(get_current_user),
) -> CurrentUserResponse:
    """Return the authenticated Databricks user profile."""
    logger.info(f"=== GET /api/auth/me: user_id={current_user.user_id} ===")
    logger.debug(
        f"User profile: email={current_user.email}, display_name={current_user.display_name}"
    )
    logger.info(f"Auth/me returned for user: {current_user.user_id}")
    return current_user
