"""Chat Pydantic models."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ChatMessageRequest(BaseModel):
    session_id: str | None = None
    message: str
    file_ids: list[str] = Field(default_factory=list)


class SessionCreateRequest(BaseModel):
    title: str = ""
    file_ids: list[str] = Field(default_factory=list)
    table_paths: list[str] = Field(default_factory=list)


class ChatSessionSummary(BaseModel):
    session_id: str
    title: str
    status: Literal["active", "completed", "archived"]
    last_message_preview: str | None = None
    updated_at: datetime | str | None = None


class ChatDeleteResponse(BaseModel):
    session_id: str
    deleted: bool


class ChatSessionDetail(BaseModel):
    session_id: str
    user_id: str
    title: str
    status: Literal["active", "completed", "archived"]
    model_provider: str | None = None
    model_name: str | None = None
    selected_file_ids: list[str] = Field(default_factory=list)
    selected_table_paths: list[str] = Field(default_factory=list)
    created_at: datetime | str | None = None
    updated_at: datetime | str | None = None
    last_message_preview: str | None = None
    metadata_json: str | None = None


class TextPart(BaseModel):
    type: str = "text"
    text: str


class ToolCallPart(BaseModel):
    type: str = "tool-call"
    toolCallId: str
    toolName: str
    args: dict[str, Any] = Field(default_factory=dict)
    result: dict[str, Any] | str | None = None


ChatThreadPart = TextPart | ToolCallPart


class ChatThreadMessage(BaseModel):
    message_id: str
    role: Literal["user", "assistant", "system"]
    created_at: datetime | str | None = None
    parts: list[TextPart | ToolCallPart] = Field(default_factory=list)


class ChatThreadResponse(BaseModel):
    session: ChatSessionDetail
    messages: list[ChatThreadMessage] = Field(default_factory=list)


class ToolCallRecord(BaseModel):
    tool_call_id: str
    tool_name: str
    input_json: str | None = None
    status: str
    started_at: datetime | str | None = None
    completed_at: datetime | str | None = None
    duration_ms: int | None = None


class ToolResultRecord(BaseModel):
    tool_result_id: str
    tool_call_id: str
    output_json: str | None = None
    error_message: str | None = None
    success: bool
    created_at: datetime | str | None = None


class ChatEventResponse(BaseModel):
    event_id: str
    session_id: str
    turn_id: str
    turn_event_index: int
    event_type: str
    role: str | None = None
    content_text: str | None = None
    payload_json: str | None = None
    created_at: datetime | str | None = None
    tool_call: ToolCallRecord | None = None
    tool_result: ToolResultRecord | None = None
