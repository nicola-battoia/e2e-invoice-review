"""Microsoft login, allowlist, session, and CSRF orchestration."""

import hashlib
import hmac
import secrets
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from cryptography.fernet import Fernet, InvalidToken

from app.auth.ports import MicrosoftIdentityProvider
from app.auth.repository import AuthRepository
from app.auth.schemas import CurrentSession, LoginCompletion, LoginStart
from app.config import AuthSettings

_LOGIN_TRANSACTION_TTL = timedelta(minutes=10)


class AuthenticationError(RuntimeError):
    """Base class for safe application authentication failures."""


class InvalidLoginFlowError(AuthenticationError):
    """The login transaction is absent, expired, corrupt, or already used."""


class AccessDeniedError(AuthenticationError):
    """The authenticated Microsoft identity is not admitted by configuration."""


class InvalidSessionError(AuthenticationError):
    """The application session is absent, expired, revoked, or incomplete."""


class InvalidCsrfError(AuthenticationError):
    """A state-changing request did not prove same-origin intent."""


class AuthService:
    """Coordinate backend-owned Microsoft login and application sessions."""

    def __init__(
        self,
        *,
        repository: AuthRepository,
        settings: AuthSettings,
        identity_provider_factory: Callable[[], MicrosoftIdentityProvider],
    ) -> None:
        self._repository = repository
        self._settings = settings
        self._identity_provider_factory = identity_provider_factory
        self._cipher = Fernet(settings.microsoft_token_encryption_key.get_secret_value())

    @property
    def cookie_secure(self) -> bool:
        return self._settings.session_cookie_secure

    @property
    def frontend_base_url(self) -> str:
        return self._settings.frontend_base_url

    @property
    def allowed_origin(self) -> str:
        return self._settings.frontend_origin

    @property
    def session_ttl_seconds(self) -> int:
        return self._settings.session_ttl_seconds

    def start_login(self) -> LoginStart:
        """Persist one encrypted MSAL flow and return its opaque browser handle."""

        now = datetime.now(UTC)
        self._repository.cleanup(now)
        transaction_token = secrets.token_urlsafe(32)
        provider_state = secrets.token_urlsafe(32)
        challenge = self._identity_provider_factory().initiate_login(provider_state)
        self._repository.create_login_transaction(
            id_hash=_digest(transaction_token),
            encrypted_auth_flow=self._encrypt(challenge.serialized_flow),
            expires_at=now + _LOGIN_TRANSACTION_TTL,
        )
        return LoginStart(
            transaction_token=transaction_token,
            authorization_uri=challenge.authorization_uri,
            max_age_seconds=int(_LOGIN_TRANSACTION_TTL.total_seconds()),
        )

    def complete_login(
        self,
        transaction_token: str | None,
        callback_parameters: dict[str, str],
        prior_session_token: str | None = None,
    ) -> LoginCompletion:
        """Consume a Microsoft callback and issue an allowlisted app session."""

        if not transaction_token:
            raise InvalidLoginFlowError("The Microsoft login transaction is missing.")
        now = datetime.now(UTC)
        encrypted_flow = self._repository.consume_login_transaction(
            _digest(transaction_token), now
        )
        if encrypted_flow is None:
            raise InvalidLoginFlowError(
                "The Microsoft login transaction expired or was already used."
            )
        serialized_flow = self._decrypt(encrypted_flow)
        identity = self._identity_provider_factory().complete_login(
            serialized_flow,
            callback_parameters,
        )

        email = next(
            (
                normalized
                for candidate in identity.email_candidates
                if (normalized := _normalize_email(candidate))
                in self._settings.microsoft_allowed_emails
            ),
            None,
        )
        if email is None:
            raise AccessDeniedError("This Microsoft account is not allowed to use Invoice Review.")

        session_token = secrets.token_urlsafe(32)
        csrf_token = secrets.token_urlsafe(32)
        expires_at = now + timedelta(seconds=self._settings.session_ttl_seconds)
        self._repository.complete_login(
            identity=identity,
            email=email,
            encrypted_token_cache=self._encrypt(identity.serialized_token_cache),
            session_hash=_digest(session_token),
            csrf_hash=_digest(csrf_token),
            prior_session_hash=(
                _digest(prior_session_token) if prior_session_token is not None else None
            ),
            session_expires_at=expires_at,
            now=now,
        )
        return LoginCompletion(
            session_token=session_token,
            csrf_token=csrf_token,
            expires_at=expires_at,
        )

    def get_session(
        self,
        session_token: str | None,
        csrf_token: str | None,
    ) -> CurrentSession:
        """Validate browser credentials and reapply the current allowlist."""

        if not session_token or not csrf_token:
            raise InvalidSessionError("Authentication is required.")
        now = datetime.now(UTC)
        current = self._repository.get_session(
            session_hash=_digest(session_token),
            csrf_hash=_digest(csrf_token),
            now=now,
        )
        if current is None:
            raise InvalidSessionError("The application session expired or is invalid.")
        if _normalize_email(current.user.email) not in self._settings.microsoft_allowed_emails:
            self._repository.revoke_session(_digest(session_token), now)
            raise AccessDeniedError("This Microsoft account is no longer allowed.")
        return current.model_copy(update={"csrf_token": csrf_token})

    def require_csrf(
        self,
        *,
        current: CurrentSession,
        supplied_token: str | None,
        origin: str | None,
    ) -> None:
        """Require a session-bound header and the exact configured frontend origin."""

        if origin != self.allowed_origin:
            raise InvalidCsrfError("The request origin is not allowed.")
        if supplied_token is None or not hmac.compare_digest(
            supplied_token, current.csrf_token
        ):
            raise InvalidCsrfError("The CSRF token is missing or invalid.")

    def logout(self, session_token: str | None) -> None:
        """Revoke an application session without deleting its Microsoft connection."""

        if session_token:
            self._repository.revoke_session(_digest(session_token), datetime.now(UTC))

    def _encrypt(self, value: str) -> str:
        return self._cipher.encrypt(value.encode()).decode()

    def _decrypt(self, value: str) -> str:
        try:
            return self._cipher.decrypt(value.encode()).decode()
        except (InvalidToken, UnicodeError) as error:
            raise InvalidLoginFlowError("The stored Microsoft login flow is invalid.") from error


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _normalize_email(value: str) -> str:
    return value.strip().casefold()
