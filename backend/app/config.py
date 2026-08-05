"""Application configuration boundaries."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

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

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIRECTORY / ".env",
        extra="ignore",
        populate_by_name=True,
    )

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


class AuthSettings(BaseSettings):
    """Validated Microsoft login and application-session configuration."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIRECTORY / ".env",
        extra="ignore",
        populate_by_name=True,
    )

    microsoft_client_id: str = Field(validation_alias="MICROSOFT_CLIENT_ID")
    microsoft_client_secret: SecretStr = Field(
        validation_alias="MICROSOFT_CLIENT_SECRET"
    )
    microsoft_authority: str = Field(
        default="https://login.microsoftonline.com/consumers",
        validation_alias="MICROSOFT_AUTHORITY",
    )
    microsoft_redirect_uri: str = Field(validation_alias="MICROSOFT_REDIRECT_URI")
    microsoft_login_scopes_value: str = Field(
        default="User.Read Mail.Send",
        validation_alias="MICROSOFT_LOGIN_SCOPES",
    )
    microsoft_allowed_emails_value: str = Field(
        validation_alias="MICROSOFT_ALLOWED_EMAILS"
    )
    microsoft_token_encryption_key: SecretStr = Field(
        validation_alias="MICROSOFT_TOKEN_ENCRYPTION_KEY"
    )
    frontend_base_url: str = Field(validation_alias="FRONTEND_BASE_URL")
    session_cookie_secure: bool = Field(
        default=False,
        validation_alias="SESSION_COOKIE_SECURE",
    )
    session_ttl_seconds: int = Field(
        default=8 * 60 * 60,
        ge=300,
        le=24 * 60 * 60,
        validation_alias="SESSION_TTL_SECONDS",
    )

    @field_validator("microsoft_client_id")
    @classmethod
    def validate_client_id(cls, value: str) -> str:
        """Require the Application client ID from the Entra registration."""

        try:
            UUID(value)
        except ValueError as error:
            raise ValueError("MICROSOFT_CLIENT_ID must be a UUID.") from error
        return value

    @field_validator("microsoft_client_secret")
    @classmethod
    def validate_client_secret(cls, value: SecretStr) -> SecretStr:
        """Reject an empty confidential-client credential."""

        if not value.get_secret_value().strip():
            raise ValueError("MICROSOFT_CLIENT_SECRET cannot be empty.")
        return value

    @field_validator("microsoft_authority")
    @classmethod
    def validate_authority(cls, value: str) -> str:
        """Keep the personal-account authority exact and inspectable."""

        normalized = value.rstrip("/")
        if normalized != "https://login.microsoftonline.com/consumers":
            raise ValueError("MICROSOFT_AUTHORITY must use the consumers authority.")
        return normalized

    @field_validator("microsoft_redirect_uri", "frontend_base_url")
    @classmethod
    def validate_application_url(cls, value: str) -> str:
        """Require an absolute HTTP(S) URL without query credentials or fragments."""

        normalized = value.strip().rstrip("/")
        parsed = urlsplit(normalized)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Microsoft and frontend URLs must be absolute HTTP(S) URLs.")
        return normalized

    @field_validator("microsoft_login_scopes_value")
    @classmethod
    def parse_login_scopes(cls, value: str) -> str:
        """Accept a space-delimited environment value and enforce minimum scopes."""

        scopes = tuple(dict.fromkeys(value.split()))
        if set(scopes) != {"User.Read", "Mail.Send"}:
            raise ValueError("MICROSOFT_LOGIN_SCOPES must contain only User.Read and Mail.Send.")
        return " ".join(scopes)

    @field_validator("microsoft_allowed_emails_value")
    @classmethod
    def parse_allowed_emails(cls, value: str) -> str:
        """Normalize an exact email allowlist without accepting wildcards."""

        emails = frozenset(item.strip().casefold() for item in value.split(",") if item.strip())
        if not emails:
            raise ValueError("MICROSOFT_ALLOWED_EMAILS cannot be empty.")
        if any(
            "*" in email
            or email.count("@") != 1
            or any(character.isspace() for character in email)
            for email in emails
        ):
            raise ValueError("MICROSOFT_ALLOWED_EMAILS must contain exact email addresses.")
        return ",".join(sorted(emails))

    @field_validator("microsoft_token_encryption_key")
    @classmethod
    def validate_token_encryption_key(cls, value: SecretStr) -> SecretStr:
        """Require a Fernet-compatible key before authentication starts."""

        from cryptography.fernet import Fernet

        try:
            Fernet(value.get_secret_value())
        except (TypeError, ValueError) as error:
            raise ValueError(
                "MICROSOFT_TOKEN_ENCRYPTION_KEY must be a Fernet key."
            ) from error
        return value

    @property
    def frontend_origin(self) -> str:
        """Return the exact scheme/host/port allowed for CORS and CSRF."""

        parsed = urlsplit(self.frontend_base_url)
        return f"{parsed.scheme}://{parsed.netloc}"

    @property
    def microsoft_login_scopes(self) -> tuple[str, ...]:
        """Return the exact delegated scopes passed to MSAL."""

        return tuple(self.microsoft_login_scopes_value.split())

    @property
    def microsoft_allowed_emails(self) -> frozenset[str]:
        """Return exact normalized account addresses admitted by the app."""

        return frozenset(self.microsoft_allowed_emails_value.split(","))


@lru_cache
def get_settings() -> Settings:
    """Load and cache the application settings once per process."""

    return Settings()


@lru_cache
def get_auth_settings() -> AuthSettings:
    """Load and cache the Microsoft authentication settings."""

    return AuthSettings()
