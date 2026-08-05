"""Configuration loading and validation."""

from __future__ import annotations

import configparser
import os
import re
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID


DEFAULT_CONFIG_DIR = Path(__file__).resolve().parent.parent
ENV_PREFIX = "MSGRAPH_"


@dataclass(frozen=True)
class Settings:
    """Settings required by the delegated Microsoft Graph client."""

    client_id: str
    tenant_id: str
    scopes: tuple[str, ...]
    token_cache_name: str = "msgraph-outlook-inbox"
    allow_unencrypted_token_cache: bool = False


def _as_bool(value: str, setting_name: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off", ""}:
        return False
    raise RuntimeError(f"{setting_name} must be true or false")


def _configured_value(section: configparser.SectionProxy, name: str) -> str:
    snake_name = re.sub(r"(?<!^)(?=[A-Z])", "_", name).upper()
    env_name = f"{ENV_PREFIX}{snake_name}"
    return os.getenv(env_name, section.get(name, "")).strip()


def load_settings(config_dir: Path | None = None) -> Settings:
    """Load base and ignored local configuration, then apply environment overrides."""

    config_dir = config_dir or DEFAULT_CONFIG_DIR
    parser = configparser.ConfigParser()
    loaded = parser.read([config_dir / "config.cfg", config_dir / "config.dev.cfg"])

    if not loaded or not parser.has_section("azure"):
        raise RuntimeError(
            f"Missing [azure] configuration in {config_dir / 'config.cfg'} or "
            f"{config_dir / 'config.dev.cfg'}"
        )

    azure = parser["azure"]
    client_id = _configured_value(azure, "clientId")
    tenant_id = _configured_value(azure, "tenantId")
    scope_value = _configured_value(azure, "graphUserScopes")
    token_cache_name = _configured_value(azure, "tokenCacheName")
    allow_unencrypted = _configured_value(azure, "allowUnencryptedTokenCache")

    missing = [
        name
        for name, value in (
            ("clientId", client_id),
            ("tenantId", tenant_id),
            ("graphUserScopes", scope_value),
        )
        if not value
    ]
    if missing:
        raise RuntimeError(f"Missing Azure setting(s): {', '.join(missing)}")

    try:
        UUID(client_id)
    except ValueError as error:
        raise RuntimeError(
            "clientId must be the Application (client) ID from the Microsoft Entra app "
            "registration. Run scripts/provision-app.sh first."
        ) from error

    scopes = tuple(dict.fromkeys(scope_value.split()))
    if "User.Read" not in scopes:
        raise RuntimeError("graphUserScopes must include User.Read")
    if not {"Mail.Read", "Mail.ReadWrite"}.intersection(scopes):
        raise RuntimeError("graphUserScopes must include Mail.Read or Mail.ReadWrite")

    return Settings(
        client_id=client_id,
        tenant_id=tenant_id,
        scopes=scopes,
        token_cache_name=token_cache_name or "msgraph-outlook-inbox",
        allow_unencrypted_token_cache=_as_bool(
            allow_unencrypted, "allowUnencryptedTokenCache"
        ),
    )
