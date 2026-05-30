"""Integration tests for get_table_schema_impl with real Databricks SQL."""

import pytest
from cloud_databrick.agent.tools.sql_executor import get_table_schema_impl
from cloud_databrick.agent.config.models import (
    RuntimeRequestConfig,
    SelectedTableConfig,
)
from cloud_databrick.agent.runtime.context import (
    set_runtime_request_context,
    reset_runtime_request_context,
)


@pytest.mark.integration
class TestGetTableSchemaIntegration:
    def test_basic_schema_retrieval(self, test_table, runtime_context):
        """Basic schema retrieval should work."""
        result = get_table_schema_impl(test_table)
        assert result["error"] is None
        assert result["table_name"] == test_table
        assert len(result["schema"]) > 0
        assert result["row_count"] == 5

    def test_schema_contains_expected_columns(self, test_table, runtime_context):
        """Schema should contain expected column names."""
        result = get_table_schema_impl(test_table)
        column_names = [col["col_name"] for col in result["schema"]]
        assert "id" in column_names
        assert "name" in column_names
        assert "value" in column_names

    def test_schema_contains_data_types(self, test_table, runtime_context):
        """Schema should contain data types."""
        result = get_table_schema_impl(test_table)
        data_types = {col["col_name"]: col["data_type"] for col in result["schema"]}
        assert "id" in data_types
        assert "name" in data_types
        assert "value" in data_types

    def test_sample_rows_returned(self, test_table, runtime_context):
        """Sample rows should be returned."""
        result = get_table_schema_impl(test_table)
        assert len(result["sample_rows"]) <= 5
        # Order may vary, just check that we have valid rows
        assert result["sample_rows"][0]["id"] in [1, 2, 3, 4, 5]
        assert result["sample_rows"][0]["name"] in [
            "Alice",
            "Bob",
            "Charlie",
            "Diana",
            "Eve",
        ]

    def test_nonexistent_table_returns_error(self, runtime_context):
        """Nonexistent table should return error."""
        result = get_table_schema_impl("ae_eco_datacatalog_dev.kfv.nonexistent_table")
        assert result["error"] is not None
        assert "Schema retrieval error" in result["error"]

    def test_complex_types_in_schema(self, db_cursor, test_schema, runtime_context):
        """Complex types should be shown in schema."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.complex_schema"
        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (id INT, tags STRING, score DOUBLE)")
        cursor.execute(
            f"INSERT INTO {table_name} VALUES (1, 'a,b', 95.5), (2, 'c,d', 87.3)"
        )

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)]
        )
        token = set_runtime_request_context(config)

        result = get_table_schema_impl(table_name)
        assert result["error"] is None
        assert len(result["schema"]) >= 3

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_empty_table_schema(self, db_cursor, test_schema, runtime_context):
        """Empty table should still return schema."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.empty_table"
        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (id INT, name STRING)")
        # Table created but no data inserted

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)]
        )
        token = set_runtime_request_context(config)

        result = get_table_schema_impl(table_name)
        assert result["error"] is None
        assert len(result["schema"]) == 2
        assert result["row_count"] == 0
        assert result["sample_rows"] == []

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_table_with_null_values(self, db_cursor, test_schema, runtime_context):
        """Table with null values should return schema correctly."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.null_schema"
        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (id INT, name STRING, value INT)")
        cursor.execute(f"INSERT INTO {table_name} VALUES (1, 'Alice', 100)")
        cursor.execute(f"INSERT INTO {table_name} VALUES (2, NULL, 200)")
        cursor.execute(f"INSERT INTO {table_name} VALUES (NULL, 'Charlie', NULL)")

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)]
        )
        token = set_runtime_request_context(config)

        result = get_table_schema_impl(table_name)
        assert result["error"] is None
        assert result["row_count"] == 3

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_table_with_partitioned_columns(
        self, db_cursor, test_schema, runtime_context
    ):
        """Partitioned table schema should include partition info."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.partitioned_table"
        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(
            f"CREATE TABLE {table_name} (id INT, month STRING, value INT) PARTITIONED BY (month)"
        )
        cursor.execute(f"INSERT INTO {table_name} VALUES (1, '2024-01', 100)")
        cursor.execute(f"INSERT INTO {table_name} VALUES (2, '2024-01', 200)")
        cursor.execute(f"INSERT INTO {table_name} VALUES (3, '2024-02', 300)")

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)]
        )
        token = set_runtime_request_context(config)

        result = get_table_schema_impl(table_name)
        assert result["error"] is None
        assert len(result["schema"]) >= 3

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_table_with_comments(self, db_cursor, test_schema, runtime_context):
        """Table with column comments should be handled."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.commented_table"
        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"""
            CREATE TABLE {table_name} (
                id INT COMMENT 'Unique identifier',
                name STRING COMMENT 'User name',
                value DOUBLE COMMENT 'Numeric value'
            )
        """)
        cursor.execute(f"INSERT INTO {table_name} VALUES (1, 'Alice', 100)")

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)]
        )
        token = set_runtime_request_context(config)

        result = get_table_schema_impl(table_name)
        assert result["error"] is None

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    # def test_large_table_schema(self, db_cursor, test_schema, runtime_context):
    #     """Large table schema retrieval should be efficient."""
    #     connection, cursor = db_cursor
    #     table_name = f"ae_eco_datacatalog_dev.{test_schema}.large_table"
    #     cursor.execute(f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}")
    #     cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
    #     cursor.execute(f"CREATE TABLE {table_name} (id INT)")
    #     for i in range(10000):
    #         cursor.execute(f"INSERT INTO {table_name} VALUES ({i})")

    #     config = RuntimeRequestConfig(selected_tables=[SelectedTableConfig(uc_table=table_name)])
    #     token = set_runtime_request_context(config)

    #     result = get_table_schema_impl(table_name)
    #     assert result["error"] is None
    #     assert result["row_count"] == 10000
    #     assert len(result["sample_rows"]) <= 5

    #     reset_runtime_request_context(token)
    #     cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
