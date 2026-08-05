"""Provider-independent Microsoft identity interfaces."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class LoginChallenge:
    """Opaque provider flow plus the browser destination for one login."""

    authorization_uri: str
    serialized_flow: str


@dataclass(frozen=True, slots=True)
class MicrosoftIdentity:
    """Normalized successful Microsoft login with a serializable token cache."""

    issuer: str
    subject: str
    email_candidates: tuple[str, ...]
    display_name: str
    home_account_id: str
    serialized_token_cache: str
    granted_scopes: tuple[str, ...]


class MicrosoftIdentityProvider(Protocol):
    """Initiate and complete one confidential Microsoft web login."""

    def initiate_login(self, state: str) -> LoginChallenge:
        """Return a provider flow and the authorization destination."""

    def complete_login(
        self,
        serialized_flow: str,
        callback_parameters: dict[str, str],
    ) -> MicrosoftIdentity:
        """Complete a stored flow and return a normalized signed-in identity."""


class MicrosoftIdentityError(RuntimeError):
    """Safe provider failure that contains no Microsoft credentials."""


class MicrosoftLoginCancelled(MicrosoftIdentityError):
    """The user cancelled or denied the Microsoft authorization request."""
