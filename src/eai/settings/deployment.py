"""Deployment settings: secrets and deployment-dependent values from .env / the environment."""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class DeploymentSettings(BaseSettings):
    """Secrets and deployment-dependent values — sourced from .env /
    real environment variables. Field names match the existing
    .env/.env.example variable names exactly, so no renaming is
    needed anywhere else in the codebase.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    app_env: str = Field(default="development", alias="APP_ENV")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    ollama_host: str = Field(default="http://localhost:11434", alias="OLLAMA_HOST")

    cloudflare_account_id: str = Field(default="", alias="CLOUDFLARE_ACCOUNT_ID")
    cloudflare_api_token: str = Field(default="", alias="CLOUDFLARE_API_TOKEN")

    chroma_host: str = Field(default="chroma", alias="CHROMA_HOST")
    chroma_port: int = Field(default=8000, alias="CHROMA_PORT")

    qdrant_host: str = Field(default="qdrant", alias="QDRANT_HOST")
    qdrant_port: int = Field(default=6333, alias="QDRANT_PORT")

    pgvector_host: str = Field(default="pgvector", alias="PGVECTOR_HOST")
    pgvector_port: int = Field(default=5432, alias="PGVECTOR_PORT")
    pgvector_user: str = Field(default="capstone", alias="PGVECTOR_USER")
    pgvector_password: str = Field(default="", alias="PGVECTOR_PASSWORD")
    pgvector_db: str = Field(default="capstone_vectors", alias="PGVECTOR_DB")
