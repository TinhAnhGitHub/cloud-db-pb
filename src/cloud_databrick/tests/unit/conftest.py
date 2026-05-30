"""Unit test fixtures: mocked Spark, isolated context."""

import pytest

import pandas as pd
from cloud_databrick.tests.unittest_modules import mock_spark_session, FakeSparkSession


@pytest.fixture
def mock_spark(monkeypatch) -> FakeSparkSession:
    """Provide a mock SparkSession that returns a predefined DataFrame."""
    result_df = pd.DataFrame({"id": [1, 2], "value": ["foo", "bar"]})
    return mock_spark_session(monkeypatch, result_df)


@pytest.fixture
def clean_context():
    """Reset ContextVars after test - use explicitly when needed."""
    from cloud_databrick.agent.runtime.context import (
        set_runtime_request_context,
        set_dataframe_registry,
        reset_runtime_request_context,
        reset_dataframe_registry,
    )
    from cloud_databrick.agent.config.models import RuntimeRequestConfig

    config = RuntimeRequestConfig()
    ctx_token = set_runtime_request_context(config)
    df_token = set_dataframe_registry()
    yield config
    reset_runtime_request_context(ctx_token)
    reset_dataframe_registry(df_token)
