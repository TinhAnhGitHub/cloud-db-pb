"""SQL-backed tool implementations for the data analyst agent using Databricks SQL connector."""

import re
from typing import Any

import pandas as pd

from cloud_databrick.agent.runtime.context import (
    get_runtime_request_context,
    register_dataframe,
)
from cloud_databrick.agent.utils.sql_util import get_db_cursor


TABLE_REFERENCE_PATTERN = re.compile(
    r"\b(?:FROM|JOIN|INTO|UPDATE|TABLE|MERGE\s+INTO|DELETE\s+FROM)\s+([`\w.]+)",
    re.IGNORECASE,
)

CTE_PATTERN = re.compile(
    r"\bWITH\s+(\w+)\s+AS\s*\(",
    re.IGNORECASE,
)


def _normalize_table_name(table_name: str) -> str:
    return table_name.replace("`", "").strip().lower()


def _extract_cte_names(sql_query: str) -> set[str]:
    """Extract CTE names defined in WITH clauses."""
    matches = CTE_PATTERN.findall(sql_query)
    return {name.lower() for name in matches}


def _extract_referenced_tables(sql_query: str) -> list[str]:
    matches = TABLE_REFERENCE_PATTERN.findall(sql_query)
    return list(
        dict.fromkeys(_normalize_table_name(match) for match in matches if match)
    )


def _validate_sql_tables(sql_query: str) -> str | None:
    runtime_request = get_runtime_request_context()
    if runtime_request is None:
        return None

    allowed_tables = [
        _normalize_table_name(table) for table in runtime_request.allowed_uc_tables
    ]
    if not allowed_tables:
        return None

    # Extract CTE names and exclude them from validation
    cte_names = _extract_cte_names(sql_query)
    referenced_tables = _extract_referenced_tables(sql_query)
    # Filter out CTE aliases - they are defined inline, not external tables
    external_tables = [t for t in referenced_tables if t not in cte_names]

    allowed_tables_message = ", ".join(runtime_request.allowed_uc_tables)

    if not external_tables:
        return (
            "SQL validation error: query must reference one of the allowed tables from the "
            f"request context. Allowed tables: {allowed_tables_message}."
        )

    invalid_tables = [table for table in external_tables if table not in allowed_tables]
    if invalid_tables:
        invalid_tables_message = ", ".join(invalid_tables)
        return (
            "SQL validation error: query references tables outside the request context "
            f"({invalid_tables_message}). Allowed tables: {allowed_tables_message}."
        )

    return None


def execute_sql_impl(sql_query: str) -> dict[str, Any]:
    """Execute SQL query on Delta tables and return structured results."""
    validation_error = _validate_sql_tables(sql_query)
    if validation_error:
        return {
            "rows": [],
            "columns": [],
            "row_count": 0,
            "error": validation_error,
        }

    connection, cursor = get_db_cursor()
    try:
        cursor.execute(operation=sql_query)
        rows = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description] if cursor.description else []
        return {
            "rows": [dict(zip(columns, row)) for row in rows[:100]],
            "columns": columns,
            "row_count": len(rows),
            "error": None,
        }
    except Exception as exc:
        return {
            "rows": [],
            "columns": [],
            "row_count": 0,
            "error": f"SQL execution error: {str(exc)}",
        }
    finally:
        cursor.close()
        connection.close()


def _dataframe_preview_payload(
    df_name: str, dataframe: pd.DataFrame, max_rows: int
) -> dict[str, Any]:
    return {
        "df_name": df_name,
        "shape": [int(dataframe.shape[0]), int(dataframe.shape[1])],
        "columns": list(dataframe.columns),
        "dtypes": {column: str(dtype) for column, dtype in dataframe.dtypes.items()},
        "preview": {
            "type": "dataframe_preview",
            "columns": list(dataframe.columns),
            "records": dataframe.head(10).to_dict(orient="records"),
            "row_count": min(len(dataframe), 10),
        },
        "max_rows": max_rows,
        "error": None,
    }


def sql_to_dataframe_impl(sql_query: str, df_name: str) -> dict[str, Any]:
    """Execute SQL, convert results to pandas, and store as a named DataFrame."""
    validation_error = _validate_sql_tables(sql_query)
    if validation_error:
        return {
            "df_name": None,
            "shape": [0, 0],
            "columns": [],
            "dtypes": {},
            "preview": {
                "type": "dataframe_preview",
                "columns": [],
                "records": [],
                "row_count": 0,
            },
            "error": validation_error,
        }

    runtime_request = get_runtime_request_context()
    max_rows = runtime_request.max_dataframe_rows if runtime_request else 10000

    connection, cursor = get_db_cursor()
    try:
        cursor.execute(operation=sql_query)
        rows = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description] if cursor.description else []

        limited_rows = rows[:max_rows]
        pandas_df = pd.DataFrame(limited_rows, columns=columns)
        registered_name = register_dataframe(df_name, pandas_df)
        return _dataframe_preview_payload(registered_name, pandas_df, max_rows)
    except Exception as exc:
        return {
            "df_name": None,
            "shape": [0, 0],
            "columns": [],
            "dtypes": {},
            "preview": {
                "type": "dataframe_preview",
                "columns": [],
                "records": [],
                "row_count": 0,
            },
            "error": f"SQL to DataFrame error: {str(exc)}",
        }
    finally:
        cursor.close()
        connection.close()


def get_table_schema_impl(table_name: str) -> dict[str, Any]:
    """Fetch schema metadata, sample rows, and row count for a table."""
    connection, cursor = get_db_cursor()
    try:
        cursor.execute(operation=f"DESCRIBE TABLE {table_name}")
        schema_rows = cursor.fetchall()
        schema = [
            {
                "col_name": row[0] if len(row) > 0 else "",
                "data_type": row[1] if len(row) > 1 else "",
                "comment": row[2] if len(row) > 2 else "",
            }
            for row in schema_rows
            if row and row[0] and not str(row[0]).startswith("#")
        ]

        cursor.execute(operation=f"SELECT * FROM {table_name} LIMIT 5")
        sample_rows_raw = cursor.fetchall()
        sample_columns = (
            [desc[0] for desc in cursor.description] if cursor.description else []
        )
        sample_rows = [dict(zip(sample_columns, row)) for row in sample_rows_raw]

        cursor.execute(operation=f"SELECT COUNT(*) as cnt FROM {table_name}")
        count_row = cursor.fetchone()
        row_count = count_row[0] if count_row else 0

        return {
            "table_name": table_name,
            "schema": schema,
            "sample_rows": sample_rows,
            "row_count": row_count,
            "error": None,
        }
    except Exception as exc:
        return {
            "table_name": table_name,
            "schema": [],
            "sample_rows": [],
            "row_count": 0,
            "error": f"Schema retrieval error: {str(exc)}",
        }
    finally:
        cursor.close()
        connection.close()
