"""Delegated device-code authentication with persistent token caching."""

from __future__ import annotations

import os
import tempfile
from datetime import datetime
from pathlib import Path

from azure.identity import (
    AuthenticationRecord,
    DeviceCodeCredential,
    TokenCachePersistenceOptions,
)

from .config import Settings


DEVICE_LOGIN_URL = "https://microsoft.com/devicelogin"
DEFAULT_AUTH_RECORD_PATH = (
    Path(__file__).resolve().parent.parent / ".state" / "authentication-record.json"
)


class AuthenticationRecordStore:
    """Persist Azure Identity's non-secret account selector with private permissions."""

    def __init__(self, path: Path = DEFAULT_AUTH_RECORD_PATH) -> None:
        self.path = path

    def load(self) -> AuthenticationRecord | None:
        if not self.path.exists():
            return None
        try:
            return AuthenticationRecord.deserialize(
                self.path.read_text(encoding="utf-8")
            )
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise RuntimeError(
                f"Authentication record is invalid: {self.path}. "
                "Run login to replace it."
            ) from error

    def save(self, record: AuthenticationRecord) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle, temporary_name = tempfile.mkstemp(
            dir=self.path.parent, prefix=f".{self.path.name}.", text=True
        )
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as temporary_file:
                os.fchmod(temporary_file.fileno(), 0o600)
                temporary_file.write(record.serialize())
                temporary_file.write("\n")
            os.replace(temporary_name, self.path)
        except Exception:
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass
            raise


def device_code_prompt(
    verification_uri: str, user_code: str, expires_on: datetime
) -> None:
    """Show the verification URL returned by Microsoft for this exact flow."""

    print(
        f"Open {verification_uri or DEVICE_LOGIN_URL} in a browser and enter "
        f"code {user_code}. "
        f"The code expires at {expires_on:%H:%M UTC}."
    )


def build_credential(
    settings: Settings,
    authentication_record: AuthenticationRecord | None = None,
) -> DeviceCodeCredential:
    """Create a public-client credential that reuses tokens from the OS cache."""

    cache_options = TokenCachePersistenceOptions(
        name=f"{settings.token_cache_name}-{settings.client_id[:8]}",
        allow_unencrypted_storage=settings.allow_unencrypted_token_cache,
    )
    return DeviceCodeCredential(
        client_id=settings.client_id,
        tenant_id=settings.tenant_id,
        prompt_callback=device_code_prompt,
        cache_persistence_options=cache_options,
        authentication_record=authentication_record,
    )
