"""App deployment configuration schema."""

from pathlib import Path
from pydantic import BaseModel, Field, model_validator
import tomllib
from db_iac.utility.run_cmd import step, error
from db_iac.utility.path_file import read_package_version


class AppDeployConfig(BaseModel):
    """Configuration for Databricks App deployment.

    Used for deploying Streamlit applications to Databricks Apps.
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

    # App-specific fields
    app_name: str = Field(
        default="data-analyst-app", description="Name of the Databricks App"
    )
    app_path: str = Field(
        default="src/cloud_databrick/app",
        description="Path to the app directory relative to project root",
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
