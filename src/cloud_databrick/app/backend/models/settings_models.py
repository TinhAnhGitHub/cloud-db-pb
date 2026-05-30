"""Settings Pydantic models — user profile persisted in UC."""

from datetime import datetime

from pydantic import BaseModel


class SettingsResponse(BaseModel):
    user_id: str
    display_name: str
    email: str
    avatar_url: str | None = None
    updated_at: datetime | str | None = None


class SettingsUpdateRequest(BaseModel):
    display_name: str | None = None
    email: str | None = None
    avatar_url: str | None = None


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail
