from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Server-only configuration. Blank optional settings count as absent."""

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    database_url: str = "sqlite:///./dataguard.db"
    schedule_enabled: bool = False
    cors_origins: list[str] = ["http://127.0.0.1:5173", "http://localhost:5173"]
    upload_limit_bytes: int = Field(default=50 * 1024 * 1024, gt=0)
    databricks_host: str | None = None
    databricks_config_profile: str | None = None
    databricks_token: SecretStr | None = None
    databricks_client_id: str | None = None
    databricks_client_secret: SecretStr | None = None
    databricks_http_path: str | None = None
    databricks_warehouse_id: str | None = None
    databricks_catalog: str | None = None
    databricks_bronze_schema: str | None = None
    databricks_silver_schema: str | None = None
    databricks_gold_schema: str | None = None
    databricks_quarantine_schema: str | None = None
    databricks_volume: str | None = None
    databricks_job_id: int | None = Field(default=None, gt=0)

    @field_validator("databricks_host")
    @classmethod
    def workspace_origin(cls, value: str | None) -> str | None:
        if value:
            url = urlsplit(value)
            if (url.scheme!="https" or not url.hostname or url.username or url.password
                    or url.query or url.fragment or url.path not in ("","/")):
                raise ValueError("Expected an HTTPS workspace origin")
        return value
