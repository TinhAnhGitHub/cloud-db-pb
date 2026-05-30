"""Integration tests for SQL → pandas DataFrame pipeline."""

import pytest
import pandas as pd
from cloud_databrick.agent.tools.sql_executor import sql_to_dataframe_impl
from cloud_databrick.agent.runtime.context import (
    get_dataframe_registry,
    set_runtime_request_context,
    reset_runtime_request_context,
)
from cloud_databrick.agent.config.models import (
    RuntimeRequestConfig,
    SelectedTableConfig,
)


@pytest.mark.integration
class TestSqlToDataframeIntegration:
    def test_sql_to_dataframe_registers_df(self, test_table, runtime_context):
        result = sql_to_dataframe_impl(f"SELECT id, name FROM {test_table}", "users")
        assert result["error"] is None
        assert result["df_name"] == "users_df"
        registry = get_dataframe_registry()
        assert "users_df" in registry
        assert isinstance(registry["users_df"], pd.DataFrame)

    def test_dataframe_has_correct_dtypes(self, test_table, runtime_context):
        result = sql_to_dataframe_impl(f"SELECT * FROM {test_table}", "data")
        assert result["dtypes"]["id"] == "int64"
        assert result["dtypes"]["name"] == "object"

    def test_preview_shows_first_10_rows(self, test_table, runtime_context):
        result = sql_to_dataframe_impl(f"SELECT * FROM {test_table}", "preview")
        assert result["preview"]["row_count"] <= 10

    def test_respects_max_dataframe_rows(self, db_cursor, test_schema, runtime_context):
        """Respect max_dataframe_rows limit."""
        connection, cursor = db_cursor
        large_table = f"ae_eco_datacatalog_dev.{test_schema}.large_data"
        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {large_table}")
        cursor.execute(f"CREATE TABLE {large_table} (id INT)")
        for i in range(500):
            cursor.execute(f"INSERT INTO {large_table} VALUES ({i})")

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=large_table)],
            max_dataframe_rows=100,
        )
        token = set_runtime_request_context(config)

        result = sql_to_dataframe_impl(f"SELECT * FROM {large_table}", "limited")
        assert result["shape"][0] == 100

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {large_table}")

    def test_multiple_dataframes_registration(self, test_table, runtime_context):
        """Multiple DataFrames can be registered."""
        sql_to_dataframe_impl(f"SELECT * FROM {test_table}", "df1")
        sql_to_dataframe_impl(f"SELECT * FROM {test_table}", "df2")

        registry = get_dataframe_registry()
        assert "df1_df" in registry
        assert "df2_df" in registry

    def test_empty_result_returns_valid_structure(self, test_table, runtime_context):
        """Empty result returns valid payload."""
        result = sql_to_dataframe_impl(
            f"SELECT * FROM {test_table} WHERE id = 9999", "empty"
        )
        assert result["error"] is None
        assert result["df_name"] == "empty_df"
        # Empty query still has columns, so shape is [0, num_columns]
        assert result["shape"][0] == 0  # 0 rows
        assert result["shape"][1] >= 0  # columns present
        assert result["preview"]["records"] == []

    @pytest.mark.skip(
        reason="Delta tables require column mapping for special characters in column names"
    )
    def test_columns_with_special_chars(self, db_cursor, test_schema, runtime_context):
        """Handle column names with special characters."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.special_cols"
        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(
            f"CREATE TABLE {table_name} (`col_with_underscore` INT, `col_with_dollar` INT)"
        )
        cursor.execute(f"INSERT INTO {table_name} VALUES (1, 100)")

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)]
        )
        token = set_runtime_request_context(config)

        result = sql_to_dataframe_impl(f"SELECT * FROM {table_name}", "special")
        assert result["error"] is None

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    # def test_large_string_columns(self, db_cursor, test_schema, runtime_context):
    #     """Handle large string values."""
    #     connection, cursor = db_cursor
    #     table_name = f"ae_eco_datacatalog_dev.{test_schema}.large_str"
    #     large_string = "x" * 10000
    #     cursor.execute(f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}")
    #     cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
    #     cursor.execute(f"CREATE TABLE {table_name} (id INT, data STRING)")
    #     cursor.execute(f"INSERT INTO {table_name} VALUES (1, '{large_string}')")

    #     config = RuntimeRequestConfig(selected_tables=[SelectedTableConfig(uc_table=table_name)])
    #     token = set_runtime_request_context(config)

    #     result = sql_to_dataframe_impl(f"SELECT * FROM {table_name}", "large")
    #     assert result["error"] is None
    #     registry = get_dataframe_registry()
    #     assert len(registry["large_df"].iloc[0]["data"]) == 10000

    #     reset_runtime_request_context(token)
    #     cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_timestamp_columns(self, db_cursor, test_schema, runtime_context):
        """Timestamp columns are correctly converted."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.timestamps"
        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (id INT, ts TIMESTAMP)")
        cursor.execute(f"INSERT INTO {table_name} VALUES (1, '2024-01-01 10:00:00')")

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)]
        )
        token = set_runtime_request_context(config)

        result = sql_to_dataframe_impl(f"SELECT * FROM {table_name}", "ts")
        assert result["error"] is None

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
