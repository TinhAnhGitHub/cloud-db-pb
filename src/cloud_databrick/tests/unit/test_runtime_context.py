"""Tests for ContextVar lifecycle - isolation is critical."""

import pytest
import pandas as pd
from cloud_databrick.agent.runtime.context import (
    set_runtime_request_context,
    reset_runtime_request_context,
    get_runtime_request_context,
    set_dataframe_registry,
    reset_dataframe_registry,
    get_dataframe_registry,
    register_dataframe,
)
from cloud_databrick.agent.config.models import RuntimeRequestConfig


@pytest.mark.unit
class TestRuntimeRequestContext:
    def test_set_get_reset_cycle(self):
        config = RuntimeRequestConfig(user_id="test")
        token = set_runtime_request_context(config)
        assert get_runtime_request_context() is config
        reset_runtime_request_context(token)
        assert get_runtime_request_context() is None

    def test_context_is_thread_local(self):
        import threading

        config = RuntimeRequestConfig(user_id="thread1")
        token = set_runtime_request_context(config)
        results = {}

        def other_thread():
            results["other"] = get_runtime_request_context()

        t = threading.Thread(target=other_thread)
        t.start()
        t.join()

        assert results["other"] is None
        reset_runtime_request_context(token)


@pytest.mark.unit
class TestDataframeRegistry:
    def test_register_dataframe_adds_suffix(self):
        token = set_dataframe_registry()
        df = pd.DataFrame({"a": [1, 2, 3]})
        name = register_dataframe("sales", df)
        assert name == "sales_df"
        assert "sales_df" in get_dataframe_registry()
        reset_dataframe_registry(token)

    def test_register_preserves_existing_suffix(self):
        token = set_dataframe_registry()
        df = pd.DataFrame({"a": [1]})
        name = register_dataframe("data_df", df)
        assert name == "data_df"
        reset_dataframe_registry(token)

    def test_registry_reset_clears_state(self):
        token = set_dataframe_registry()
        df = pd.DataFrame({"x": [1]})
        register_dataframe("temp", df)
        assert "temp_df" in get_dataframe_registry()
        reset_dataframe_registry(token)
        assert get_dataframe_registry() == {}
