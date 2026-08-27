"""Environment-based application configuration."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfigurationError(RuntimeError):
    """Raised when application configuration is missing or invalid."""


class Settings(BaseSettings):
    """Application settings loaded from environment variables and a local .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # The deterministic prototype does not require or retain API credentials.
    # A key is optional here and is only validated if the separate LLM client is
    # explicitly constructed.
    openai_api_key: SecretStr | None = Field(
        default=None,
        validation_alias="OPENAI_API_KEY",
    )
    openai_model: str = Field(
        default="gpt-5.6-terra",
        validation_alias="OPENAI_MODEL",
    )
    confidence_threshold: int = Field(
        default=80,
        ge=0,
        le=100,
        validation_alias="CONFIDENCE_THRESHOLD",
    )
    data_dir: Path = Field(default=Path("data"), validation_alias="DATA_DIR")
    policy_dir: Path = Field(
        default=Path("policy_documents"),
        validation_alias="POLICY_DIR",
    )
    benefit_summary_dir: Path = Field(
        default=Path("benefit_summaries"),
        validation_alias="BENEFIT_SUMMARY_DIR",
    )

    @field_validator("openai_model")
    @classmethod
    def validate_model(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("OPENAI_MODEL must not be empty")
        return value.strip()

    @field_validator(
        "data_dir",
        "policy_dir",
        "benefit_summary_dir",
        mode="before",
    )
    @classmethod
    def validate_directory_setting(cls, value: object) -> object:
        if not str(value).strip():
            raise ValueError("directory setting must not be empty")
        return value


@lru_cache
def get_settings() -> Settings:
    """Load and cache settings, raising a clear application-level error."""
    try:
        return Settings()
    except ValidationError as exc:
        raise ConfigurationError(
            "Invalid application configuration. Check required environment "
            "variables and local .env values."
        ) from exc
