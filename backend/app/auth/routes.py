"""HTTP routes for Microsoft login and application sessions."""

from datetime import UTC, datetime
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import RedirectResponse

from app.auth.dependencies import (
    CSRF_COOKIE_NAME,
    LOGIN_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    AuthServiceDependency,
    CurrentSessionDependency,
    require_csrf,
)
from app.auth.ports import MicrosoftIdentityError, MicrosoftLoginCancelled
from app.auth.schemas import SessionResponse
from app.auth.service import AccessDeniedError, InvalidLoginFlowError

router = APIRouter(tags=["authentication"])


@router.get("/api/auth/microsoft/start", include_in_schema=False)
def start_microsoft_login(service: AuthServiceDependency) -> RedirectResponse:
    """Start one backend-owned confidential Microsoft authorization flow."""

    login = service.start_login()
    response = RedirectResponse(login.authorization_uri, status_code=status.HTTP_302_FOUND)
    response.set_cookie(
        key=LOGIN_COOKIE_NAME,
        value=login.transaction_token,
        max_age=login.max_age_seconds,
        secure=service.cookie_secure,
        httponly=True,
        samesite="lax",
        path="/api/auth/microsoft",
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@router.get("/api/auth/microsoft/callback", include_in_schema=False)
def complete_microsoft_login(
    request: Request,
    service: AuthServiceDependency,
) -> RedirectResponse:
    """Complete Microsoft login without exposing provider credentials to React."""

    outcome = "failed"
    completion = None
    try:
        completion = service.complete_login(
            request.cookies.get(LOGIN_COOKIE_NAME),
            dict(request.query_params),
            request.cookies.get(SESSION_COOKIE_NAME),
        )
    except AccessDeniedError:
        outcome = "denied"
    except MicrosoftLoginCancelled:
        outcome = "cancelled"
    except (InvalidLoginFlowError, MicrosoftIdentityError):
        outcome = "failed"

    target = service.frontend_base_url
    if completion is None:
        target = f"{target}/?{urlencode({'auth': outcome})}"
    response = RedirectResponse(target, status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(
        LOGIN_COOKIE_NAME,
        secure=service.cookie_secure,
        httponly=True,
        samesite="lax",
        path="/api/auth/microsoft",
    )
    if completion is not None:
        max_age = max(
            0,
            int((completion.expires_at - datetime.now(UTC)).total_seconds()),
        )
        for name, value in (
            (SESSION_COOKIE_NAME, completion.session_token),
            (CSRF_COOKIE_NAME, completion.csrf_token),
        ):
            response.set_cookie(
                key=name,
                value=value,
                max_age=max_age,
                secure=service.cookie_secure,
                httponly=True,
                samesite="lax",
                path="/api",
            )
    else:
        for name in (SESSION_COOKIE_NAME, CSRF_COOKIE_NAME):
            response.delete_cookie(
                name,
                secure=service.cookie_secure,
                httponly=True,
                samesite="lax",
                path="/api",
            )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@router.get("/api/session", response_model=SessionResponse)
def get_session(
    response: Response,
    current: CurrentSessionDependency,
) -> SessionResponse:
    """Return ordinary user and CSRF state for the React login gate."""

    response.headers["Cache-Control"] = "no-store"
    return SessionResponse(
        user=current.user,
        csrf_token=current.csrf_token,
        expires_at=current.expires_at,
    )


@router.post(
    "/api/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
def logout(request: Request, service: AuthServiceDependency) -> Response:
    """Revoke the current application session and clear browser credentials."""

    service.logout(request.cookies.get(SESSION_COOKIE_NAME))
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    for name in (SESSION_COOKIE_NAME, CSRF_COOKIE_NAME):
        response.delete_cookie(
            name,
            secure=service.cookie_secure,
            httponly=True,
            samesite="lax",
            path="/api",
        )
    response.headers["Cache-Control"] = "no-store"
    return response
