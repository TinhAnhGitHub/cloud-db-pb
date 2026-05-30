"""Helpers for loading agent configuration files."""

from pathlib import Path

from cloud_databrick.agent.config.models import (
    CONFIG_YAML_PATH,
    MlflowModelDeployConfig,
)


def load_deploy_config(
    yaml_path: str | Path = CONFIG_YAML_PATH,
) -> MlflowModelDeployConfig:
    """Load the MLflow deployment config from YAML."""
    return MlflowModelDeployConfig.from_yaml(yaml_path)


def load_local_deploy_config() -> MlflowModelDeployConfig:
    """Load the default local agent deployment config."""
    return load_deploy_config(CONFIG_YAML_PATH)
