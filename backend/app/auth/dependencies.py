"""FastAPI dependencies for sessions, users, and CSRF protection."""

from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status

from app.auth.schemas import CurrentSession, CurrentUser
from app.auth.service import (
    AccessDeniedError,
    AuthService,
    InvalidCsrfError,
    InvalidSessionError,
)

SESSION_COOKIE_NAME = "invoice_review_session"
CSRF_COOKIE_NAME = "invoice_review_csrf"
LOGIN_COOKIE_NAME = "invoice_review_login"


def get_auth_service(request: Request) -> AuthService:
    """Resolve the application-scoped authentication service."""

    return request.app.state.auth_service


AuthServiceDependency = Annotated[AuthService, Depends(get_auth_service)]


def get_current_session(
    request: Request,
    service: AuthServiceDependency,
) -> CurrentSession:
    """Resolve and validate the current application session."""

    try:
        return service.get_session(
            request.cookies.get(SESSION_COOKIE_NAME),
            request.cookies.get(CSRF_COOKIE_NAME),
        )
    except AccessDeniedError as error:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(error)) from error
    except InvalidSessionError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(error),
        ) from error


CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]


def get_current_user(current: CurrentSessionDependency) -> CurrentUser:
    """Return the stable application user for a protected route."""

    return current.user


CurrentUserDependency = Annotated[CurrentUser, Depends(get_current_user)]


def require_csrf(
    request: Request,
    current: CurrentSessionDependency,
    service: AuthServiceDependency,
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> None:
    """Validate the CSRF header and request origin for a mutation."""

    try:
        service.require_csrf(
            current=current,
            supplied_token=x_csrf_token,
            origin=request.headers.get("Origin"),
        )
    except InvalidCsrfError as error:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(error)) from error
