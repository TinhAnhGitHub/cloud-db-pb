"""DBSQL Statement Execution repository for Delta table operations."""

import json
import re
from datetime import datetime, timezone
from loguru import logger
from typing import Any

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementExecutionAPI, StatementParameterListItem

from ..core.constant import UPLOAD_CSV_TABLE, USER_SETTINGS_TABLE

_VALID_UC_FQN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*){2}$")
_VALID_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_VALID_SORT_ORDER = frozenset({"asc", "desc", "ASC", "DESC"})


def _validate_uc_fqn(path: str) -> str:
    if not _VALID_UC_FQN.match(path):
        raise ValueError(f"Invalid UC table path: {path}")
    return path


def _validate_identifier(name: str) -> str:
    if not _VALID_IDENTIFIER.match(name):
        raise ValueError(f"Invalid SQL identifier: {name}")
    return name


def _validate_int(
    value: Any, name: str, min_val: int = 0, max_val: int | None = None
) -> int:
    if not isinstance(value, int):
        raise TypeError(f"{name} must be an integer, got {type(value).__name__}")
    if value < min_val:
        raise ValueError(f"{name} must be >= {min_val}, got {value}")
    if max_val is not None and value > max_val:
        raise ValueError(f"{name} must be <= {max_val}, got {value}")
    return value


class DBSQLRepository:
    """Execute SQL queries via Databricks Statement Execution API."""

    def __init__(
        self,
        workspace_client: WorkspaceClient,
        warehouse_id: str,
        catalog: str,
        schema: str,
    ):
        logger.info(
            f"Initializing DBSQLRepository: catalog={catalog}, schema={schema}, warehouse={warehouse_id}"
        )
        self.wc = workspace_client
        self.warehouse_id = warehouse_id
        self.catalog = catalog
        self.schema = schema
        self._api: StatementExecutionAPI = workspace_client.statement_execution
        logger.debug("DBSQLRepository initialized successfully")

    def _upload_table(self) -> str:
        """Return fully-qualified table name for uploaded CSV metadata."""
        table = f"{self.catalog}.{self.schema}.{UPLOAD_CSV_TABLE}"
        logger.debug(f"Upload table path: {table}")
        return table

    def _build_params(
        self, params: dict[str, Any] | None
    ) -> list[StatementParameterListItem] | None:
        """Convert dict params to StatementParameterListItem list."""
        if not params:
            logger.debug("No params to build")
            return None
        logger.debug(f"Building params from dict: {params}")
        param_list = [
            StatementParameterListItem(name=k, value=str(v)) for k, v in params.items()
        ]
        logger.debug(f"Built {len(param_list)} parameter items")
        return param_list

    def execute(
        self,
        query: str,
        params: dict[str, Any] | None = None,
        wait_timeout: str = "30s",
    ) -> list[dict[str, Any]]:
        """
        Execute a SQL query and return results.

        Works for both SELECT (returns rows) and DML (returns empty list).
        """
        logger.info(f"Executing SQL query (timeout={wait_timeout})")
        logger.debug(f"Query: {query[:200]}{'...' if len(query) > 200 else ''}")
        if params:
            logger.debug(f"Params: {params}")

        try:
            response = self._api.execute_statement(
                statement=query,
                warehouse_id=self.warehouse_id,
                catalog=self.catalog,
                schema=self.schema,
                parameters=self._build_params(params),
                wait_timeout=wait_timeout,
            )

            status_state = (
                response.status.state.value
                if response.status and response.status.state
                else "unknown"
            )
            logger.debug(f"Response status: {status_state}")

            if (
                response.status
                and response.status.state
                and response.status.state.value == "SUCCEEDED"
            ):
                result = self._parse_result(response.as_dict())
                logger.info(f"SQL executed successfully, returned {len(result)} rows")
                return result
            elif (
                response.status
                and response.status.state
                and response.status.state.value == "FAILED"
            ):
                error_msg = (
                    getattr(response.status.error, "message", None)
                    or str(response.status.error)
                    or "Unknown error"
                )
                logger.error(f"SQL execution FAILED: {error_msg}")
                logger.error(f"Failed query: {query}")
                raise RuntimeError(f"SQL execution failed: {error_msg}")
            elif (
                response.status
                and response.status.state
                and response.status.state.value == "CANCELED"
            ):
                logger.warning("SQL execution was CANCELED")
                raise RuntimeError("SQL execution was canceled")
            else:
                logger.warning(f"SQL status unexpected: {status_state}")
                return []

        except Exception as e:
            logger.error(f"DBSQL execute error: {e}")
            logger.error(f"Query that failed: {query}")
            raise

    def _parse_result(self, result_dict: dict) -> list[dict[str, Any]]:
        """Parse StatementExecution result into list of dicts.

        Handles ARRAY<STRING> columns by deserializing JSON strings.
        """
        logger.debug("Parsing SQL result")

        manifest = result_dict.get("manifest")
        if not manifest or not isinstance(manifest, dict):
            logger.warning("No manifest in response, returning empty rows")
            return []

        schema = manifest.get("schema")
        if not schema or not isinstance(schema, dict):
            logger.warning("No schema in manifest, returning empty rows")
            return []

        schema_columns = schema.get("columns")
        if not schema_columns or not isinstance(schema_columns, list):
            logger.warning("No columns in schema, returning empty rows")
            return []

        columns = [col.get("name", f"col_{i}") for i, col in enumerate(schema_columns)]

        array_columns = set()
        for i, col in enumerate(schema_columns):
            type_text = col.get("type_text", "")
            if type_text and type_text.upper().startswith("ARRAY"):
                array_columns.add(i)
        logger.debug(f"Array-type column indices: {array_columns}")

        result_section = result_dict.get("result")
        if not result_section or not isinstance(result_section, dict):
            logger.debug("No result section, returning empty rows")
            return []

        data_array = result_section.get("data_array")
        if not data_array or not isinstance(data_array, list):
            logger.debug("No data_array in result, returning empty rows")
            return []
        logger.debug(f"Data array length: {len(data_array)}")

        rows = []
        for row_array in data_array:
            if not isinstance(row_array, list):
                continue
            row_dict = {}
            for i, col_name in enumerate(columns):
                raw_value = row_array[i] if i < len(row_array) else None

                if (
                    i in array_columns
                    and raw_value is not None
                    and isinstance(raw_value, str)
                ):
                    try:
                        row_dict[col_name] = json.loads(raw_value)
                    except json.JSONDecodeError:
                        logger.warning(
                            f"Failed to parse array column '{col_name}': {raw_value[:50]}..."
                        )
                        row_dict[col_name] = raw_value
                else:
                    row_dict[col_name] = raw_value

            rows.append(row_dict)

        logger.debug(f"Parsed {len(rows)} rows successfully")
        return rows

    def insert_file_metadata(
        self,
        file_id: str,
        user_id: str,
        original_filename: str,
        volume_path: str,
        file_size_bytes: int,
        status: str = "uploaded",
    ) -> bool:
        logger.info(
            f"Inserting file metadata: file_id={file_id}, user_id={user_id}, filename={original_filename}"
        )
        logger.debug(f"Volume path: {volume_path}, size: {file_size_bytes} bytes")

        safe_filename = original_filename.replace("'", "''")
        safe_size = str(file_size_bytes)
        metadata_map = f"map('original_filename', '{safe_filename}', 'file_size_bytes', '{safe_size}')"

        sql = f"""
        INSERT INTO {self._upload_table()}
        (file_id, user_id, volume_path, row_count, columns, status, uploaded_at, processed_at, delta_table_path, metadata)
        VALUES (:file_id, :user_id, :volume_path, 0, array(), :status, :uploaded_at, '', '', {metadata_map})
        """
        self.execute(
            sql,
            {
                "file_id": file_id,
                "user_id": user_id,
                "volume_path": volume_path,
                "status": status,
                "uploaded_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        logger.info(f"File metadata inserted successfully: {file_id}")
        return True

    def get_file_metadata(self, file_id: str, user_id: str) -> dict[str, Any] | None:
        """Get a single file metadata row by file_id and user_id."""
        logger.info(f"Getting file metadata: file_id={file_id}, user_id={user_id}")

        sql = f"""
        SELECT * FROM {self._upload_table()}
        WHERE file_id = :file_id AND user_id = :user_id
        """
        rows = self.execute(sql, {"file_id": file_id, "user_id": user_id})

        if rows:
            logger.info(f"Found metadata for file_id={file_id}")
            logger.debug(f"Metadata: {rows[0]}")
            return rows[0]
        else:
            logger.warning(
                f"No metadata found for file_id={file_id}, user_id={user_id}"
            )
            return None

    def list_file_metadata(
        self,
        user_id: str,
        limit: int = 20,
        offset: int = 0,
        status: str | None = None,
        search: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        logger.info(
            f"Listing file metadata: user_id={user_id}, limit={limit}, offset={offset}"
        )
        logger.debug(f"Filters: status={status}, search={search}")

        limit = _validate_int(limit, "limit", min_val=1, max_val=1000)
        offset = _validate_int(offset, "offset", min_val=0)

        conditions = ["user_id = :user_id"]
        params: dict[str, Any] = {"user_id": user_id}

        if status and status != "all":
            conditions.append("status = :status")
            params["status"] = status

        if search:
            conditions.append("volume_path LIKE :search")
            params["search"] = f"%{search}%"

        where_clause = " AND ".join(conditions)
        logger.debug(f"WHERE clause: {where_clause}")

        count_sql = (
            f"SELECT COUNT(*) as total FROM {self._upload_table()} WHERE {where_clause}"
        )
        count_rows = self.execute(count_sql, params)
        total = int(count_rows[0].get("total", 0)) if count_rows else 0
        logger.debug(f"Total files count: {total}")

        data_sql = f"""
        SELECT * FROM {self._upload_table()}
        WHERE {where_clause}
        ORDER BY uploaded_at DESC
        LIMIT {limit} OFFSET {offset}
        """
        rows = self.execute(data_sql, params)
        logger.info(f"Retrieved {len(rows)} file metadata rows")

        return rows, total

    def delete_file_metadata(self, file_id: str, user_id: str) -> bool:
        """Delete a file metadata row (ownership verified)."""
        logger.info(f"Deleting file metadata: file_id={file_id}, user_id={user_id}")

        sql = f"DELETE FROM {self._upload_table()} WHERE file_id = :file_id AND user_id = :user_id"
        self.execute(sql, {"file_id": file_id, "user_id": user_id})
        logger.info(f"File metadata deleted: {file_id}")
        return True

    def drop_table(self, table_path: str) -> bool:
        logger.info(f"Dropping Delta table: {table_path}")
        _validate_uc_fqn(table_path)

        sql = f"DROP TABLE IF EXISTS {table_path}"
        self.execute(sql)
        logger.info(f"Delta table dropped: {table_path}")
        return True

    def get_table_preview(
        self,
        table_path: str,
        limit: int = 50,
        offset: int = 0,
        sort_by: str | None = None,
        sort_order: str = "asc",
    ) -> tuple[list[dict[str, Any]], list[str], int]:
        logger.info(
            f"Getting table preview: {table_path}, limit={limit}, offset={offset}"
        )
        logger.debug(f"Sort: by={sort_by}, order={sort_order}")

        _validate_uc_fqn(table_path)
        limit = _validate_int(limit, "limit", min_val=1, max_val=1000)
        offset = _validate_int(offset, "offset", min_val=0)

        if sort_order not in _VALID_SORT_ORDER:
            raise ValueError(
                f"Invalid sort_order: {sort_order!r}. Must be 'asc' or 'desc'"
            )

        count_sql = f"SELECT COUNT(*) as total FROM {table_path}"
        count_rows = self.execute(count_sql)
        total = int(count_rows[0].get("total", 0)) if count_rows else 0
        logger.debug(f"Table total rows: {total}")

        order_clause = ""
        if sort_by:
            _validate_identifier(sort_by)
            order_clause = f"ORDER BY {sort_by} {sort_order.upper()}"

        data_sql = (
            f"SELECT * FROM {table_path} {order_clause} LIMIT {limit} OFFSET {offset}"
        )
        rows = self.execute(data_sql)
        logger.info(f"Retrieved {len(rows)} preview rows from {table_path}")

        columns = list(rows[0].keys()) if rows else []
        logger.debug(f"Preview columns: {columns}")
        return rows, columns, total

    def _settings_table(self) -> str:
        return f"{self.catalog}.{self.schema}.{USER_SETTINGS_TABLE}"

    def get_user_settings(self, user_id: str) -> dict[str, Any] | None:
        logger.info(f"Getting user settings: user_id={user_id}")

        sql = f"""
        SELECT user_id, display_name, email, avatar_url, updated_at
        FROM {self._settings_table()}
        WHERE user_id = :user_id
        """
        rows = self.execute(sql, {"user_id": user_id})

        if rows:
            logger.info(f"Found settings for user_id={user_id}")
            return rows[0]
        logger.debug(f"No settings row for user_id={user_id}")
        return None

    def upsert_user_settings(
        self,
        user_id: str,
        display_name: str,
        email: str,
        avatar_url: str | None = None,
    ) -> bool:
        logger.info(f"Upserting user settings: user_id={user_id}")

        safe_display = display_name.replace("'", "''")
        safe_email = email.replace("'", "''")
        safe_avatar = (avatar_url or "").replace("'", "''")
        now = datetime.now(timezone.utc).isoformat()

        sql = f"""
        MERGE INTO {self._settings_table()} AS t
        USING (SELECT '{user_id}' AS user_id) AS s
        ON t.user_id = s.user_id
        WHEN MATCHED THEN UPDATE SET
            t.display_name = '{safe_display}',
            t.email = '{safe_email}',
            t.avatar_url = '{safe_avatar}',
            t.updated_at = '{now}'
        WHEN NOT MATCHED THEN INSERT (user_id, display_name, email, avatar_url, updated_at)
        VALUES ('{user_id}', '{safe_display}', '{safe_email}', '{safe_avatar}', '{now}')
        """
        self.execute(sql, wait_timeout="30s")
        logger.info(f"User settings upserted: user_id={user_id}")
        return True
