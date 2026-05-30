"""E2E test fixtures — real Databricks serving endpoint via mlflow.deployments."""

import pytest
import mlflow.deployments


ENDPOINT = "data_analyst_agent-dev"
TEST_TABLE = "ae_eco_datacatalog_dev.kfv.cleaned_244baf5e34e4"


@pytest.fixture(scope="session")
def client():
    return mlflow.deployments.get_deploy_client("databricks")


@pytest.fixture
def endpoint() -> str:
    return ENDPOINT


@pytest.fixture
def test_table() -> str:
    return TEST_TABLE


@pytest.fixture
def payload(test_table):
    """Minimal valid request payload for the agent."""

    def _make(query: str, table: str | None = None) -> dict:
        return {
            "input": [{"role": "user", "content": query}],
            "custom_inputs": {"selected_tables": [{"uc_table": table or test_table}]},
        }

    return _make
