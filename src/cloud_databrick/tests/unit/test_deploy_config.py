"""Unit tests for MlflowModelDeployConfig - deployment configuration validation."""

import pytest
import yaml

from cloud_databrick.agent.config.models import MlflowModelDeployConfig


@pytest.mark.unit
class TestDeployConfigDefaults:
    """Validate default values when no config is provided."""

    def test_default_catalog_name(self):
        config = MlflowModelDeployConfig()
        assert config.catalog_name == "ae_eco_datacatalog_dev"

    def test_default_schema_name(self):
        config = MlflowModelDeployConfig()
        assert config.schema_name == "cloud_databrick"

    def test_default_model_name(self):
        config = MlflowModelDeployConfig()
        assert config.model_name == "data_analyst_agent"

    def test_default_llm_endpoint(self):
        config = MlflowModelDeployConfig()
        assert config.llm_endpoint == "databricks-claude-3-7-sonnet"

    def test_default_max_iterations(self):
        config = MlflowModelDeployConfig()
        assert config.max_iterations == 10

    def test_default_max_dataframe_rows(self):
        config = MlflowModelDeployConfig()
        assert config.max_dataframe_rows == 10000

    def test_default_streamable(self):
        config = MlflowModelDeployConfig()
        assert config.streamable is True

    def test_default_system_prompt_is_none(self):
        config = MlflowModelDeployConfig()
        assert config.system_prompt is None

    def test_default_experiment_path_is_none(self):
        config = MlflowModelDeployConfig()
        assert config.experiment_path is None


@pytest.mark.unit
class TestDeployConfigFromYaml:
    """Validate YAML loading behavior."""

    def test_loads_all_fields(self, tmp_path):
        yaml_path = tmp_path / "deploy.yaml"
        yaml_content = {
            "catalog_name": "my_catalog",
            "schema_name": "my_schema",
            "model_name": "my_model",
            "llm_endpoint": "my-endpoint",
            "max_iterations": 20,
            "max_dataframe_rows": 5000,
            "streamable": False,
            "system_prompt": "Custom prompt",
            "experiment_path": "/my/experiment/path",
        }
        yaml_path.write_text(yaml.dump(yaml_content))

        config = MlflowModelDeployConfig.from_yaml(yaml_path)
        assert config.catalog_name == "my_catalog"
        assert config.schema_name == "my_schema"
        assert config.model_name == "my_model"
        assert config.llm_endpoint == "my-endpoint"
        assert config.max_iterations == 20
        assert config.max_dataframe_rows == 5000
        assert config.streamable is False
        assert config.system_prompt == "Custom prompt"
        assert config.experiment_path == "/my/experiment/path"

    def test_partial_yaml_uses_defaults(self, tmp_path):
        yaml_path = tmp_path / "partial.yaml"
        yaml_path.write_text("catalog_name: override_catalog\n")

        config = MlflowModelDeployConfig.from_yaml(yaml_path)
        assert config.catalog_name == "override_catalog"
        assert config.schema_name == "cloud_databrick"  # default
        assert config.model_name == "data_analyst_agent"  # default

    def test_empty_yaml_uses_all_defaults(self, tmp_path):
        yaml_path = tmp_path / "empty.yaml"
        yaml_path.write_text("")

        config = MlflowModelDeployConfig.from_yaml(yaml_path)
        assert config.catalog_name == "ae_eco_datacatalog_dev"
        assert config.schema_name == "cloud_databrick"

    def test_invalid_yaml_raises_error(self, tmp_path):
        yaml_path = tmp_path / "invalid.yaml"
        yaml_path.write_text("{invalid: yaml: content")

        with pytest.raises(yaml.YAMLError):
            MlflowModelDeployConfig.from_yaml(yaml_path)

    def test_nonexistent_file_raises_error(self, tmp_path):
        yaml_path = tmp_path / "does_not_exist.yaml"

        with pytest.raises(FileNotFoundError):
            MlflowModelDeployConfig.from_yaml(yaml_path)


@pytest.mark.unit
class TestDeployConfigProperties:
    """Validate computed properties."""

    def test_uc_model_fqn_format(self):
        config = MlflowModelDeployConfig(
            catalog_name="cat",
            schema_name="sch",
            model_name="mdl",
        )
        assert config.uc_model_fqn == "cat.sch.mdl"

    def test_experiment_full_path_with_explicit_path(self):
        config = MlflowModelDeployConfig(experiment_path="/custom/path")
        assert config.experiment_full_path == "/custom/path"

    def test_experiment_full_path_auto_generated(self):
        config = MlflowModelDeployConfig(
            catalog_name="my_cat",
            schema_name="my_sch",
            model_name="my_mdl",
        )
        assert config.experiment_full_path == "/Shared/my_cat/my_sch/my_mdl"

    def test_experiment_full_path_empty_string_uses_auto(self):
        config = MlflowModelDeployConfig(
            catalog_name="cat",
            schema_name="sch",
            model_name="mdl",
            experiment_path="",
        )
        assert config.experiment_full_path == "/Shared/cat/sch/mdl"


@pytest.mark.unit
class TestDeployConfigToModelConfig:
    """Validate to_model_config() output."""

    def test_includes_all_required_keys(self):
        config = MlflowModelDeployConfig()

        model_config = config.to_model_config()

        assert "llm_endpoint_name" in model_config
        assert "catalog" in model_config
        assert "schema" in model_config
        assert "system_prompt" in model_config
        assert "max_iterations" in model_config
        assert "max_dataframe_rows" in model_config

    def test_uses_custom_system_prompt_when_provided(self):
        config = MlflowModelDeployConfig(system_prompt="My custom prompt")
        model_config = config.to_model_config()

        assert model_config["system_prompt"] == "My custom prompt"

    def test_values_match_config(self):
        config = MlflowModelDeployConfig(
            catalog_name="test_catalog",
            schema_name="test_schema",
            llm_endpoint="test-endpoint",
            max_iterations=15,
            max_dataframe_rows=5000,
        )
        model_config = config.to_model_config()

        assert model_config["llm_endpoint_name"] == "test-endpoint"
        assert model_config["catalog"] == "test_catalog"
        assert model_config["schema"] == "test_schema"
        assert model_config["max_iterations"] == 15
        assert model_config["max_dataframe_rows"] == 5000


@pytest.mark.unit
class TestDeployConfigToInputExample:
    """Validate to_input_example() output."""

    def test_returns_valid_request_structure(self):
        config = MlflowModelDeployConfig(
            catalog_name="my_catalog",
            schema_name="my_schema",
        )
        example = config.to_input_example()

        assert "input" in example
        assert "context" in example
        assert "custom_inputs" in example

    def test_input_has_user_message(self):
        config = MlflowModelDeployConfig()
        example = config.to_input_example()

        assert len(example["input"]) == 1
        assert example["input"][0]["role"] == "user"
        assert "Analyze" in example["input"][0]["content"]

    def test_context_has_conversation_id(self):
        config = MlflowModelDeployConfig()
        example = config.to_input_example()

        assert "conversation_id" in example["context"]
        assert "user_id" in example["context"]

    def test_custom_inputs_has_selected_tables(self):
        config = MlflowModelDeployConfig(
            catalog_name="my_catalog",
            schema_name="my_schema",
        )
        example = config.to_input_example()

        tables = example["custom_inputs"]["selected_tables"]
        assert len(tables) == 1
        assert tables[0]["uc_table"] == "my_catalog.my_schema.sample_data"
        assert "volume_path" in tables[0]


@pytest.mark.unit
class TestDeployConfigValidation:
    """Validate pydantic model constraints."""

    def test_max_iterations_must_be_int(self):
        with pytest.raises(ValueError):
            MlflowModelDeployConfig(max_iterations="not_an_int")  # type: ignore

    def test_max_dataframe_rows_must_be_int(self):
        with pytest.raises(ValueError):
            MlflowModelDeployConfig(max_dataframe_rows="not_an_int")  # type: ignore

    def test_streamable_must_be_bool(self):
        with pytest.raises(ValueError):
            MlflowModelDeployConfig(streamable="not_a_bool")  # type: ignore

    def test_negative_max_iterations_accepted(self):
        """Pydantic allows negative ints unless constrained."""
        config = MlflowModelDeployConfig(max_iterations=-5)
        assert config.max_iterations == -5

    def test_zero_max_iterations_accepted(self):
        config = MlflowModelDeployConfig(max_iterations=0)
        assert config.max_iterations == 0


@pytest.mark.unit
class TestDeployConfigFromLocalConfig:
    """Validate from_local_config() loads from package config.yaml."""

    def test_loads_existing_config(self):
        """Assumes config.yaml exists in agent/config directory."""
        config = MlflowModelDeployConfig.from_local_config()
        assert config.catalog_name == "ae_eco_datacatalog_dev"
        assert config.schema_name == "cloud_databrick"
        assert config.model_name == "data_analyst_agent"

    def test_returns_mlofModelDeployConfig_instance(self):
        config = MlflowModelDeployConfig.from_local_config()
        assert isinstance(config, MlflowModelDeployConfig)
