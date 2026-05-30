"""Integration tests for execute_sql_impl with real Databricks SQL."""

import pytest
from cloud_databrick.agent.tools.sql_executor import execute_sql_impl
from cloud_databrick.agent.config.models import (
    RuntimeRequestConfig,
    SelectedTableConfig,
)
from cloud_databrick.agent.runtime.context import (
    set_runtime_request_context,
    reset_runtime_request_context,
)


@pytest.mark.integration
class TestExecuteSqlIntegration:
    def test_simple_select_returns_data(self, test_table, runtime_context):
        result = execute_sql_impl(f"SELECT * FROM {test_table} LIMIT 3")
        assert result["error"] is None
        assert result["row_count"] == 3  # LIMIT 3 returns 3 rows
        assert len(result["rows"]) == 3
        assert "id" in result["columns"]

    def test_aggregation_works(self, test_table, runtime_context):
        result = execute_sql_impl(f"SELECT SUM(value) as total FROM {test_table}")
        assert result["error"] is None
        assert result["row_count"] == 1
        assert result["rows"][0]["total"] == 1000

    def test_invalid_sql_returns_error(self, test_table, runtime_context):
        result = execute_sql_impl(
            f"SELECT * FROM {test_table} WHERE nonexistent_column = 1"
        )
        assert result["error"] is not None
        assert "SQL execution error" in result["error"]

    def test_unauthorized_table_blocked(self, runtime_context):
        result = execute_sql_impl(
            "SELECT * FROM ae_eco_datacatalog_dev.some_other.table"
        )
        assert result["error"] is not None
        assert "validation error" in result["error"].lower()

    def test_row_limit_at_100(self, db_cursor, test_table, runtime_context):
        """Result truncated at 100 rows even if query returns more."""
        connection, cursor = db_cursor
        large_table = "ae_eco_datacatalog_dev.kfv.large_table"
        cursor.execute("CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.kfv")
        cursor.execute(f"DROP TABLE IF EXISTS {large_table}")
        cursor.execute(f"CREATE TABLE {large_table} (id INT)")
        for i in range(150):
            cursor.execute(f"INSERT INTO {large_table} VALUES ({i})")

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=large_table)]
        )
        token = set_runtime_request_context(config)

        result = execute_sql_impl(f"SELECT * FROM {large_table}")
        assert result["row_count"] == 150
        assert len(result["rows"]) == 100

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {large_table}")

    def test_join_between_allowed_tables(self, db_cursor, runtime_context):
        """JOIN between two allowed tables should work."""
        connection, cursor = db_cursor
        table1 = "ae_eco_datacatalog_dev.kfv.join_table1"
        table2 = "ae_eco_datacatalog_dev.kfv.join_table2"

        cursor.execute("CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.kfv")
        cursor.execute(f"DROP TABLE IF EXISTS {table1}")
        cursor.execute(f"DROP TABLE IF EXISTS {table2}")
        cursor.execute(f"CREATE TABLE {table1} (id INT, val STRING)")
        cursor.execute(f"CREATE TABLE {table2} (id INT, val2 STRING)")
        cursor.execute(f"INSERT INTO {table1} VALUES (1, 'a'), (2, 'b')")
        cursor.execute(f"INSERT INTO {table2} VALUES (1, 'x'), (2, 'y')")

        config = RuntimeRequestConfig(
            selected_tables=[
                SelectedTableConfig(uc_table=table1),
                SelectedTableConfig(uc_table=table2),
            ]
        )
        token = set_runtime_request_context(config)

        result = execute_sql_impl(
            f"SELECT t1.id, t1.val, t2.val2 FROM {table1} t1 JOIN {table2} t2 ON t1.id = t2.id"
        )
        assert result["error"] is None
        assert len(result["rows"]) == 2

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {table1}")
        cursor.execute(f"DROP TABLE IF EXISTS {table2}")

    def test_subquery_allowed(self, test_table, runtime_context):
        """Subquery referencing allowed table should work."""
        result = execute_sql_impl(
            f"SELECT * FROM (SELECT * FROM {test_table} WHERE id > 2) AS sub"
        )
        assert result["error"] is None
        assert len(result["rows"]) == 3

    def test_cte_with_allowed_table(self, test_table, runtime_context):
        """CTE referencing allowed table should work."""
        result = execute_sql_impl(
            f"WITH cte AS (SELECT * FROM {test_table}) SELECT * FROM cte"
        )
        assert result["error"] is None

    def test_window_functions(self, test_table, runtime_context):
        """Window functions should work."""
        result = execute_sql_impl(
            f"SELECT id, value, ROW_NUMBER() OVER (ORDER BY value) as rn FROM {test_table}"
        )
        assert result["error"] is None
        assert "rn" in result["columns"]

    def test_case_expression(self, test_table, runtime_context):
        """CASE WHEN expressions should work."""
        result = execute_sql_impl(
            f"SELECT id, CASE WHEN value > 200 THEN 'high' ELSE 'low' END as category FROM {test_table}"
        )
        assert result["error"] is None
        assert "category" in result["columns"]

    def test_empty_result_set(self, test_table, runtime_context):
        """Empty result should return zero rows."""
        result = execute_sql_impl(f"SELECT * FROM {test_table} WHERE id = 9999")
        assert result["error"] is None
        assert result["row_count"] == 0
        assert result["rows"] == []

    def test_distinct_and_order_by(self, test_table, runtime_context):
        """DISTINCT and ORDER BY should work."""
        result = execute_sql_impl(
            f"SELECT DISTINCT name FROM {test_table} ORDER BY name"
        )
        assert result["error"] is None
        assert result["row_count"] == 5

    def test_limit_zero(self, test_table, runtime_context):
        """LIMIT 0 should return empty result."""
        result = execute_sql_impl(f"SELECT * FROM {test_table} LIMIT 0")
        assert result["error"] is None
        assert result["row_count"] == 0

    def test_query_without_where_clause(self, test_table, runtime_context):
        """Simple query without WHERE should work."""
        result = execute_sql_impl(f"SELECT id, name, value FROM {test_table}")
        assert result["error"] is None
        assert len(result["rows"]) == 5

    def test_group_by_with_having(self, test_table, runtime_context):
        """GROUP BY with HAVING clause should work."""
        result = execute_sql_impl(
            f"SELECT name, COUNT(*) as cnt FROM {test_table} GROUP BY name HAVING COUNT(*) > 0"
        )
        assert result["error"] is None
        assert result["row_count"] == 5

    def test_union_all(self, test_table, runtime_context):
        """UNION ALL should work."""
        result = execute_sql_impl(
            f"SELECT id FROM {test_table} WHERE id <= 3 UNION ALL SELECT id FROM {test_table} WHERE id > 3"
        )
        assert result["error"] is None
        assert result["row_count"] == 5

    def test_null_handling(self, db_cursor, runtime_context):
        """NULL values should be handled correctly."""
        connection, cursor = db_cursor
        table_name = "ae_eco_datacatalog_dev.kfv.null_test"
        cursor.execute("CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.kfv")
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (id INT, name STRING, value INT)")
        cursor.execute(
            f"INSERT INTO {table_name} VALUES (1, 'a', NULL), (2, NULL, 200), (NULL, 'c', 300)"
        )

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)]
        )
        token = set_runtime_request_context(config)

        result = execute_sql_impl(f"SELECT * FROM {table_name}")
        assert result["error"] is None
        assert result["row_count"] == 3

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_numeric_precision(self, db_cursor, runtime_context):
        """Decimal/float precision should be preserved."""
        connection, cursor = db_cursor
        table_name = "ae_eco_datacatalog_dev.kfv.decimal_test"
        cursor.execute("CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.kfv")
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (id INT, amount DOUBLE)")
        cursor.execute(f"INSERT INTO {table_name} VALUES (1, 1234567.890123456)")

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)]
        )
        token = set_runtime_request_context(config)

        result = execute_sql_impl(f"SELECT * FROM {table_name}")
        assert result["error"] is None
        assert result["row_count"] == 1

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_sql_injection_blocked(self, runtime_context):
        """SQL injection attempts should be caught by validation."""
        result = execute_sql_impl(
            "SELECT * FROM ae_eco_datacatalog_dev.kfv.test_data; DROP TABLE ae_eco_datacatalog_dev.kfv.test_data"
        )
        assert result["error"] is not None

    def test_boolean_column(self, db_cursor, runtime_context):
        """Boolean columns should be handled."""
        connection, cursor = db_cursor
        table_name = "ae_eco_datacatalog_dev.kfv.bool_test"
        cursor.execute("CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.kfv")
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (id INT, is_active BOOLEAN)")
        cursor.execute(
            f"INSERT INTO {table_name} VALUES (1, TRUE), (2, FALSE), (3, NULL)"
        )

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)]
        )
        token = set_runtime_request_context(config)

        result = execute_sql_impl(f"SELECT * FROM {table_name} WHERE is_active = true")
        assert result["error"] is None
        assert result["row_count"] == 1

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_string_functions(self, test_table, runtime_context):
        """String functions should work."""
        result = execute_sql_impl(
            f"SELECT UPPER(name) as upper_name, LENGTH(name) as name_len FROM {test_table}"
        )
        assert result["error"] is None
        assert "upper_name" in result["columns"]
        assert "name_len" in result["columns"]

    def test_date_functions(self, db_cursor, runtime_context):
        """Date functions should work."""
        connection, cursor = db_cursor
        table_name = "ae_eco_datacatalog_dev.kfv.date_test"
        cursor.execute("CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.kfv")
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (id INT, date_str STRING)")
        cursor.execute(
            f"INSERT INTO {table_name} VALUES (1, '2024-01-15'), (2, '2024-06-30')"
        )

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)]
        )
        token = set_runtime_request_context(config)

        result = execute_sql_impl(
            f"SELECT id, TO_DATE(date_str) as date_val, YEAR(TO_DATE(date_str)) as year FROM {table_name}"
        )
        assert result["error"] is None

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_nested_struct_column(self, db_cursor, runtime_context) -> None:
        """Nested struct columns should be handled."""
        connection, cursor = db_cursor
        table_name = "ae_eco_datacatalog_dev.kfv.struct_test"
        cursor.execute("CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.kfv")
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(
            f"CREATE TABLE {table_name} (id INT, info STRUCT<name: STRING, age: INT>)"
        )
        cursor.execute(
            f"INSERT INTO {table_name} VALUES (1, NAMED_STRUCT('name', 'Alice', 'age', 30))"
        )
        cursor.execute(
            f"INSERT INTO {table_name} VALUES (2, NAMED_STRUCT('name', 'Bob', 'age', 25))"
        )

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)]
        )
        token = set_runtime_request_context(config)

        result = execute_sql_impl(f"SELECT id, info.name, info.age FROM {table_name}")
        assert result["error"] is None
        assert result["row_count"] == 2

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
