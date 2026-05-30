"""Root pytest configuration and global fixtures."""

import pytest
from unittest.mock import patch
import sys
import os
from unittest.mock import MagicMock

ON_DATABRICKS = (
    os.environ.get("DATABRICKS_RUNTIME_VERSION") is not None
    or "/local_disk0/.ephemeral_nfs" in os.environ.get("PATH", "")
    or "spark-" in os.environ.get("HOME", "")
)

if not ON_DATABRICKS:
    _mlflow_mock = MagicMock()
    _mlflow_mock.langchain.autolog = MagicMock()
    _mlflow_mock.trace = MagicMock(side_effect=lambda *a, **k: lambda f: f)
    _mlflow_mock.models.resources.DatabricksServingEndpoint = MagicMock
    _mlflow_mock.models.resources.Resource = MagicMock
    _mlflow_mock.deployments.BaseDeploymentClient = MagicMock
    _mlflow_mock.utils = MagicMock()
    _mlflow_mock.utils.databricks_utils = MagicMock()

    sys.modules["mlflow"] = _mlflow_mock
    sys.modules["mlflow.langchain"] = _mlflow_mock.langchain
    sys.modules["mlflow.trace"] = _mlflow_mock.trace
    sys.modules["mlflow.models"] = _mlflow_mock.models
    sys.modules["mlflow.models.resources"] = _mlflow_mock.models.resources
    sys.modules["mlflow.deployments"] = _mlflow_mock.deployments
    sys.modules["mlflow.entities"] = MagicMock()
    sys.modules["mlflow.utils"] = _mlflow_mock.utils
    sys.modules["mlflow.utils.databricks_utils"] = _mlflow_mock.utils.databricks_utils


@pytest.fixture(autouse=True, scope="session")
def disable_mlflow_overhead():
    if ON_DATABRICKS:
        yield
    else:
        with (
            patch("mlflow.langchain.autolog"),
            patch("mlflow.trace", side_effect=lambda *a, **k: lambda f: f),
        ):
            yield


def pytest_configure(config):
    """Register custom markers"""
    config.addinivalue_line(
        "markers",
        "unit: Fast tests with mocked Spark, no network. Could run locally or on Databricks job.",
    )
    config.addinivalue_line(
        "markers",
        "integration: Real Spark via Databricks Connect. Running on Databricks job",
    )
    config.addinivalue_line(
        "markers", "e2e: Full agent loop with real LLM (manual only)"
    )
