"""SQLAlchemy persistence for users, Microsoft connections, and sessions."""

import hmac
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    delete,
    select,
    update,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.auth.ports import MicrosoftIdentity
from app.auth.schemas import CurrentSession, CurrentUser
from app.database import Base, Database


class UserRow(Base):
    """Stable Microsoft identity authenticated by Invoice Review."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    microsoft_issuer: Mapped[str] = mapped_column(String(255))
    microsoft_subject: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(320), index=True)
    display_name: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint(
            "microsoft_issuer",
            "microsoft_subject",
            name="uq_users_microsoft_identity",
        ),
    )


class MicrosoftConnectionRow(Base):
    """Encrypted delegated MSAL state for one authenticated user."""

    __tablename__ = "microsoft_connections"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    home_account_id: Mapped[str] = mapped_column(String(255))
    encrypted_token_cache: Mapped[str] = mapped_column(Text)
    granted_scopes: Mapped[str] = mapped_column(Text)
    connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    requires_reconnect: Mapped[bool] = mapped_column(Boolean, default=False)


class OAuthLoginTransactionRow(Base):
    """Encrypted, expiring, one-use authorization-code flow."""

    __tablename__ = "oauth_login_transactions"

    id_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    encrypted_auth_flow: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ApplicationSessionRow(Base):
    """Hashed application and CSRF credentials for one browser session."""

    __tablename__ = "application_sessions"

    id_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    csrf_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuthRepository:
    """Own all SQLite access for authentication state."""

    def __init__(self, database: Database) -> None:
        self._sessions = database.sessions

    def create_login_transaction(
        self,
        *,
        id_hash: str,
        encrypted_auth_flow: str,
        expires_at: datetime,
    ) -> None:
        with self._sessions.begin() as session:
            session.add(
                OAuthLoginTransactionRow(
                    id_hash=id_hash,
                    encrypted_auth_flow=encrypted_auth_flow,
                    expires_at=expires_at,
                    used_at=None,
                )
            )

    def consume_login_transaction(self, id_hash: str, now: datetime) -> str | None:
        """Atomically consume one valid transaction and return its encrypted flow."""

        with self._sessions.begin() as session:
            return session.execute(
                update(OAuthLoginTransactionRow)
                .where(
                    OAuthLoginTransactionRow.id_hash == id_hash,
                    OAuthLoginTransactionRow.used_at.is_(None),
                    OAuthLoginTransactionRow.expires_at > now,
                )
                .values(used_at=now)
                .returning(OAuthLoginTransactionRow.encrypted_auth_flow)
            ).scalar_one_or_none()

    def complete_login(
        self,
        *,
        identity: MicrosoftIdentity,
        email: str,
        encrypted_token_cache: str,
        session_hash: str,
        csrf_hash: str,
        prior_session_hash: str | None,
        session_expires_at: datetime,
        now: datetime,
    ) -> CurrentUser:
        """Atomically upsert identity/connection and create a browser session."""

        with self._sessions.begin() as session:
            user = session.scalar(
                select(UserRow).where(
                    UserRow.microsoft_issuer == identity.issuer,
                    UserRow.microsoft_subject == identity.subject,
                )
            )
            if user is None:
                user = UserRow(
                    id=str(uuid4()),
                    microsoft_issuer=identity.issuer,
                    microsoft_subject=identity.subject,
                    email=email,
                    display_name=identity.display_name,
                    created_at=now,
                    updated_at=now,
                )
                session.add(user)
                session.flush()
            else:
                user.email = email
                user.display_name = identity.display_name
                user.updated_at = now

            connection = session.get(MicrosoftConnectionRow, user.id)
            if connection is None:
                connection = MicrosoftConnectionRow(
                    user_id=user.id,
                    home_account_id=identity.home_account_id,
                    encrypted_token_cache=encrypted_token_cache,
                    granted_scopes=" ".join(identity.granted_scopes),
                    connected_at=now,
                    updated_at=now,
                    requires_reconnect=False,
                )
                session.add(connection)
            else:
                connection.home_account_id = identity.home_account_id
                connection.encrypted_token_cache = encrypted_token_cache
                connection.granted_scopes = " ".join(identity.granted_scopes)
                connection.updated_at = now
                connection.requires_reconnect = False

            if prior_session_hash is not None:
                prior_session = session.get(ApplicationSessionRow, prior_session_hash)
                if prior_session is not None and prior_session.revoked_at is None:
                    prior_session.revoked_at = now

            session.add(
                ApplicationSessionRow(
                    id_hash=session_hash,
                    user_id=user.id,
                    csrf_hash=csrf_hash,
                    created_at=now,
                    expires_at=session_expires_at,
                    revoked_at=None,
                )
            )
            return _to_user(user)

    def get_session(
        self,
        *,
        session_hash: str,
        csrf_hash: str,
        now: datetime,
    ) -> CurrentSession | None:
        with self._sessions() as session:
            row = session.get(ApplicationSessionRow, session_hash)
            if (
                row is None
                or row.revoked_at is not None
                or _as_utc(row.expires_at) <= now
                or not hmac.compare_digest(row.csrf_hash, csrf_hash)
            ):
                return None
            user = session.get(UserRow, row.user_id)
            if user is None:
                return None
            return CurrentSession(
                user=_to_user(user),
                csrf_token="",
                expires_at=_as_utc(row.expires_at),
            )

    def revoke_session(self, session_hash: str, now: datetime) -> None:
        with self._sessions.begin() as session:
            row = session.get(ApplicationSessionRow, session_hash)
            if row is not None and row.revoked_at is None:
                row.revoked_at = now

    def cleanup(self, now: datetime) -> None:
        """Opportunistically remove expired ephemeral authentication state."""

        with self._sessions.begin() as session:
            session.execute(
                delete(OAuthLoginTransactionRow).where(
                    OAuthLoginTransactionRow.expires_at <= now
                )
            )
            session.execute(
                delete(ApplicationSessionRow).where(
                    ApplicationSessionRow.expires_at <= now
                )
            )


def _to_user(row: UserRow) -> CurrentUser:
    return CurrentUser(id=row.id, email=row.email, display_name=row.display_name)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
