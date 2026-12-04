from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    app_name: str = "TraceRCA AI"
    app_version: str = "0.1.0"
    debug: bool = True

    database_url: str = (
        "postgresql+asyncpg://postgres:postgres@localhost:5432/tracerca"
    )

    redis_url: str = "redis://localhost:6379/0"

    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_username: str = "neo4j"
    neo4j_password: str

    otel_service_name: str = "tracerca-api"
    otel_exporter_otlp_endpoint: str = "http://localhost:4317"
    otel_receiver_enabled: bool = False

    # Ollama healing reasoner configuration
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:3b"
    ollama_enabled: bool = False
    ollama_timeout_seconds: float = Field(
        default=60.0, gt=0, le=300
    )

    # Local remediation authentication
    local_remediation_operator_id: str = ""
    local_remediation_token_sha256: str = ""

    # External service recovery client configuration
    order_service_base_url: str | None = None
    order_service_recovery_token: SecretStr | None = None
    payment_service_base_url: str | None = None
    payment_service_recovery_token: SecretStr | None = None

    recovery_service_connect_timeout_seconds: float = Field(default=3.0, gt=0, le=30)
    recovery_service_read_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    recovery_service_write_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    recovery_service_pool_timeout_seconds: float = Field(default=3.0, gt=0, le=30)

    # Supabase trusted authentication configuration
    supabase_url: str | None = None
    supabase_jwt_issuer: str | None = None
    supabase_jwt_audience: str = "authenticated"
    supabase_jwks_url: str | None = None
    supabase_remediation_operator_ids: str | None = None

    log_level: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return the cached application settings."""
    return Settings()


settings = get_settings()

