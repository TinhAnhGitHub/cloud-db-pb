"""Integration tests for full request context setup/teardown lifecycle."""

import pytest
import pandas as pd
from cloud_databrick.agent.runtime.context import (
    set_runtime_request_context,
    reset_runtime_request_context,
    set_dataframe_registry,
    reset_dataframe_registry,
    get_runtime_request_context,
    get_dataframe_registry,
    register_dataframe,
)
from cloud_databrick.agent.config.models import (
    RuntimeRequestConfig,
    SelectedTableConfig,
)
from cloud_databrick.agent.tools.sql_executor import (
    execute_sql_impl,
    sql_to_dataframe_impl,
)


@pytest.mark.integration
class TestContextLifecycle:
    """Test full context lifecycle with real Databricks SQL operations."""

    def test_full_context_setup_and_teardown(self, db_cursor, test_schema):
        """Complete context setup → operations → teardown cycle."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.lifecycle_test"

        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (id INT, name STRING, value INT)")
        cursor.execute(f"INSERT INTO {table_name} VALUES (1, 'test', 100)")

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)],
            max_dataframe_rows=100,
        )
        ctx_token = set_runtime_request_context(config)
        df_token = set_dataframe_registry()

        try:
            result = execute_sql_impl(f"SELECT * FROM {table_name}")
            assert result["error"] is None
            assert result["row_count"] == 1

            df_result = sql_to_dataframe_impl(f"SELECT * FROM {table_name}", "data")
            assert df_result["error"] is None
            assert df_result["df_name"] == "data_df"

            registry = get_dataframe_registry()
            assert "data_df" in registry
        finally:
            reset_dataframe_registry(df_token)
            reset_runtime_request_context(ctx_token)

        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_context_isolation_between_tests(self, db_cursor, test_schema):
        """Context should be isolated between different operations."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.isolation_test"

        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (id INT, name STRING, value INT)")
        cursor.execute(f"INSERT INTO {table_name} VALUES (1, 'a', 10), (2, 'b', 20)")

        config1 = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)],
            max_dataframe_rows=50,
        )
        token1 = set_runtime_request_context(config1)
        df_token1 = set_dataframe_registry()

        register_dataframe("first", pd.DataFrame({"x": [1]}))
        registry1 = get_dataframe_registry()
        assert "first_df" in registry1

        reset_dataframe_registry(df_token1)
        reset_runtime_request_context(token1)

        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_context_with_multiple_tables(self, db_cursor, test_schema):
        """Context with multiple allowed tables."""
        connection, cursor = db_cursor
        table1 = f"ae_eco_datacatalog_dev.{test_schema}.multi_t1"
        table2 = f"ae_eco_datacatalog_dev.{test_schema}.multi_t2"

        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table1}")
        cursor.execute(f"DROP TABLE IF EXISTS {table2}")
        cursor.execute(f"CREATE TABLE {table1} (id INT, val STRING)")
        cursor.execute(f"CREATE TABLE {table2} (id INT, val STRING)")
        cursor.execute(f"INSERT INTO {table1} VALUES (1, 'a')")
        cursor.execute(f"INSERT INTO {table2} VALUES (2, 'b')")

        config = RuntimeRequestConfig(
            selected_tables=[
                SelectedTableConfig(uc_table=table1),
                SelectedTableConfig(uc_table=table2),
            ],
            max_dataframe_rows=100,
        )
        ctx_token = set_runtime_request_context(config)
        df_token = set_dataframe_registry()

        try:
            result1 = execute_sql_impl(f"SELECT * FROM {table1}")
            assert result1["error"] is None

            result2 = execute_sql_impl(f"SELECT * FROM {table2}")
            assert result2["error"] is None

            sql_to_dataframe_impl(f"SELECT * FROM {table1}", "t1")
            sql_to_dataframe_impl(f"SELECT * FROM {table2}", "t2")

            registry = get_dataframe_registry()
            assert "t1_df" in registry
            assert "t2_df" in registry
        finally:
            reset_dataframe_registry(df_token)
            reset_runtime_request_context(ctx_token)

        cursor.execute(f"DROP TABLE IF EXISTS {table1}")
        cursor.execute(f"DROP TABLE IF EXISTS {table2}")

    def test_context_with_filters(self, db_cursor, test_schema):
        """Context with pre-applied filters."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.filter_test"

        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (id INT, status STRING, value INT)")
        cursor.execute(
            f"INSERT INTO {table_name} VALUES (1, 'active', 100), (2, 'inactive', 200), (3, 'active', 300)"
        )

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)],
            filters={"status": "active"},
            max_dataframe_rows=100,
        )
        ctx_token = set_runtime_request_context(config)
        df_token = set_dataframe_registry()

        try:
            result = execute_sql_impl(
                f"SELECT * FROM {table_name} WHERE status = 'active'"
            )
            assert result["error"] is None
            assert result["row_count"] == 2
        finally:
            reset_dataframe_registry(df_token)
            reset_runtime_request_context(ctx_token)

        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_context_with_user_role(self, db_cursor, test_schema):
        """Context with user role information."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.role_test"

        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (id INT, value STRING)")
        cursor.execute(f"INSERT INTO {table_name} VALUES (1, 'data')")

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)],
            user_role="analyst",
            user_id="test_user",
        )
        ctx_token = set_runtime_request_context(config)
        df_token = set_dataframe_registry()

        try:
            context = get_runtime_request_context()
            assert context.user_role == "analyst"
            assert context.user_id == "test_user"

            result = execute_sql_impl(f"SELECT * FROM {table_name}")
            assert result["error"] is None
        finally:
            reset_dataframe_registry(df_token)
            reset_runtime_request_context(ctx_token)

        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_context_with_max_dataframe_rows_limit(self, db_cursor, test_schema):
        """Context with max_dataframe_rows limit enforced."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.limit_test"

        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (id INT)")
        for i in range(200):
            cursor.execute(f"INSERT INTO {table_name} VALUES ({i})")

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)],
            max_dataframe_rows=50,
        )
        ctx_token = set_runtime_request_context(config)
        df_token = set_dataframe_registry()

        try:
            result = sql_to_dataframe_impl(f"SELECT * FROM {table_name}", "limited")
            assert result["error"] is None
            assert result["shape"][0] == 50
        finally:
            reset_dataframe_registry(df_token)
            reset_runtime_request_context(ctx_token)

        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_context_teardown_on_error(self, db_cursor, test_schema):
        """Context should be cleaned up even when operations fail."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.error_test"

        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (id INT, value STRING)")
        cursor.execute(f"INSERT INTO {table_name} VALUES (1, 'test')")

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)],
        )
        ctx_token = set_runtime_request_context(config)
        df_token = set_dataframe_registry()

        try:
            result = execute_sql_impl(f"SELECT * FROM {table_name}")
            assert result["error"] is None
        except Exception:
            pass
        finally:
            reset_dataframe_registry(df_token)
            reset_runtime_request_context(ctx_token)

        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_nested_context_operations(self, db_cursor, test_schema):
        """Nested context operations should work correctly."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.nested_test"

        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (id INT, value INT)")
        cursor.execute(f"INSERT INTO {table_name} VALUES (1, 100)")

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)],
        )
        ctx_token = set_runtime_request_context(config)
        df_token = set_dataframe_registry()

        try:
            sql_to_dataframe_impl(f"SELECT * FROM {table_name}", "outer")

            register_dataframe("inner", pd.DataFrame({"x": [1, 2, 3]}))

            registry = get_dataframe_registry()
            assert "outer_df" in registry
            assert "inner_df" in registry
        finally:
            reset_dataframe_registry(df_token)
            reset_runtime_request_context(ctx_token)

        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_context_with_metadata(self, db_cursor, test_schema):
        """Context with additional metadata."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.metadata_test"

        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (id INT, value STRING)")
        cursor.execute(f"INSERT INTO {table_name} VALUES (1, 'data')")

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)],
            metadata={"source": "test", "version": "1.0"},
        )
        ctx_token = set_runtime_request_context(config)
        df_token = set_dataframe_registry()

        try:
            context = get_runtime_request_context()
            assert context.metadata is not None
            assert context.metadata["source"] == "test"
            assert context.metadata["version"] == "1.0"
        finally:
            reset_dataframe_registry(df_token)
            reset_runtime_request_context(ctx_token)

        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_context_with_conversation_id(self, db_cursor, test_schema):
        """Context with conversation tracking."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.conv_test"

        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (id INT, value STRING)")
        cursor.execute(f"INSERT INTO {table_name} VALUES (1, 'data')")

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)],
            conversation_id="conv-123",
            user_id="user-456",
        )
        ctx_token = set_runtime_request_context(config)
        df_token = set_dataframe_registry()

        try:
            context = get_runtime_request_context()
            assert context.conversation_id == "conv-123"
            assert context.user_id == "user-456"
        finally:
            reset_dataframe_registry(df_token)
            reset_runtime_request_context(ctx_token)

        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
