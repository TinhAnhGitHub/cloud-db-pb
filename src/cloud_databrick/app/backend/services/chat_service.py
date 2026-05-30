"""Chat service — SSE streaming to MLflow Agent Serving Endpoint."""

import asyncio
import json
import uuid
from datetime import datetime, timezone
from loguru import logger
from typing import Any, AsyncGenerator, Literal

from databricks.sdk import WorkspaceClient
from mlflow.deployments import get_deploy_client

from ..core.config import settings
from ..core.constant import IMAGE_VOLUME_TABLE_NAME
from ..core.utils import format_sse
from ..models import (
    ChatDeleteResponse,
    ChatEventResponse,
    ChatSessionDetail,
    ChatSessionSummary,
    ChatThreadMessage,
    ChatThreadPart,
    ChatThreadResponse,
    TextPart,
    ToolCallPart,
    ToolCallRecord,
    ToolResultRecord,
)
from ..repositories.chathistory_repo import ChatHistoryRepository
from .turn_recorder import TurnRecorder
from .volume_image_service import VolumeImageService


class ChatService:
    """Handle chat message streaming to ResponsesAgent endpoint."""

    def __init__(
        self,
        history_repo: ChatHistoryRepository | None = None,
        workspace_client: WorkspaceClient | None = None,
    ):
        logger.info("Initializing ChatService")
        self.endpoint_name = settings.agent_endpoint_name
        logger.debug(f"ChatService endpoint: {self.endpoint_name}")
        self._deploy_client = None
        self.history_repo = history_repo
        self._wc = workspace_client
        self._image_svc: VolumeImageService | None = None
        if workspace_client is not None:
            self._image_svc = VolumeImageService(
                workspace_client=workspace_client,
                catalog=settings.uc_catalog,
                schema=settings.uc_schema,
                volume=IMAGE_VOLUME_TABLE_NAME,
            )
        logger.info("ChatService initialized successfully")

    def _get_deploy_client(self) -> Any:
        """Lazy-load MLflow deployment client."""
        logger.debug("Getting MLflow deployment client")
        if self._deploy_client is None:
            logger.info("Creating new MLflow deploy client for Databricks")
            self._deploy_client = get_deploy_client("databricks")
            logger.debug("MLflow deploy client created")
        return self._deploy_client

    def _require_history_repo(self) -> ChatHistoryRepository:
        if self.history_repo is None:
            raise RuntimeError("Chat history repository is not configured")
        return self.history_repo

    def resolve_image_paths(self, image_paths: list[str]) -> list[dict[str, Any]]:
        """Public facade for VolumeImageService.resolve_image_paths.

        Returns an empty list if image service is not configured.
        """
        if self._image_svc is None:
            return []
        return self._image_svc.resolve_image_paths(image_paths)

    def build_agent_request(
        self,
        message: str,
        file_ids: list[str],
        delta_table_paths: list[str],
        history: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        logger.info(f"=== build_agent_request: file_ids={file_ids} ===")
        logger.debug(f"Message: {message[:100]}{'...' if len(message) > 100 else ''}")
        logger.debug(f"Delta tables: {delta_table_paths}")
        logger.debug(f"History length: {len(history) if history else 0}")

        messages = []

        for i, msg in enumerate(history or []):
            role = msg.get("role", "user")
            content = msg.get("content", "")
            messages.append(
                {
                    "role": role,
                    "content": content,
                }
            )
            logger.debug(f"History #{i}: role={role}, content_len={len(content)}")

        messages.append({"role": "user", "content": message})
        logger.debug(f"Added user message: {len(message)} chars")

        selected_tables = [{"uc_table": path} for path in delta_table_paths]
        request_payload = {
            "input": messages,
            "custom_inputs": {"selected_tables": selected_tables},
        }
        logger.info(
            f"Agent request built: {len(messages)} messages, {len(selected_tables)} tables"
        )
        logger.debug(f"Full request payload: {request_payload}")
        return request_payload

    def build_agent_request_from_session(
        self,
        session_id: str,
        delta_table_paths: list[str],
        user_id: str | None = None,
    ) -> dict[str, Any]:
        """Build agent request from persisted session events instead of browser-supplied history.

        Reconstructs the full conversation including tool calls and tool results
        so the agent has complete context from previous turns.

        The DB query (get_thread_event_with_tools) LEFT JOINs tool_calls and
        tool_results, so each TOOL_CALL event row already carries both the
        call metadata (tool_name, input_json) and the result (output_json).
        TOOL_RESULT event rows are secondary references and are skipped here
        (same as in get_thread).
        """
        repo = self._require_history_repo()
        rows = repo.get_thread_event_with_tools(session_id)
        input_items: list[dict[str, Any]] = []

        for row in rows:
            etype = row.get("event_type", "")

            if etype == "USER_MESSAGE":
                input_items.append(
                    {
                        "role": "user",
                        "content": row.get("content_text", ""),
                    }
                )

            elif etype == "ASSISTANT_MESSAGE":
                text = row.get("content_text", "")
                if text:
                    input_items.append(
                        {
                            "role": "assistant",
                            "content": text,
                        }
                    )

            elif etype == "TOOL_CALL":
                call_id = row.get("tool_call_id") or f"tc_{len(input_items)}"
                tool_name = row.get("tool_name", "")
                args_str = row.get("input_json") or "{}"
                output_str = row.get("output_json") or ""

                input_items.append(
                    {
                        "type": "function_call",
                        "id": f"fc_{call_id}",
                        "call_id": call_id,
                        "name": tool_name,
                        "arguments": args_str,
                    }
                )

                if output_str:
                    input_items.append(
                        {
                            "type": "function_call_output",
                            "call_id": call_id,
                            "output": output_str,
                        }
                    )

            elif etype == "TOOL_RESULT":
                pass

        selected_tables = [{"uc_table": path} for path in delta_table_paths]
        custom_inputs: dict[str, Any] = {"selected_tables": selected_tables}
        if user_id:
            custom_inputs["user_id"] = user_id
        custom_inputs["conversation_id"] = session_id
        return {
            "input": input_items,
            "custom_inputs": custom_inputs,
        }

    async def generate_sse(
        self,
        agent_input: dict[str, Any],
    ) -> AsyncGenerator[str, None]:
        """
        Stream SSE events from ResponsesAgent endpoint.
        """

        logger.info(f"=== generate_sse: endpoint={self.endpoint_name} ===")

        client = self._get_deploy_client()
        message_id = str(uuid.uuid4())

        loop = asyncio.get_running_loop()

        def safe_next(iterator):
            try:
                return next(iterator)
            except StopIteration:
                return None

        try:
            yield format_sse(
                "message_start",
                {"id": message_id, "role": "assistant"},
            )

            yield format_sse(
                "content_start",
                {"type": "text"},
            )

            logger.info("Starting predict_stream call")

            stream = await loop.run_in_executor(
                None,
                lambda: client.predict_stream(
                    endpoint=self.endpoint_name,
                    inputs=agent_input,
                ),
            )

            logger.debug("predict_stream initiated")

            event_count = 0
            text_chunks = 0
            tool_calls = 0
            streamed_text_by_item: dict[str, str] = {}

            while True:
                event = await loop.run_in_executor(
                    None,
                    safe_next,
                    stream,
                )

                if event is None:
                    logger.info("Stream exhausted")
                    break

                event_count += 1

                event_type = event.get("type", "")
                item = event.get("item", {})

                logger.debug(f"Agent event #{event_count}: type={event_type}")

                if event_type == "response.output_item.added":
                    item_type = item.get("type", "")

                    if item_type == "function_call":
                        yield format_sse(
                            "tool_call_start",
                            {
                                "name": item.get("name", ""),
                                "call_id": item.get("call_id", ""),
                            },
                        )

                elif event_type == "response.output_item.delta":
                    text = self._extract_text_delta(item)

                    if text:
                        item_key = str(item.get("id") or "")
                        full_text, emit_text = self._merge_stream_text(
                            streamed_text_by_item.get(item_key, ""),
                            text,
                        )
                        streamed_text_by_item[item_key] = full_text

                        if emit_text:
                            text_chunks += 1

                            yield format_sse(
                                "content_delta",
                                {"text": emit_text},
                            )

                elif event_type == "response.output_item.done":
                    item_type = item.get("type", "")

                    if item_type == "message":
                        text = self._extract_text_from_message(item)

                        if text:
                            item_key = str(item.get("id") or "")
                            full_text, emit_text = self._merge_stream_text(
                                streamed_text_by_item.get(item_key, ""),
                                text,
                            )
                            streamed_text_by_item.pop(item_key, None)

                            if emit_text:
                                text_chunks += 1

                                yield format_sse(
                                    "content_delta",
                                    {"text": emit_text},
                                )

                    elif item_type == "function_call":
                        tool_calls += 1

                        yield format_sse(
                            "tool_call_start",
                            {
                                "name": item.get("name", ""),
                                "call_id": item.get("call_id", ""),
                            },
                        )

                        yield format_sse(
                            "tool_call",
                            {
                                "name": item.get("name", ""),
                                "call_id": item.get("call_id", ""),
                                "arguments": item.get("arguments", "{}"),
                            },
                        )

                    elif item_type == "function_call_output":
                        yield format_sse(
                            "tool_result",
                            {
                                "call_id": item.get("call_id", ""),
                                "output": item.get("output", ""),
                            },
                        )

            yield format_sse("content_stop", {})
            yield format_sse("message_stop", {})

            logger.info(
                f"=== generate_sse complete: "
                f"{event_count} events, "
                f"{text_chunks} text chunks, "
                f"{tool_calls} tool calls ==="
            )

        except Exception as e:
            logger.exception("Chat SSE error")

            yield format_sse(
                "error",
                {"message": str(e)},
            )

    async def _generate_sse_with_recorder(
        self,
        agent_input: dict[str, Any],
        recorder: TurnRecorder,
    ) -> AsyncGenerator[str, None]:
        """Same as generate_sse but persists tool calls and results via TurnRecorder."""

        logger.info(
            f"=== _generate_sse_with_recorder: endpoint={self.endpoint_name} ==="
        )

        client = self._get_deploy_client()
        message_id = str(uuid.uuid4())

        loop = asyncio.get_running_loop()

        def safe_next(iterator):
            try:
                return next(iterator)
            except StopIteration:
                return None

        try:
            yield format_sse(
                "message_start",
                {"id": message_id, "role": "assistant"},
            )

            yield format_sse(
                "content_start",
                {"type": "text"},
            )

            logger.info("Starting predict_stream call")

            stream = await loop.run_in_executor(
                None,
                lambda: client.predict_stream(  # type:ignore
                    endpoint=self.endpoint_name,
                    inputs=agent_input,
                ),
            )

            logger.debug("predict_stream initiated")

            event_count = 0
            text_chunks = 0
            tool_calls = 0
            streamed_text_by_item: dict[str, str] = {}

            while True:
                event = await loop.run_in_executor(
                    None,
                    safe_next,
                    stream,
                )

                if event is None:
                    logger.info("Stream exhausted")
                    break

                event_count += 1

                event_type = event.get("type", "")
                item = event.get("item", {})

                logger.debug(f"Agent event #{event_count}: type={event_type}")

                if event_type == "response.output_item.added":
                    item_type = item.get("type", "")

                    if item_type == "function_call":
                        call_id = item.get("call_id", "")
                        tool_name = item.get("name", "")

                        yield format_sse(
                            "tool_call_start",
                            {"name": tool_name, "call_id": call_id},
                        )

                elif event_type == "response.output_item.delta":
                    text = self._extract_text_delta(item)

                    if text:
                        item_key = str(item.get("id") or "")
                        full_text, emit_text = self._merge_stream_text(
                            streamed_text_by_item.get(item_key, ""),
                            text,
                        )
                        streamed_text_by_item[item_key] = full_text

                        if emit_text:
                            text_chunks += 1

                            yield format_sse(
                                "content_delta",
                                {"text": emit_text},
                            )

                elif event_type == "response.output_item.done":
                    item_type = item.get("type", "")

                    if item_type == "message":
                        text = self._extract_text_from_message(item)

                        if text:
                            item_key = str(item.get("id") or "")
                            full_text, emit_text = self._merge_stream_text(
                                streamed_text_by_item.get(item_key, ""),
                                text,
                            )
                            streamed_text_by_item.pop(item_key, None)
                            recorder.record_assistant_message(full_text)

                            if emit_text:
                                text_chunks += 1

                                yield format_sse(
                                    "content_delta",
                                    {"text": emit_text},
                                )

                    elif item_type == "function_call":
                        tool_calls += 1
                        call_id = item.get("call_id", "")
                        tool_name = item.get("name", "")
                        args = item.get("arguments", "{}")

                        recorder.record_tool_call_start(call_id, tool_name, args)

                        yield format_sse(
                            "tool_call_start",
                            {"name": tool_name, "call_id": call_id},
                        )
                        yield format_sse(
                            "tool_call",
                            {
                                "name": tool_name,
                                "call_id": call_id,
                                "arguments": args,
                            },
                        )

                    elif item_type == "function_call_output":
                        call_id = item.get("call_id", "")
                        output = item.get("output", "")

                        recorder.record_tool_result(call_id, output)

                        resolved_output = self._resolve_image_paths_in_output(output)

                        yield format_sse(
                            "tool_result",
                            {"call_id": call_id, "output": resolved_output},
                        )

            recorder.finalize_assistant_message()

            yield format_sse("content_stop", {})
            yield format_sse("message_stop", {})

            logger.info(
                f"=== _generate_sse_with_recorder complete: "
                f"{event_count} events, "
                f"{text_chunks} text chunks, "
                f"{tool_calls} tool calls ==="
            )

        except Exception as e:
            logger.exception("Chat SSE error")
            try:
                recorder.finalize_error(str(e))
            except Exception as inner:
                logger.error(f"Failed to persist error event: {inner}")

            yield format_sse(
                "error",
                {"message": str(e)},
            )

    @staticmethod
    def _merge_stream_text(current_text: str, incoming_text: str) -> tuple[str, str]:
        if not incoming_text:
            return current_text, ""

        if not current_text:
            return incoming_text, incoming_text

        if incoming_text.startswith(current_text):
            return incoming_text, incoming_text[len(current_text) :]

        if current_text.endswith(incoming_text):
            return current_text, ""

        max_overlap = min(len(current_text), len(incoming_text))
        for overlap in range(max_overlap, 0, -1):
            if current_text.endswith(incoming_text[:overlap]):
                return current_text + incoming_text[overlap:], incoming_text[overlap:]

        return current_text + incoming_text, incoming_text

    def _extract_text_delta(self, item: dict[str, Any]) -> str:
        """Extract text content from delta item."""
        logger.debug("Extracting text delta from item")
        content = item.get("content", [])
        if isinstance(content, list):
            for i, chunk in enumerate(content):
                if isinstance(chunk, dict) and chunk.get("type") == "text":
                    text = chunk.get("text", "")
                    logger.debug(
                        f"Found text in chunk #{i}: {text[:50]}{'...' if len(text) > 50 else ''}"
                    )
                    return text
        text = item.get("text", "")
        if text:
            logger.debug(
                f"Using fallback text field: {text[:50]}{'...' if len(text) > 50 else ''}"
            )
        return text

    def _extract_text_from_message(self, item: dict[str, Any]) -> str:
        """Extract text content from completed message item."""
        logger.debug("Extracting text from message item")
        content = item.get("content", [])
        if isinstance(content, list):
            for i, chunk in enumerate(content):
                if isinstance(chunk, dict) and chunk.get("type") in (
                    "text",
                    "output_text",
                ):
                    text = chunk.get("text", "")
                    logger.debug(f"Found text in chunk #{i}: {len(text)} chars")
                    return text
        text = item.get("text", "")
        if text:
            logger.debug(f"Using fallback text field: {len(text)} chars")
        return text

    async def chat_message(
        self,
        message: str,
        file_ids: list[str],
        delta_table_paths: list[str],
        history: list[dict[str, Any]] | None = None,
    ) -> AsyncGenerator[str, None]:
        logger.info(f"=== chat_message: file_ids={file_ids} ===")
        logger.debug(
            f"Message length: {len(message)}, history: {len(history) if history else 0} items"
        )

        agent_input = self.build_agent_request(
            message=message,
            file_ids=file_ids,
            delta_table_paths=delta_table_paths,
            history=history or [],
        )
        logger.debug("Agent request built, starting SSE stream")
        return self.generate_sse(agent_input)

    def create_session(
        self,
        user_id: str,
        title: str = "",
        file_ids: list[str] | None = None,
        table_paths: list[str] | None = None,
    ) -> ChatSessionSummary:
        session_id = str(uuid.uuid4())
        repo = self._require_history_repo()
        repo.create_session(
            session_id=session_id,
            user_id=user_id,
            title=title,
            file_ids=file_ids,
            table_paths=table_paths,
            model_provider="databricks",
            model_name=self.endpoint_name,
        )
        return ChatSessionSummary(
            session_id=session_id,
            title=title,
            status="active",
            updated_at=datetime.now(timezone.utc).isoformat(),
        )

    def list_sessions(
        self, user_id: str, limit: int = 50, offset: int = 0
    ) -> list[ChatSessionSummary]:
        repo = self._require_history_repo()
        rows = repo.list_sessions(user_id, limit, offset)
        return [
            ChatSessionSummary(
                session_id=r["session_id"],
                title=r.get("title", ""),
                status=r.get("status", "active"),
                last_message_preview=r.get("last_message_preview"),
                updated_at=r.get("updated_at"),
            )
            for r in rows
        ]

    def get_session(self, session_id: str, user_id: str) -> ChatSessionDetail | None:
        repo = self._require_history_repo()
        row = repo.get_session(session_id, user_id)
        if not row:
            return None
        return ChatSessionDetail(**row)

    def delete_session(
        self, session_id: str, user_id: str
    ) -> ChatDeleteResponse | None:
        repo = self._require_history_repo()
        row = repo.get_session(session_id, user_id)
        if not row:
            return None

        repo.delete_session(session_id, user_id)

        if self._image_svc is not None:
            try:
                self._image_svc.delete_session_images(user_id, session_id)
            except Exception:
                logger.debug(
                    f"Failed to clean up volume images for session {session_id}"
                )

        return ChatDeleteResponse(session_id=session_id, deleted=True)

    def get_thread(self, session_id: str, user_id: str) -> ChatThreadResponse | None:
        repo = self._require_history_repo()
        session_row = repo.get_session(session_id, user_id)
        if not session_row:
            return None

        session = ChatSessionDetail(**session_row)
        rows = repo.get_thread_event_with_tools(session_id)

        messages = []
        current_parts: list[ChatThreadPart] = []
        current_role: Literal["user", "assistant", "system"] | None = None
        current_msg_id: str | None = None
        current_created_at: Any = None

        for row in rows:
            etype = row.get("event_type", "")

            if etype == "USER_MESSAGE":
                self._flush_message(
                    messages,
                    current_role,
                    current_msg_id,
                    current_created_at,
                    current_parts,
                )
                current_role = "user"
                current_msg_id = row.get("event_id", "")
                current_created_at = row.get("created_at")
                current_parts = [TextPart(text=row.get("content_text", ""))]

            elif etype == "ASSISTANT_MESSAGE":
                self._flush_message(
                    messages,
                    current_role,
                    current_msg_id,
                    current_created_at,
                    current_parts,
                )
                current_role = "assistant"
                current_msg_id = row.get("event_id", "")
                current_created_at = row.get("created_at")
                current_parts = []
                text = row.get("content_text", "")
                if text:
                    current_parts.append(TextPart(text=text))

            elif etype == "TOOL_CALL":
                if current_role != "assistant":
                    self._flush_message(
                        messages,
                        current_role,
                        current_msg_id,
                        current_created_at,
                        current_parts,
                    )
                    current_role = "assistant"
                    current_msg_id = row.get("event_id", "")
                    current_created_at = row.get("created_at")
                    current_parts = []
                tc_id = row.get("tool_call_id")
                if tc_id:
                    current_parts.append(self._build_tool_call_part(row))

            elif etype == "TOOL_RESULT":
                continue

            elif etype in ("ERROR", "SYSTEM_MESSAGE"):
                self._flush_message(
                    messages,
                    current_role,
                    current_msg_id,
                    current_created_at,
                    current_parts,
                )
                current_role = "system"
                current_msg_id = row.get("event_id", "")
                current_created_at = row.get("created_at")
                current_parts = [TextPart(text=row.get("content_text", ""))]

        self._flush_message(
            messages, current_role, current_msg_id, current_created_at, current_parts
        )

        return ChatThreadResponse(session=session, messages=messages)

    def get_events(self, session_id: str, user_id: str) -> list[ChatEventResponse]:
        repo = self._require_history_repo()
        session_row = repo.get_session(session_id, user_id)
        if not session_row:
            return []

        rows = repo.get_thread_event_with_tools(session_id)
        results: list[ChatEventResponse] = []
        seen_event_ids: set[str] = set()

        for row in rows:
            eid = row.get("event_id", "")
            if eid in seen_event_ids:
                continue
            seen_event_ids.add(eid)

            tc = None
            if row.get("tool_call_id"):
                tc = ToolCallRecord(
                    tool_call_id=row["tool_call_id"],
                    tool_name=row.get("tool_name", ""),
                    input_json=row.get("input_json"),
                    status=row.get("tool_call_status", "unknown"),
                    started_at=row.get("tool_call_started_at"),
                    completed_at=row.get("tool_call_completed_at"),
                    duration_ms=row.get("duration_ms"),
                )

            tr = None
            if row.get("tool_result_id"):
                tr = ToolResultRecord(
                    tool_result_id=row["tool_result_id"],
                    tool_call_id=row.get("tool_call_id", ""),
                    output_json=row.get("output_json"),
                    error_message=row.get("error_message"),
                    success=row.get("tool_result_success", False),
                    created_at=row.get("tool_result_created_at"),
                )

            results.append(
                ChatEventResponse(
                    event_id=eid,
                    session_id=row.get("session_id", session_id),
                    turn_id=row.get("turn_id", ""),
                    turn_event_index=row.get("turn_event_index", 0),
                    event_type=row.get("event_type", ""),
                    role=row.get("role"),
                    content_text=row.get("content_text"),
                    payload_json=row.get("payload_json"),
                    created_at=row.get("created_at"),
                    tool_call=tc,
                    tool_result=tr,
                )
            )

        return results

    async def session_chat_message(
        self,
        session_id: str,
        user_id: str,
        message: str,
        file_ids: list[str],
        delta_table_paths: list[str],
    ) -> tuple[AsyncGenerator[str, None], TurnRecorder]:
        logger.info(
            f"=== session_chat_message: session={session_id}, user={user_id} ==="
        )

        # Wait for any in-flight flush for this session to finish so the
        # context rebuild below reads fully committed state.
        from .flush_worker import flush_worker

        await flush_worker.await_session(session_id)

        repo = self._require_history_repo()
        recorder = TurnRecorder(session_id, user_id, repo)

        payload = json.dumps(
            {
                "file_ids": file_ids,
                "table_paths": delta_table_paths,
            }
        )
        recorder.record_user_message(message, payload_json=payload)

        agent_input = self.build_agent_request_from_session(
            session_id=session_id,
            delta_table_paths=delta_table_paths,
            user_id=user_id,
        )

        return self._generate_sse_with_recorder(agent_input, recorder), recorder

    @staticmethod
    def _flush_message(
        messages: list[ChatThreadMessage],
        role: Literal["user", "assistant", "system"] | None,
        msg_id: str | None,
        created_at: Any,
        parts: list[ChatThreadPart],
    ):
        if role and parts:
            messages.append(
                ChatThreadMessage(
                    message_id=msg_id or "",
                    role=role,
                    created_at=created_at,
                    parts=parts,
                )
            )

    def _build_tool_call_part(self, row: dict[str, Any]) -> ToolCallPart:
        args: dict[str, Any] = {}
        raw_args = row.get("input_json")
        if raw_args:
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            except (json.JSONDecodeError, TypeError):
                args = {"raw": raw_args}

        result: dict[str, Any] | str | None = None
        raw_result = row.get("output_json")
        if raw_result:
            try:
                result = (
                    json.loads(raw_result)
                    if isinstance(raw_result, str)
                    else raw_result
                )
            except (json.JSONDecodeError, TypeError):
                result = raw_result
            else:
                result = self._resolve_image_paths_in_parsed_result(result)

        return ToolCallPart(
            toolCallId=row.get("tool_call_id", ""),
            toolName=row.get("tool_name", ""),
            args=args,
            result=result,
        )

    def _resolve_image_paths_in_output(self, output: str) -> str:
        """If a tool-output JSON string contains ``image_paths``, resolve them
        to base64 ``images`` and return the updated JSON string."""
        if self._image_svc is None:
            return output
        return self._image_svc.resolve_tool_output(output)

    def _resolve_image_paths_in_parsed_result(self, result: Any) -> Any:
        """Resolve ``image_paths`` in a parsed tool-result dict to base64 ``images``."""
        if not isinstance(result, dict) or "image_paths" not in result:
            return result
        if self._image_svc is None:
            return result
        image_paths = result.pop("image_paths")
        if isinstance(image_paths, list) and image_paths:
            result["images"] = self._image_svc.resolve_image_paths(image_paths)
        return result
