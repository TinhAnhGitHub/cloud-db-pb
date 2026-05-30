"""Model deployment configuration schema."""

from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field, model_validator
import tomllib
from db_iac.utility.run_cmd import step, error
from db_iac.utility.path_file import read_package_version


class ModelDeployConfig(BaseModel):
    """Configuration for model serving endpoint deployment.

    Used for deploying AI agents to Databricks serving endpoints.
    Includes MLflow experiment tracking, Unity Catalog registration,
    and serving endpoint deployment.
    """

    # Databricks profile
    profile: str | None = Field(
        default=None, description="Databricks CLI profile to use for authentication"
    )

    # Build info
    build_tag_prefix: str = Field(
        default="dev", description="Optional build tag prefix to add to the build tag"
    )
    local_version: str | None = Field(
        default=None, description="Local version of the build"
    )
    cluster_id: str | None = Field(default=None, description="Cluster ID for job")
    dbfs_wheels_path: str | None = Field(
        default=None,
        description="Path to the DBFS directory where wheels will be stored",
    )
    wheel_name: str | None = Field(default=None, description="Name of the wheel file")
    requirements_name: str | None = Field(
        default=None, description="Name of the requirements file"
    )
    python_version: str | None = Field(default=None, description="Used python version")
    pyproject_toml_file: str = Field(..., description="The project pyproject toml.")
    project_config_file: str = Field(
        ...,
        description="This is the configuration of the whole project. Which will be used when the project is deployed",
    )

    # MLflow config
    experiment_path: str = Field(default="", description="MLflow experiment path")
    experiment_name: str = Field(default="", description="MLflow experiment name")
    artifact_name: str = Field(default="model", description="MLflow artifact path name")
    run_name: str = Field(default="", description="MLflow run name")

    # Unity Catalog config
    catalog_name: str = Field(default="", description="Unity Catalog name")
    schema_name: str = Field(default="", description="Unity Catalog schema name")
    deployed_model_name: str = Field(
        default="",
        description="Used for both the UC model name and the serving endpoint name",
    )

    # Agent/Model specific
    model_script: str = Field(
        default="", description="Filename of the model script, e.g., 'agent.py'"
    )
    input_example: Any = Field(
        default=None, description="Example input for model signature inference"
    )
    output_example: Any = Field(
        default=None, description="Example output for model signature inference"
    )
    chain_config: dict = Field(
        default_factory=dict, description="Model configuration dictionary"
    )

    # Resources
    serving_endpoint_dependencies: list[str] = Field(
        default_factory=list,
        description="List of serving endpoint names this model depends on",
    )
    vector_search_index_dependencies: list[str] = Field(
        default_factory=list,
        description="List of vector search index names this model depends on",
    )

    # Deployment options
    regist_model_only: bool = Field(
        default=False,
        description="If True, skip endpoint deployment and only register the model",
    )
    scale_to_zero: bool = Field(
        default=True, description="Whether to scale to zero when not in use"
    )

    @model_validator(mode="after")
    def validate_pyproject_toml_file(self):
        toml_path = Path(self.pyproject_toml_file)

        if not toml_path.is_file():
            err_msg = f"pyproject_toml_file not found: {self.pyproject_toml_file}"
            error(err_msg)
            raise ValueError(err_msg)

        python_version_file = toml_path.parent / ".python-version"

        if not python_version_file.exists():
            err_msg = f"Required version file missing: {python_version_file}"
            error(err_msg)
            raise ValueError(err_msg)

        content = python_version_file.read_text().strip()
        if not content:
            raise ValueError(f"File is empty: {python_version_file}")

        python_version = content.splitlines()[0].strip()
        self.python_version = python_version
        return self

    def build_wheel_name(self, user_name: str) -> None:
        step("Reading and validating pyproject.toml...")

        with open(self.pyproject_toml_file, mode="rb") as f:
            pyproject_dict = tomllib.load(f)

        pkg_name = pyproject_dict["project"]["name"]
        pkg_version = read_package_version(self.pyproject_toml_file)

        step("Composing build tag and wheel name...")

        local_version = f"{self.build_tag_prefix}_latest"

        wheel_name = f"{pkg_name}-{pkg_version}+{local_version}-py3-none-any.whl"

        step("Creating requirements file name...")

        requirements_name = f"requirements_{pkg_version}_{local_version}.txt"

        self.local_version = local_version
        self.wheel_name = wheel_name
        self.requirements_name = requirements_name
