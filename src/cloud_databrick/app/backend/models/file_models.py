"""File management Pydantic models."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class FileMetadata(BaseModel):
    file_id: str | None = None
    user_id: str | None = None
    original_filename: str | None = None
    volume_path: str | None = None
    delta_table_path: str | None = None
    row_count: int | None = None
    columns: list[str] = Field(default_factory=list)
    status: str | None = None
    error_message: str | None = None
    uploaded_at: datetime | str | None = None
    processed_at: datetime | str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class FileListResponse(BaseModel):
    files: list[FileMetadata] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    pages: int = 0


class UploadResponse(BaseModel):
    file_id: str | None = None
    original_filename: str
    volume_path: str
    delta_table_path: str | None = None
    row_count: int | None = None
    status: str
    message: str


class FileDataResponse(BaseModel):
    columns: list[str] = Field(default_factory=list)
    data: list[list[Any]] = Field(default_factory=list)
    total_rows: int = 0
    page: int = 1
    pages: int = 0


class ColumnStat(BaseModel):
    name: str
    dtype: str
    null_count: int | None = None
    unique_count: int | None = None
    min: Any | None = None
    max: Any | None = None
    mean: float | None = None
    std: float | None = None


class ColumnStatsResponse(BaseModel):
    columns: list[ColumnStat] = Field(default_factory=list)


class ExportRequest(BaseModel):
    file_id: str
    format: str = "csv"
    columns: list[str] | None = None
    limit: int | None = None
    selected_rows: list[int] | None = None
