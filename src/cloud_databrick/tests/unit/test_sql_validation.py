"""Tests for SQL table validation regex."""

import pytest
from cloud_databrick.agent.tools.sql_executor import (
    _normalize_table_name,
    _extract_referenced_tables,
    _validate_sql_tables,
)
from cloud_databrick.agent.runtime.context import (
    set_runtime_request_context,
    reset_runtime_request_context,
)
from cloud_databrick.agent.config.models import (
    RuntimeRequestConfig,
    SelectedTableConfig,
)


@pytest.mark.unit
class TestNormalizeTableName:
    def test_removes_backticks(self):
        assert _normalize_table_name("`catalog.schema.table`") == "catalog.schema.table"

    def test_lowercases(self):
        assert _normalize_table_name("CATALOG.SCHEMA.TABLE") == "catalog.schema.table"

    def test_trims_whitespace(self):
        assert (
            _normalize_table_name("  catalog.schema.table  ") == "catalog.schema.table"
        )


@pytest.mark.unit
class TestExtractReferencedTables:
    def test_simple_from(self):
        tables = _extract_referenced_tables("SELECT * FROM catalog.schema.table")
        assert tables == ["catalog.schema.table"]

    def test_from_with_backticks(self):
        tables = _extract_referenced_tables("SELECT * FROM `cat.sch.tbl`")
        assert tables == ["cat.sch.tbl"]

    def test_join(self):
        tables = _extract_referenced_tables("""
SELECT * FROM catalog.schema.table1
JOIN catalog.schema.table2 ON table1.id = table2.id
""")
        assert "catalog.schema.table1" in tables
        assert "catalog.schema.table2" in tables

    def test_deduplicates(self):
        tables = _extract_referenced_tables("""
SELECT * FROM catalog.schema.table
JOIN catalog.schema.table ON self.id = self.id
""")
        assert tables == ["catalog.schema.table"]


@pytest.mark.unit
class TestValidateSqlTables:
    @pytest.fixture(autouse=True)
    def setup_context(self):
        config = RuntimeRequestConfig(
            selected_tables=[
                SelectedTableConfig(uc_table="allowed.catalog.table1"),
                SelectedTableConfig(uc_table="allowed.catalog.table2"),
            ]
        )
        self.token = set_runtime_request_context(config)
        yield

        if self.token is not None:
            reset_runtime_request_context(self.token)

    def test_allowed_table_passes(self):
        error = _validate_sql_tables("SELECT * FROM allowed.catalog.table1")
        assert error is None

    def test_unauthorized_table_blocked(self):
        error = _validate_sql_tables("SELECT * FROM unauthorized.schema.table")
        assert error is not None
        assert "unauthorized.schema.table" in error

    def test_no_tables_in_query_returns_error(self):
        error = _validate_sql_tables("SELECT 1 + 1")
        assert error is not None
        assert "must reference one of the allowed tables" in error

    def test_empty_allowed_tables_returns_none(self):
        token = set_runtime_request_context(RuntimeRequestConfig())
        error = _validate_sql_tables("SELECT * FROM any.table")
        assert error is None
        reset_runtime_request_context(token)

    def test_no_context_returns_none(self):
        reset_runtime_request_context(self.token)  # type: ignore
        self.token = None
        error = _validate_sql_tables("SELECT * FROM any.table")
        assert error is None
