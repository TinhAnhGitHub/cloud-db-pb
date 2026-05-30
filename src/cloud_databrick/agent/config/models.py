"""Configuration and request models for the data analyst agent."""

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, model_validator

from cloud_databrick.agent.config.constants import DB_ESSENTIAL_SECRET_KEYS

CONFIG_YAML_PATH = Path(__file__).with_name("config.yaml")


class SelectedTableConfig(BaseModel):
    """Table context passed from frontend into the agent request."""

    uc_table: str = Field(
        description="Unity Catalog table name in catalog.schema.table format"
    )
    volume_path: str | None = Field(
        default=None,
        description="Optional source volume path associated with the table",
    )


class MlflowModelDeployConfig(BaseModel):
    """Configuration for MLflow model deployment."""

    catalog_name: str = Field(
        default="ae_eco_datacatalog_dev",
        description="Unity Catalog catalog name for model registration",
    )
    schema_name: str = Field(
        default="cloud_databrick",
        description="Unity Catalog schema name",
    )
    model_name: str = Field(
        default="data_analyst_agent",
        description="Model name for MLflow and Unity Catalog",
    )
    alias_model_name: str | None = Field(
        default=None,
        description="Alias to assign to the registered model version (e.g., 'champion', 'production')",
    )
    llm_endpoint: str = Field(
        default="databricks-claude-3-7-sonnet",
        description="Databricks serving endpoint for LLM",
    )
    system_prompt: str | None = Field(
        default=None,
        description="System prompt (uses DEFAULT_SYSTEM_PROMPT if None)",
    )
    max_iterations: int = Field(
        default=10,
        description="Maximum ReAct loop iterations",
    )
    max_dataframe_rows: int = Field(
        default=10000,
        description="Maximum rows loaded from SQL into pandas DataFrames",
    )
    experiment_path: str | None = Field(
        default=None,
        description="MLflow experiment path (auto-generated if None)",
    )
    streamable: bool = Field(default=True)

    scope_name: str = Field(
        default="cloud-databrick-secrets",
        description="Databricks secret scope name",
    )

    image_volume: str = Field(
        default="data_analyst_images",
        description="Unity Catalog volume name for storing generated visualization images",
    )

    sql_warehouse_id: str | None = Field(
        default=None,
        description="SQL Warehouse ID for querying UC traces (required for UC tracing)",
    )
    trace_table_prefix: str = Field(
        default="data_analyst_tracing_",
        description="Prefix for UC trace tables (e.g., 'data_analyst_tracing_otel_spans')",
    )

    service_principals: dict[str, dict[str, str]] | None = Field(
        default=None,
        description="Service principal permissions for serving endpoint. "
        "Example: {'app_name': {'service_principal_name': 'xxx', 'permission_level': 'CAN_QUERY'}}",
    )

    permissions: dict[str, Any] | None = Field(
        default=None,
        description="User and group permissions for serving endpoint. "
        "Example: {'users': [{'email': 'user@example.com', 'permission_level': 'CAN_QUERY'}], "
        "'groups': [{'name': 'group_name', 'permission_level': 'CAN_VIEW'}]}",
    )

    experiment_permissions: dict[str, dict[str, str]] | None = Field(
        default=None,
        description="Service principal permissions for MLflow experiment. ",
    )

    env_vars: dict[str, str] | None = Field(
        default=None,
        description="Environment variables loaded from Databricks secrets (populated at runtime)",
    )

    @model_validator(mode="after")
    def load_env_vars_from_databrick_scope(self) -> "MlflowModelDeployConfig":
        """Load environment variables from Databricks dbutils. Always take from here"""
        try:
            from databricks.sdk.runtime import dbutils
        except (ImportError, Exception):
            return self

        serving_env = {}

        for env_key in DB_ESSENTIAL_SECRET_KEYS:
            secret_env_key = dbutils.secrets.get(scope=self.scope_name, key=env_key)

            if secret_env_key is None:
                print(
                    f"Warning: Secret '{env_key}' not found in Databricks scope '{self.scope_name}'."
                )
                continue

            serving_env[env_key] = secret_env_key
            os.environ[env_key] = secret_env_key

            print(f"Loaded secret '{env_key}' from scope '{self.scope_name}'.")
        self.env_vars = serving_env
        return self

    @classmethod
    def from_yaml(cls, yaml_path: str | Path) -> "MlflowModelDeployConfig":
        """Load deployment config from a YAML file."""
        with open(yaml_path, encoding="utf-8") as file:
            config_dict = yaml.safe_load(file) or {}
        return cls(**config_dict)

    @classmethod
    def from_local_config(cls) -> "MlflowModelDeployConfig":
        """Load deployment config from the agent-local config.yaml file."""
        return cls.from_yaml(CONFIG_YAML_PATH)

    @property
    def experiment_full_path(self) -> str:
        if self.experiment_path:
            return self.experiment_path
        return f"/Shared/{self.model_name}"

    @property
    def uc_model_fqn(self) -> str:
        """Unity Catalog model fully qualified name."""
        return f"{self.catalog_name}.{self.schema_name}.{self.model_name}"

    @property
    def uc_tracing_enabled(self) -> bool:
        """Check if Unity Catalog tracing is enabled."""
        return bool(self.sql_warehouse_id)

    def get_trace_location(self) -> Any:
        """Get UnityCatalog trace location if enabled."""
        if not self.uc_tracing_enabled:
            return None
        from mlflow.entities.trace_location import UnityCatalog

        return UnityCatalog(
            catalog_name=self.catalog_name,  # type:ignore
            schema_name=self.schema_name,  # type:ignore
            table_prefix=self.trace_table_prefix,  # type:ignore
        )

    def deploy_resources(self) -> list[Any]:
        """MLflow resources declaring LLM endpoint dependency."""
        from mlflow.models.resources import DatabricksServingEndpoint

        return [DatabricksServingEndpoint(endpoint_name=self.llm_endpoint)]

    def to_model_config(self) -> dict[str, Any]:
        """Convert to model_config dict for mlflow.pyfunc.log_model()."""

        return {
            "llm_endpoint_name": self.llm_endpoint,
            "catalog": self.catalog_name,
            "schema": self.schema_name,
            "system_prompt": self.system_prompt,
            "max_iterations": self.max_iterations,
            "max_dataframe_rows": self.max_dataframe_rows,
            "env_vars": self.env_vars or {},
            "sql_warehouse_id": self.sql_warehouse_id,
            "trace_table_prefix": self.trace_table_prefix,
            "image_volume": self.image_volume,
        }

    def to_input_example(self) -> dict[str, Any]:
        """Create input example following ResponsesAgentRequest schema."""
        return {
            "input": [
                {
                    "role": "user",
                    "content": "Analyze the selected table and show top 10 rows",
                }
            ],
            "custom_inputs": {
                "selected_tables": [
                    {
                        "uc_table": f"{self.catalog_name}.{self.schema_name}.sample_data",
                        "volume_path": "/Volumes/catalog/schema/raw/sample_data.csv",
                    }
                ],
                "user_id": "data_analyst_user",
                "conversation_id": "example-session-001",
            },
        }


class RuntimeRequestConfig(BaseModel):
    """Configuration extracted from ResponsesAgentRequest.custom_inputs."""

    selected_tables: list[SelectedTableConfig] | None = None
    table_info: dict[str, Any] | None = None
    filters: dict[str, Any] | None = None
    user_role: str | None = None
    user_id: str | None = None
    conversation_id: str | None = None
    metadata: dict[str, Any] | None = None
    max_dataframe_rows: int = 10000
    image_volume: str | None = None

    @classmethod
    def from_custom_inputs(
        cls, custom_inputs: dict[str, Any]
    ) -> "RuntimeRequestConfig":
        filtered_inputs = {
            key: value
            for key, value in custom_inputs.items()
            if key in cls.model_fields
        }

        if (
            "selected_tables" in filtered_inputs
            and filtered_inputs["selected_tables"] is not None
        ):
            filtered_inputs["selected_tables"] = [
                table
                if isinstance(table, SelectedTableConfig)
                else SelectedTableConfig(**table)
                for table in filtered_inputs["selected_tables"]
            ]

        return cls(**filtered_inputs)

    @property
    def allowed_uc_tables(self) -> list[str]:
        """Return allowed UC tables from the current request context."""
        tables = [
            table.uc_table for table in self.selected_tables or [] if table.uc_table
        ]
        return list(dict.fromkeys(tables))

    @property
    def image_volume_path(self) -> str | None:
        """Build the UC volume base path for saving visualization images."""
        import os

        catalog = os.getenv("CATALOG_NAME", "")
        schema = os.getenv("SCHEMA_NAME", "")
        volume = self.image_volume or os.getenv("IMAGE_VOLUME", "")
        if not all([catalog, schema, volume]):
            return None
        user_id = self.user_id or "anonymous"
        session_id = self.conversation_id or "default"
        return f"/Volumes/{catalog}/{schema}/{volume}/{user_id}/{session_id}"

    def to_context_message(self) -> str:
        """Convert to system message for agent context injection."""
        import json as _json

        parts: list[str] = []

        if self.selected_tables:
            parts.append(
                f"Selected tables: {', '.join(table.uc_table for table in self.selected_tables)}"
            )

        if self.filters:
            parts.append(f"Pre-applied filters: {_json.dumps(self.filters)}")

        if self.user_role:
            parts.append(f"User role: {self.user_role}")

        if self.metadata:
            parts.append(f"Additional context: {_json.dumps(self.metadata)}")

        if self.image_volume_path:
            parts.append(f"Image volume path: {self.image_volume_path}")

        return "\n".join(parts) if parts else ""
