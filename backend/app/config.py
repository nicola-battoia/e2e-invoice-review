"""Application configuration boundaries."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from pydantic import Field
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


@lru_cache
def get_settings() -> Settings:
    """Load and cache the application settings once per process."""

    return Settings()
