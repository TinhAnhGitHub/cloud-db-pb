"""TurnRecorder — accumulates streamed state, then flushes to DB in one batch."""

import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from loguru import logger

from ..repositories.chathistory_repo import ChatHistoryRepository

_DELTA_CONCURRENT_RETRY_ATTEMPTS = 3
_DELTA_CONCURRENT_RETRY_DELAY_S = 0.5


class TurnRecorder:
    """Records events during SSE streaming, persists on finalize.

    Only ``record_user_message`` writes immediately — it happens before
    streaming starts and must survive even if the stream crashes.
    Everything else buffers in-memory and flushes through repository calls in
    ``finalize_assistant_message()`` or ``finalize_error()``.
    """

    def __init__(
        self, session_id: str, user_id: str, history_repo: ChatHistoryRepository
    ):
        self.session_id = session_id
        self.user_id = user_id
        self.repo = history_repo
        self.turn_id = str(uuid.uuid4())
        self.event_index = 0
        self._last_message_preview = ""
        self._flush_prepared = False
        self._flushed = False

        self._buf_events: list[dict[str, Any]] = []
        self._buf_tool_calls: list[dict[str, Any]] = []
        self._buf_tool_results: list[dict[str, Any]] = []

    def record_user_message(
        self, content_text: str, payload_json: str | None = None
    ) -> str:
        event_id = str(uuid.uuid4())
        self.repo.append_event(
            event_id=event_id,
            session_id=self.session_id,
            user_id=self.user_id,
            turn_id=self.turn_id,
            turn_event_index=self.event_index,
            event_type="USER_MESSAGE",
            role="user",
            content_text=content_text,
            payload_json=payload_json,
        )
        self.event_index += 1
        return event_id

    def record_tool_call_start(
        self, call_id: str, tool_name: str, args: str = "{}"
    ) -> str:
        event_id = str(uuid.uuid4())
        self._buf_events.append(
            {
                "event_id": event_id,
                "event_type": "TOOL_CALL",
                "role": "tool",
                "content_text": None,
                "payload_json": json.dumps(
                    {
                        "tool_name": tool_name,
                        "arguments": args,
                        "call_id": call_id,
                    }
                ),
            }
        )
        self._buf_tool_calls.append(
            {
                "tool_call_id": call_id,
                "event_id": event_id,
                "tool_name": tool_name,
                "input_json": args,
                "status": "running",
            }
        )
        self.event_index += 1
        return event_id

    def record_tool_result(
        self, call_id: str, output: str, error: str | None = None
    ) -> str:
        success = error is None
        tool_result_id = str(uuid.uuid4())

        self._buf_events.append(
            {
                "event_id": tool_result_id,
                "event_type": "TOOL_RESULT",
                "role": "tool",
                "content_text": None,
                "payload_json": json.dumps(
                    {
                        "tool_call_id": call_id,
                        "success": success,
                        "output": output,
                    }
                ),
            }
        )
        self._buf_tool_results.append(
            {
                "tool_result_id": tool_result_id,
                "tool_call_id": call_id,
                "output_json": output,
                "error_message": error,
                "success": success,
            }
        )
        # Update the buffered tool call's status
        for tc in self._buf_tool_calls:
            if tc["tool_call_id"] == call_id:
                tc["status"] = "completed" if success else "failed"
                break
        self.event_index += 1
        return tool_result_id

    def record_assistant_message(self, text: str) -> str:
        if not text:
            return ""

        event_id = str(uuid.uuid4())
        self._buf_events.append(
            {
                "event_id": event_id,
                "event_type": "ASSISTANT_MESSAGE",
                "role": "assistant",
                "content_text": text,
                "payload_json": None,
            }
        )
        self.event_index += 1
        return event_id

    def finalize_assistant_message(self):
        self._last_message_preview = self._last_assistant_preview()
        self._flush_prepared = True

    def finalize_error(self, error_message: str):
        self._buf_events.append(
            {
                "event_id": str(uuid.uuid4()),
                "event_type": "ERROR",
                "role": "system",
                "content_text": error_message,
                "payload_json": None,
            }
        )
        self.event_index += 1
        self._last_message_preview = error_message[:200]
        self._flush_prepared = True

    def flush_pending(self):
        if self._flushed or not self._flush_prepared:
            return
        for attempt in range(1, _DELTA_CONCURRENT_RETRY_ATTEMPTS + 1):
            try:
                self._batch_flush(self._last_message_preview)
                self._flushed = True
                return
            except RuntimeError as exc:
                is_concurrent = (
                    "CONCURRENT_APPEND" in str(exc) or "concurrent" in str(exc).lower()
                )
                if not is_concurrent or attempt == _DELTA_CONCURRENT_RETRY_ATTEMPTS:
                    raise
                wait = _DELTA_CONCURRENT_RETRY_DELAY_S * (2 ** (attempt - 1))
                logger.warning(
                    f"Batch flush conflict (attempt {attempt}/{_DELTA_CONCURRENT_RETRY_ATTEMPTS}), "
                    f"retrying in {wait:.1f}s: {exc}"
                )
                time.sleep(wait)

    def _last_assistant_preview(self) -> str:
        for event in reversed(self._buf_events):
            if event.get("event_type") == "ASSISTANT_MESSAGE":
                return str(event.get("content_text") or "")[:200]
        return ""

    def _batch_flush(self, last_message_preview: str):
        """Flush buffered state via batch repository calls (single SQL per table)."""
        base = self.event_index - len(self._buf_events)
        now_str = datetime.now(timezone.utc).isoformat()

        # Build event dicts with session/turn context for batch insert
        event_rows = [
            {
                "event_id": ev["event_id"],
                "session_id": self.session_id,
                "user_id": self.user_id,
                "turn_id": self.turn_id,
                "turn_event_index": base + index,
                "event_type": ev["event_type"],
                "role": ev.get("role"),
                "content_text": ev.get("content_text"),
                "payload_json": ev.get("payload_json"),
            }
            for index, ev in enumerate(self._buf_events)
        ]
        self.repo.batch_append_events(event_rows)

        # Enrich tool calls with started_at for batch merge
        for tc in self._buf_tool_calls:
            tc.setdefault("started_at", now_str)
        self.repo.batch_upsert_tool_calls(self._buf_tool_calls)

        self.repo.batch_append_tool_results(self._buf_tool_results)

        self._update_session_with_retry(
            self.session_id,
            updated_at=now_str,
            last_message_preview=last_message_preview,
        )

    def _update_session_with_retry(self, session_id: str, **updates: Any) -> None:
        """Retry update_session on Delta concurrent append conflicts."""
        for attempt in range(1, _DELTA_CONCURRENT_RETRY_ATTEMPTS + 1):
            try:
                self.repo.update_session(session_id, **updates)
                return
            except RuntimeError as exc:
                is_concurrent = (
                    "CONCURRENT_APPEND" in str(exc) or "concurrent" in str(exc).lower()
                )
                if not is_concurrent or attempt == _DELTA_CONCURRENT_RETRY_ATTEMPTS:
                    raise
                wait = _DELTA_CONCURRENT_RETRY_DELAY_S * attempt
                logger.warning(
                    f"Delta concurrent append on update_session (attempt {attempt}), "
                    f"retrying in {wait:.1f}s: {exc}"
                )
                time.sleep(wait)
