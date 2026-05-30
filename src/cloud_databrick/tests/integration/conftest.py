"""Integration test fixtures - real Databricks SQL via SQL connector."""

import os
import pytest
from typing import Any, Generator
from collections.abc import Generator as ABCGenerator

from cloud_databrick.agent.runtime.context import (
    set_runtime_request_context,
    reset_runtime_request_context,
    set_dataframe_registry,
    reset_dataframe_registry,
)
from cloud_databrick.agent.config.models import (
    RuntimeRequestConfig,
    SelectedTableConfig,
)
from cloud_databrick.agent.executor.langgraph_agent import create_data_analyst_agent
from cloud_databrick.agent.config.constants import DB_ESSENTIAL_SECRET_KEYS


def _load_env_vars_from_dbutils():
    """Load environment variables from Databricks secrets via dbutils."""
    try:
        from databricks.sdk.runtime import dbutils  # type: ignore
    except ImportError:
        return

    scope_name = os.environ.get("SECRET_SCOPE_NAME", "cloud-databrick-secrets")
    for key in DB_ESSENTIAL_SECRET_KEYS:
        try:
            value = dbutils.secrets.get(scope=scope_name, key=key)
            if value:
                os.environ[key] = value
                print(f"Loaded secret {key} from scope {scope_name}")
            else:
                print(f"Warning: Secret {key} not found in scope {scope_name}")
        except Exception:
            pass


@pytest.fixture(scope="session")
def db_cursor() -> ABCGenerator[tuple, Any, None]:
    """
    Provides a Databricks SQL connection and cursor for integration tests.
    Loads env vars from dbutils secrets before establishing connection.
    """
    _load_env_vars_from_dbutils()
    from cloud_databrick.agent.utils.sql_util import get_db_cursor

    try:
        connection, cursor = get_db_cursor()
        cursor.execute("SELECT 1")
        cursor.fetchall()
        yield connection, cursor
    except Exception as e:
        pytest.skip(f"Databricks SQL connection failed: {e}")
    finally:
        try:
            cursor.close()
            connection.close()
        except Exception:
            pass


@pytest.fixture
def test_schema() -> Generator[str, Any, None]:
    yield "kfv"


@pytest.fixture
def test_table(db_cursor) -> Generator[str, Any, None]:
    """Create a small test Delta table using SQL cursor."""
    table_name = "ae_eco_datacatalog_dev.kfv.test_data"
    connection, cursor = db_cursor

    cursor.execute("CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.kfv")
    cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    cursor.execute(f"""
        CREATE TABLE {table_name} (
            id INT,
            name STRING,
            value INT
        )
    """)
    for row in [
        (1, "Alice", 100),
        (2, "Bob", 200),
        (3, "Charlie", 150),
        (4, "Diana", 300),
        (5, "Eve", 250),
    ]:
        cursor.execute(f"INSERT INTO {table_name} VALUES {row}")

    yield table_name

    try:
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
    except Exception:
        pass


@pytest.fixture
def runtime_context(test_table) -> Generator[RuntimeRequestConfig, Any, None]:
    """Set up runtime request context with test table."""
    config = RuntimeRequestConfig(
        selected_tables=[SelectedTableConfig(uc_table=test_table)],
        max_dataframe_rows=1000,
    )
    token = set_runtime_request_context(config)
    df_token = set_dataframe_registry()
    yield config
    reset_runtime_request_context(token)
    reset_dataframe_registry(df_token)


@pytest.fixture
def agent():
    return create_data_analyst_agent()


@pytest.fixture
def request_context(test_table):
    config = RuntimeRequestConfig(
        selected_tables=[SelectedTableConfig(uc_table=test_table)],
        max_dataframe_rows=1000,
    )
    token = set_runtime_request_context(config)
    df_token = set_dataframe_registry()
    yield config
    reset_runtime_request_context(token)
    reset_dataframe_registry(df_token)
