"""Chat history repo - persist sessions, events, tool calls, tool results"""

import datetime
from typing import Any, cast

from loguru import logger

from ..core.constant import (
    CHAT_EVENTS_TABLE,
    CHAT_SESSIONS_TABLE,
    TOOL_CALLS_TABLE,
    TOOL_RESULTS_TABLE,
)

from ..repositories.dbsql_repo import DBSQLRepository


class ChatHistoryRepository:
    def __init__(self, dbsql_repo: DBSQLRepository):
        self.dbsql_repo = dbsql_repo

    @staticmethod
    def _sql_quote(value: str) -> str:
        return "'" + value.replace("'", "''") + "'"

    @classmethod
    def _sql_array(cls, values: list[str] | None) -> str:
        if not values:
            return "array()"
        return "array(" + ", ".join(cls._sql_quote(value) for value in values) + ")"

    def _sessions(self) -> str:
        return (
            f"{self.dbsql_repo.catalog}.{self.dbsql_repo.schema}.{CHAT_SESSIONS_TABLE}"
        )

    def _events(self) -> str:
        return f"{self.dbsql_repo.catalog}.{self.dbsql_repo.schema}.{CHAT_EVENTS_TABLE}"

    def _tool_calls(self) -> str:
        return f"{self.dbsql_repo.catalog}.{self.dbsql_repo.schema}.{TOOL_CALLS_TABLE}"

    def _tool_results(self) -> str:
        return (
            f"{self.dbsql_repo.catalog}.{self.dbsql_repo.schema}.{TOOL_RESULTS_TABLE}"
        )

    def create_session(
        self,
        session_id: str,
        user_id: str,
        title: str = "",
        file_ids: list[str] | None = None,
        table_paths: list[str] | None = None,
        model_provider: str | None = None,
        model_name: str | None = None,
    ) -> bool:
        logger.info(f"Creating chat session {session_id} for user {user_id}")

        now = datetime.datetime.now(datetime.UTC).isoformat()
        file_ids_sql = self._sql_array(file_ids)
        table_paths_sql = self._sql_array(table_paths)

        sql_command = f"""

        INSERT INTO {self._sessions()}
            (
                session_id, user_id, title, status, model_provider, model_name,
                selected_file_ids, selected_table_paths, created_at, updated_at
            )
        VALUES
            (
                :sid, :uid, :title, 'active', :mp, :mn, {file_ids_sql}, {table_paths_sql}, :now, :now
            )
        """

        params = {
            "sid": session_id,
            "uid": user_id,
            "title": title,
            "mp": model_provider or "",
            "mn": model_name or "",
            "now": now,
        }

        self.dbsql_repo.execute(sql_command, params)
        return True

    def get_session(self, session_id: str, user_id: str) -> dict[str, Any] | None:
        sql_command = f"""
        SELECT * FROM {self._sessions()}
        WHERE session_id = :sid AND user_id = :uid
        """
        params = {"sid": session_id, "uid": user_id}
        result = self.dbsql_repo.execute(sql_command, params)
        if result and len(result) > 0:
            return cast(dict[str, Any], result[0])
        return None

    def delete_session(self, session_id: str, user_id: str) -> bool:
        params = {"sid": session_id, "uid": user_id}

        self.dbsql_repo.execute(
            f"""
            DELETE FROM {self._tool_results()}
            WHERE tool_call_id IN (
                SELECT tool_call_id FROM {self._tool_calls()}
                WHERE event_id IN (
                    SELECT event_id FROM {self._events()} WHERE session_id = :sid
                )
            )
            """,
            params,
        )

        self.dbsql_repo.execute(
            f"""
            DELETE FROM {self._tool_calls()}
            WHERE event_id IN (
                SELECT event_id FROM {self._events()} WHERE session_id = :sid
            )
            """,
            params,
        )

        self.dbsql_repo.execute(
            f"DELETE FROM {self._events()} WHERE session_id = :sid",
            params,
        )

        self.dbsql_repo.execute(
            f"DELETE FROM {self._sessions()} WHERE session_id = :sid AND user_id = :uid",
            params,
        )
        return True

    def list_sessions(
        self, user_id: str, limit: int = 20, offset: int = 0
    ) -> list[dict[str, Any]]:
        if not isinstance(limit, int) or limit < 1:
            raise ValueError(f"limit must be a positive integer, got {limit!r}")
        if not isinstance(offset, int) or offset < 0:
            raise ValueError(f"offset must be a non-negative integer, got {offset!r}")

        sql_command = f"""
        SELECT * FROM {self._sessions()}
        WHERE user_id = :uid
        ORDER BY updated_at DESC
        LIMIT {limit} OFFSET {offset}
        """
        params = {"uid": user_id}
        result = self.dbsql_repo.execute(sql_command, params)
        return [cast(dict[str, Any], row) for row in result] if result else []

    def update_session(self, session_id: str, **updates: Any) -> bool:

        clauses = [f"{k} = :_{k}" for k in updates]
        params = {f"_{k}": v for k, v in updates.items()}
        params["_sid"] = session_id
        self.dbsql_repo.execute(
            f"UPDATE {self._sessions()} SET {', '.join(clauses)} WHERE session_id = :_sid",
            params,
        )
        return True

    def append_event(
        self,
        event_id: str,
        session_id: str,
        user_id: str,
        turn_id: str,
        turn_event_index: int,
        event_type: str,
        role: str | None = None,
        content_text: str | None = None,
        payload_json: str | None = None,
    ) -> bool:

        now = datetime.datetime.now()
        sql_command = f"""
        INSERT INTO {self._events()}
            (
                event_id, session_id, user_id, turn_id, turn_event_index, event_type,
                role, content_text, payload_json, created_at, created_date
            )
        VALUES
            (
                :eid, :sid, :uid, :tid, :teidx, :etype,
                :role, :ctext, :pjson, :now, :cd
            )
        """
        params = {
            "eid": event_id,
            "sid": session_id,
            "uid": user_id,
            "tid": turn_id,
            "teidx": turn_event_index,
            "etype": event_type,
            "role": role or "",
            "ctext": content_text or "",
            "pjson": payload_json or "",
            "now": now.isoformat(),
            "cd": now.date().isoformat(),
        }

        self.dbsql_repo.execute(sql_command, params)
        return True

    def get_events(self, session_id: str) -> list[dict[str, Any]]:
        sql_command = f"""
        SELECT * FROM {self._events()}
        WHERE session_id = :sid
        ORDER BY created_at ASC, turn_id ASC, turn_event_index ASC
        """
        params = {"sid": session_id}
        result = self.dbsql_repo.execute(sql_command, params)
        return [cast(dict[str, Any], row) for row in result] if result else []

    def batch_append_events(self, events: list[dict[str, Any]]) -> bool:
        """Insert multiple events in a single multi-row INSERT statement."""
        if not events:
            return True

        now = datetime.datetime.now()
        rows: list[str] = []
        for ev in events:
            vals = ", ".join(
                [
                    self._sql_quote(ev["event_id"]),
                    self._sql_quote(ev["session_id"]),
                    self._sql_quote(ev["user_id"]),
                    self._sql_quote(ev["turn_id"]),
                    str(ev["turn_event_index"]),
                    self._sql_quote(ev["event_type"]),
                    self._sql_quote(ev.get("role") or ""),
                    self._sql_quote(ev.get("content_text") or ""),
                    self._sql_quote(ev.get("payload_json") or ""),
                    self._sql_quote(now.isoformat()),
                    self._sql_quote(now.date().isoformat()),
                ]
            )
            rows.append(f"({vals})")

        sql_command = f"""
        INSERT INTO {self._events()}
            (event_id, session_id, user_id, turn_id, turn_event_index, event_type,
             role, content_text, payload_json, created_at, created_date)
        VALUES
            {", ".join(rows)}
        """
        self.dbsql_repo.execute(sql_command)
        return True

    def batch_upsert_tool_calls(self, tool_calls: list[dict[str, Any]]) -> bool:
        """MERGE multiple tool calls in a single statement using inline source."""
        if not tool_calls:
            return True

        now = datetime.datetime.now().isoformat()

        def sql_str_or_null(item: str | None) -> str:
            return self._sql_quote(item) if item is not None else "NULL"

        def sql_int_or_null(item: int | None) -> str:
            return str(item) if item is not None else "NULL"

        source_rows: list[str] = []
        for tc in tool_calls:
            started = tc.get("started_at") or now
            row = (
                f"SELECT {self._sql_quote(tc['tool_call_id'])} AS tool_call_id, "
                f"{self._sql_quote(tc['event_id'])} AS event_id, "
                f"{self._sql_quote(tc['tool_name'])} AS tool_name, "
                f"{sql_str_or_null(tc.get('tool_version'))} AS tool_version, "
                f"{sql_str_or_null(tc.get('input_json'))} AS input_json, "
                f"{self._sql_quote(tc.get('status', 'pending'))} AS status, "
                f"{self._sql_quote(started)} AS started_at, "
                f"{sql_str_or_null(tc.get('completed_at'))} AS completed_at, "
                f"{sql_int_or_null(tc.get('duration_ms'))} AS duration_ms"
            )
            source_rows.append(row)

        source_sql = " UNION ALL ".join(source_rows)

        sql_command = f"""
        MERGE INTO {self._tool_calls()} AS t
        USING ({source_sql}) AS s
        ON t.tool_call_id = s.tool_call_id
        WHEN MATCHED THEN UPDATE SET
            t.status = s.status,
            t.input_json = COALESCE(s.input_json, t.input_json),
            t.completed_at = COALESCE(s.completed_at, t.completed_at),
            t.duration_ms = COALESCE(s.duration_ms, t.duration_ms)
        WHEN NOT MATCHED THEN INSERT
            (tool_call_id, event_id, tool_name, tool_version, input_json,
             status, started_at, completed_at, duration_ms)
        VALUES
            (s.tool_call_id, s.event_id, s.tool_name, s.tool_version, s.input_json,
             s.status, s.started_at, s.completed_at, s.duration_ms)
        """
        self.dbsql_repo.execute(sql_command)
        return True

    def batch_append_tool_results(self, tool_results: list[dict[str, Any]]) -> bool:
        """Insert multiple tool results in a single multi-row INSERT."""
        if not tool_results:
            return True

        now = datetime.datetime.now().isoformat()
        rows: list[str] = []
        for tr in tool_results:
            vals = ", ".join(
                [
                    self._sql_quote(tr["tool_result_id"]),
                    self._sql_quote(tr["tool_call_id"]),
                    self._sql_quote(tr.get("output_json") or ""),
                    self._sql_quote(tr.get("error_message") or ""),
                    str(tr.get("success", True)).lower(),
                    self._sql_quote(now),
                ]
            )
            rows.append(f"({vals})")

        sql_command = f"""
        INSERT INTO {self._tool_results()}
            (tool_result_id, tool_call_id, output_json, error_message, success, created_at)
        VALUES
            {", ".join(rows)}
        """
        self.dbsql_repo.execute(sql_command)
        return True

    def upsert_tool_call(
        self,
        tool_call_id: str,
        event_id: str,
        tool_name: str,
        tool_version: str | None = None,
        input_json: str | None = None,
        status: str = "pending",
        started_at: str | None = None,
        completed_at: str | None = None,
        duration_ms: int | None = None,
    ) -> bool:

        now = datetime.datetime.now().isoformat()

        def sql_str_or_null(item: str | None) -> str:
            return self._sql_quote(item) if item is not None else "NULL"

        def sql_int_or_null(item: int | None) -> str:
            return str(item) if item is not None else "NULL"

        started = started_at or now

        sql_command = f"""
        MERGE INTO {self._tool_calls()} AS t
        USING (SELECT {self._sql_quote(tool_call_id)} AS tc_id) AS s
        ON t.tool_call_id = s.tc_id
        WHEN MATCHED THEN UPDATE SET
            t.status = {self._sql_quote(status)},
            t.input_json = COALESCE({sql_str_or_null(input_json)}, t.input_json),
            t.completed_at = COALESCE({sql_str_or_null(completed_at)}, t.completed_at),
            t.duration_ms = COALESCE({sql_int_or_null(duration_ms)}, t.duration_ms)
        WHEN NOT MATCHED THEN INSERT
            (
                tool_call_id, event_id, tool_name, tool_version, input_json, status, started_at, completed_at, duration_ms
            )
        VALUES
            (
                {self._sql_quote(tool_call_id)}, {self._sql_quote(event_id)}, {self._sql_quote(tool_name)}, {sql_str_or_null(tool_version)}, {sql_str_or_null(input_json)}, {self._sql_quote(status)}, {self._sql_quote(started)}, {sql_str_or_null(completed_at)}, {sql_int_or_null(duration_ms)}
            )
        """
        self.dbsql_repo.execute(sql_command)
        return True

    def append_tool_result(
        self,
        tool_result_id: str,
        tool_call_id: str,
        output_json: str | None = None,
        error_message: str | None = None,
        success: bool = True,
    ) -> bool:

        now = datetime.datetime.now().isoformat()

        sql_command = f"""
        INSERT INTO {self._tool_results()}
            (
                tool_result_id, tool_call_id, output_json, error_message, success, created_at
            )
        VALUES
            (
                :trid, :tcid, :ojson, :emsg, :succ, :now
            )
        """
        params = {
            "trid": tool_result_id,
            "tcid": tool_call_id,
            "ojson": output_json or "",
            "emsg": error_message or "",
            "succ": success,
            "now": now,
        }

        self.dbsql_repo.execute(sql_command, params)
        return True

    def get_thread_event_with_tools(self, session_id: str) -> list[dict[str, Any]]:
        sql_command = f"""
        SELECT e.*, tc.tool_call_id, tc.tool_name, tc.tool_version, tc.input_json, tc.status AS tool_call_status, tc.started_at AS tool_call_started_at, tc.completed_at AS tool_call_completed_at, tc.duration_ms,
               tr.tool_result_id, tr.output_json, tr.error_message, tr.success AS tool_result_success, tr.created_at AS tool_result_created_at
        FROM {self._events()} e
        LEFT JOIN {self._tool_calls()} tc ON e.event_id = tc.event_id
        LEFT JOIN {self._tool_results()} tr ON tc.tool_call_id = tr.tool_call_id
        WHERE e.session_id = :sid
        ORDER BY e.created_at ASC, e.turn_id ASC, e.turn_event_index ASC
        """
        params = {"sid": session_id}
        result = self.dbsql_repo.execute(sql_command, params)
        return [cast(dict[str, Any], row) for row in result] if result else []
