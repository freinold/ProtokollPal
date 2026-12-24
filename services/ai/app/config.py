"""Environment-backed settings for the AI service.

The nested settings classes use their own environment prefixes, so the usual
``MISTRAL_API_KEY``, ``POSTGRES_DSN`` and ``RUSTFS_ENDPOINT`` variables work
without a custom parser. The top-level settings also accept nested values with
a double underscore (for example ``MISTRAL__API_KEY``).
"""

from functools import lru_cache
from typing import Literal

from pydantic import AnyHttpUrl, Field, PostgresDsn, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
Environment = Literal["development", "test", "production"]


class MistralSettings(BaseSettings):
    """Configuration for the Mistral HTTP API boundary."""

    model_config = SettingsConfigDict(
        env_prefix="MISTRAL_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    api_key: SecretStr = SecretStr("")
    base_url: AnyHttpUrl = AnyHttpUrl("https://api.mistral.ai/v1")
    model: str = Field(default="mistral-large-latest", min_length=1)
    timeout_seconds: float = Field(default=30.0, gt=0, le=300)

    @property
    def is_configured(self) -> bool:
        """Return whether a key is present without making a remote call."""

        return bool(self.api_key.get_secret_value())


class PostgresSettings(BaseSettings):
    """PostgreSQL configuration reserved for the persistence adapter."""

    model_config = SettingsConfigDict(
        env_prefix="POSTGRES_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    dsn: PostgresDsn = PostgresDsn("postgresql://postgres:postgres@localhost:5432/protokollpal")
    pool_size: int = Field(default=5, ge=1, le=100)


class RustFSSettings(BaseSettings):
    """RustFS/S3-compatible object-storage configuration."""

    model_config = SettingsConfigDict(
        env_prefix="RUSTFS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    endpoint: AnyHttpUrl = AnyHttpUrl("http://localhost:9000")
    access_key: SecretStr = SecretStr("")
    secret_key: SecretStr = SecretStr("")
    bucket: str = Field(default="protokollpal", min_length=1)
    region: str = Field(default="us-east-1", min_length=1)

    @property
    def is_configured(self) -> bool:
        """Return whether both object-storage credentials are present."""

        return bool(self.access_key.get_secret_value() and self.secret_key.get_secret_value())


class Settings(BaseSettings):
    """Top-level application settings.

    No connection is opened while settings are constructed. PostgreSQL and
    RustFS values are configuration boundaries for later adapters, not health
    checks that unexpectedly perform network I/O.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )

    app_name: str = Field(default="ProtokollPal AI", min_length=1)
    environment: Environment = "development"
    log_level: LogLevel = "INFO"
    api_v1_prefix: str = "/api/v1"
    mistral: MistralSettings = Field(default_factory=MistralSettings)
    postgres: PostgresSettings = Field(default_factory=PostgresSettings)
    rustfs: RustFSSettings = Field(default_factory=RustFSSettings)

    @field_validator("api_v1_prefix")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        """Keep route joining predictable and reject a root-only prefix."""

        normalized = value.rstrip("/")
        if not normalized.startswith("/") or normalized == "":
            raise ValueError("api_v1_prefix must be an absolute, non-root path")
        return normalized


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings instance."""

    return Settings()
