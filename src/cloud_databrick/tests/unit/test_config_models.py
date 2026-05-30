"""Tests for Pydantic config models - pure validation, no deps."""

import pytest
from cloud_databrick.agent.config.models import (
    RuntimeRequestConfig,
    SelectedTableConfig,
    MlflowModelDeployConfig,
)


@pytest.mark.unit
class TestSelectedTableConfig:
    def test_valid_uc_table_format(self):
        config = SelectedTableConfig(uc_table="catalog.schema.table")
        assert config.uc_table == "catalog.schema.table"

    def test_volume_path_optional(self):
        config = SelectedTableConfig(uc_table="cat.sch.tbl")
        assert config.volume_path is None


@pytest.mark.unit
class TestRuntimeRequestConfig:
    def test_from_custom_inputs_with_valid_data(self):
        custom_inputs = {
            "selected_tables": [
                {"uc_table": "cat.sch.tbl1", "volume_path": "/path/to/data.csv"},
                {"uc_table": "cat.sch.tbl2", "volume_path": "/path/to/data.csv"},
            ],
            "user_role": "analyst",
            "user_id": "user123",
            "conversation_id": "conv001",
            "max_dataframe_rows": 5000,
        }
        config = RuntimeRequestConfig.from_custom_inputs(custom_inputs)
        assert len(config.selected_tables) == 2  # type: ignore
        assert config.allowed_uc_tables == ["cat.sch.tbl1", "cat.sch.tbl2"]
        assert config.max_dataframe_rows == 5000

    def test_allowed_uc_tables_deduplicates(self):
        custom_inputs = {
            "selected_tables": [
                {"uc_table": "cat.sch.tbl"},
                {"uc_table": "cat.sch.tbl"},
            ]
        }
        config = RuntimeRequestConfig.from_custom_inputs(custom_inputs)
        assert config.allowed_uc_tables == ["cat.sch.tbl"]

    def test_from_custom_inputs_with_extra_fields(self):
        custom_inputs = {
            "selected_tables": [{"uc_table": "cat.sch.tbl"}],
            "extra_field": "should be ignored",
        }
        config = RuntimeRequestConfig.from_custom_inputs(custom_inputs)
        assert not hasattr(config, "extra_field")

    def test_to_context_message_includes_tables(self):
        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table="cat.sch.tbl")],
            filters={"status": "active"},
            user_role="analyst",
        )
        message = config.to_context_message()
        assert "Selected tables: cat.sch.tbl" in message
        assert "Pre-applied filters" in message
        assert "User role: analyst" in message


@pytest.mark.unit
class TestMlflowModelDeployConfig:
    def test_from_yaml_loads_config(self, tmp_path):
        yaml_path = tmp_path / "config.yaml"
        yaml_path.write_text("""
catalog_name: test_catalog
schema_name: test_schema
model_name: test_model
llm_endpoint: test-endpoint
max_iterations: 15
""")
        config = MlflowModelDeployConfig.from_yaml(yaml_path)
        assert config.catalog_name == "test_catalog"
        assert config.max_iterations == 15

    def test_uc_model_fqn_format(self):
        config = MlflowModelDeployConfig(
            catalog_name="cat", schema_name="sch", model_name="mdl"
        )
        assert config.uc_model_fqn == "cat.sch.mdl"

    def test_to_model_config_includes_defaults(self):
        config = MlflowModelDeployConfig()
        model_config = config.to_model_config()
        assert "llm_endpoint_name" in model_config
        assert "system_prompt" in model_config
        assert "max_iterations" in model_config
