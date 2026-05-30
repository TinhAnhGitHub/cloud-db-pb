from pydantic_settings import BaseSettings, SettingsConfigDict


class AppConfig(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    databricks_host: str = ""
    databricks_token: str = ""
    uc_catalog: str = ""
    uc_schema: str = ""
    uc_volume: str = ""
    agent_endpoint_name: str = ""
    ingestion_job_id: str = ""
    warehouse_id: str = ""
    log_level: str = "DEBUG"
    debug: bool = False

    def missing_required_fields(self) -> list[str]:
        """Return the config fields that are still unset."""

        required_fields = [
            "databricks_host",
            "uc_catalog",
            "uc_schema",
            "uc_volume",
            "agent_endpoint_name",
            "ingestion_job_id",
            "warehouse_id",
        ]
        return [field for field in required_fields if not getattr(self, field)]


settings = AppConfig()
