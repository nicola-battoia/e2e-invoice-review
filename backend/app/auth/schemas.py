"""Provider-independent authentication and session schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CurrentUser(BaseModel):
    """Authenticated Microsoft user attached to protected requests."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    email: str
    display_name: str


class CurrentSession(BaseModel):
    """Validated application session including its browser CSRF value."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    user: CurrentUser
    csrf_token: str
    expires_at: datetime


class SessionResponse(BaseModel):
    """Ordinary session state returned to the React login gate."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    user: CurrentUser
    csrf_token: str
    expires_at: datetime


class LoginStart(BaseModel):
    """Service output needed to set a transaction cookie and redirect."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    transaction_token: str
    authorization_uri: str
    max_age_seconds: int


class LoginCompletion(BaseModel):
    """Service output needed to issue application-session cookies."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    session_token: str
    csrf_token: str
    expires_at: datetime
