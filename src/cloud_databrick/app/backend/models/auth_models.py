"""Auth Pydantic models."""

from pydantic import BaseModel


class CurrentUserResponse(BaseModel):
    user_id: str
    email: str
    display_name: str
    avatar_url: str | None = None
