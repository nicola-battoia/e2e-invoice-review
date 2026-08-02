"""Application configuration boundaries."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIRECTORY = Path(__file__).resolve().parents[1]


@dataclass(frozen=True, slots=True)
class AppConfig:
    """Fixed Northstar tutorial policy that is not environment-specific."""

    expected_customer_name: str = "Northstar Facilities B.V."
    expected_customer_vat_id: str = "NL00449544B01"
    min_field_confidence: float = 0.80
    max_upload_bytes: int = 4 * 1024 * 1024
    data_directory: Path = BACKEND_DIRECTORY / "data"

    @property
    def database_path(self) -> Path:
        """Return the local SQLite database path."""

        return self.data_directory / "invoice-review.sqlite3"

    @property
    def upload_directory(self) -> Path:
        """Return the private local upload directory."""

        return self.data_directory / "uploads"


APP_CONFIG = AppConfig()


class Settings(BaseSettings):
    """Settings for the local Invoice Review application."""

    model_config = SettingsConfigDict(env_file=BACKEND_DIRECTORY / ".env", extra="ignore")

    document_intelligence_endpoint: str = Field(
        validation_alias="AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT",
    )
    document_intelligence_key: str = Field(
        validation_alias="AZURE_DOCUMENT_INTELLIGENCE_KEY",
    )
    azure_openai_endpoint: str = Field(
        validation_alias="AZURE_OPENAI_ENDPOINT",
    )
    azure_openai_deployment: str = Field(
        validation_alias="AZURE_OPENAI_DEPLOYMENT",
    )
    azure_openai_api_key: str = Field(
        validation_alias="AZURE_OPENAI_API_KEY",
    )


class DeploymentSettings(BaseSettings):
    """Secrets used only by the password-protected container entrypoint."""

    model_config = SettingsConfigDict(env_file=BACKEND_DIRECTORY / ".env", extra="ignore")

    password: SecretStr = Field(
        validation_alias="INVOICE_REVIEW_PASSWORD",
    )
    session_secret: SecretStr = Field(
        validation_alias="INVOICE_REVIEW_SESSION_SECRET",
    )

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: SecretStr) -> SecretStr:
        """Reject weak shared passwords before the deployment app starts."""

        if len(value.get_secret_value()) < 16:
            raise ValueError("INVOICE_REVIEW_PASSWORD must be at least 16 characters.")
        return value

    @field_validator("session_secret")
    @classmethod
    def validate_session_secret(cls, value: SecretStr) -> SecretStr:
        """Require enough entropy for signing deployment session cookies."""

        if len(value.get_secret_value()) < 32:
            raise ValueError("INVOICE_REVIEW_SESSION_SECRET must be at least 32 characters.")
        return value


@lru_cache
def get_settings() -> Settings:
    """Load and cache the application settings once per process."""

    return Settings()


@lru_cache
def get_deployment_settings() -> DeploymentSettings:
    """Load and cache the container-only authentication settings."""

    return DeploymentSettings()
