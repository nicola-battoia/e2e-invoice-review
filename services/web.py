"""Password-protected, single-container entrypoint for Azure deployment."""

from __future__ import annotations

import hashlib
import hmac
import html
import time
from pathlib import Path
from urllib.parse import unquote, urlencode, urlsplit

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from app.config import get_deployment_settings
from app.main import create_app

_SESSION_COOKIE = "invoice_review_session"
_SESSION_LIFETIME_SECONDS = 8 * 60 * 60
_PUBLIC_PATHS = frozenset({"/health", "/login"})
_FRONTEND_DIRECTORY = Path(__file__).resolve().parents[1] / "frontend" / "dist"
_SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000",
    "X-Content-Type-Options": "nosniff",
}


def _load_authentication_secrets() -> tuple[bytes, bytes]:
    settings = get_deployment_settings()
    password = settings.password.get_secret_value().encode()
    session_secret = settings.session_secret.get_secret_value().encode()
    password_digest = hashlib.sha256(password).digest()
    signing_key = hmac.digest(session_secret, password, "sha256")
    return password_digest, signing_key


_PASSWORD_DIGEST, _SIGNING_KEY = _load_authentication_secrets()

if not (_FRONTEND_DIRECTORY / "index.html").is_file():
    raise RuntimeError(
        f"Compiled frontend not found at {_FRONTEND_DIRECTORY}. "
        "Build it before starting services.web."
    )


app = create_app()


@app.middleware("http")
async def require_deployment_session(request: Request, call_next) -> Response:
    """Require a valid signed cookie everywhere except health and login."""

    if request.url.path in _PUBLIC_PATHS or _valid_session(
        request.cookies.get(_SESSION_COOKIE)
    ):
        response = await call_next(request)
        for header, value in _SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        return response

    if request.url.path.startswith("/api"):
        return JSONResponse(
            status_code=401,
            content={"detail": "Authentication required."},
            headers=_SECURITY_HEADERS,
        )

    login_query = urlencode({"next": _request_target(request)})
    response = RedirectResponse(url=f"/login?{login_query}", status_code=303)
    response.headers.update(_SECURITY_HEADERS)
    return response


@app.get("/login", response_class=HTMLResponse, include_in_schema=False)
def login_page(next: str = "/") -> HTMLResponse:
    """Render the deliberately small password-only login page."""

    return _login_response(next_path=_safe_next_path(next), show_error=False)


@app.post("/login", response_class=HTMLResponse, include_in_schema=False)
async def log_in(request: Request) -> Response:
    """Validate the shared password and issue a signed, expiring cookie."""

    form = await request.form()
    password = form.get("password")
    next_path = _safe_next_path(form.get("next"))

    supplied_digest = (
        hashlib.sha256(password.encode()).digest() if isinstance(password, str) else b""
    )
    if not hmac.compare_digest(supplied_digest, _PASSWORD_DIGEST):
        return _login_response(next_path=next_path, show_error=True, status_code=401)

    response = RedirectResponse(url=next_path, status_code=303)
    response.set_cookie(
        key=_SESSION_COOKIE,
        value=_new_session(),
        max_age=_SESSION_LIFETIME_SECONDS,
        secure=True,
        httponly=True,
        samesite="strict",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/logout", include_in_schema=False)
def log_out() -> RedirectResponse:
    """Clear the deployment session and return to the login page."""

    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie(
        key=_SESSION_COOKIE,
        secure=True,
        httponly=True,
        samesite="strict",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"
    return response


def _new_session() -> str:
    expires_at = int(time.time()) + _SESSION_LIFETIME_SECONDS
    payload = str(expires_at).encode()
    signature = hmac.new(_SIGNING_KEY, payload, hashlib.sha256).hexdigest()
    return f"{expires_at}.{signature}"


def _valid_session(token: str | None) -> bool:
    if token is None:
        return False

    try:
        expires_text, supplied_signature = token.split(".", maxsplit=1)
        expires_at = int(expires_text)
    except (TypeError, ValueError):
        return False

    if expires_at <= int(time.time()):
        return False

    payload = expires_text.encode()
    expected_signature = hmac.new(_SIGNING_KEY, payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(supplied_signature, expected_signature)


def _request_target(request: Request) -> str:
    target = request.url.path
    if request.url.query:
        target = f"{target}?{request.url.query}"
    return _safe_next_path(target)


def _safe_next_path(value: object) -> str:
    if not isinstance(value, str):
        return "/"
    parsed = urlsplit(value)
    if parsed.scheme or parsed.netloc:
        return "/"

    decoded = value
    while True:
        decoded_value = unquote(decoded)
        if decoded_value == decoded:
            break
        decoded = decoded_value

    if not decoded.startswith("/") or decoded.startswith("//") or "\\" in decoded:
        return "/"
    if any(ord(character) < 32 for character in decoded):
        return "/"
    return value


def _login_response(
    *,
    next_path: str,
    show_error: bool,
    status_code: int = 200,
) -> HTMLResponse:
    escaped_next = html.escape(next_path, quote=True)
    error_message = (
        '<p class="error" role="alert">That password is not correct.</p>'
        if show_error
        else ""
    )
    content = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Invoice Review sign in</title>
    <style>
      :root {{ color-scheme: light; font-family: Inter, ui-sans-serif, system-ui, sans-serif; }}
      body {{
        margin: 0; min-height: 100vh; display: grid; place-items: center;
        background: #f4f6f8; color: #17212b;
      }}
      main {{
        width: min(24rem, calc(100% - 2rem)); box-sizing: border-box; padding: 2rem;
        background: white; border: 1px solid #dce2e8; border-radius: 1rem;
        box-shadow: 0 1rem 3rem rgb(23 33 43 / 10%);
      }}
      h1 {{ margin: 0 0 0.5rem; font-size: 1.5rem; }}
      p {{ margin: 0 0 1.5rem; color: #52606d; line-height: 1.5; }}
      label {{ display: block; margin-bottom: 0.5rem; font-weight: 650; }}
      input {{
        width: 100%; box-sizing: border-box; padding: 0.75rem;
        border: 1px solid #aeb8c2; border-radius: 0.5rem; font: inherit;
      }}
      input:focus {{ outline: 3px solid #b8dcff; border-color: #1769aa; }}
      button {{
        width: 100%; margin-top: 1rem; padding: 0.8rem; border: 0;
        border-radius: 0.5rem; background: #1769aa; color: white;
        font: inherit; font-weight: 700; cursor: pointer;
      }}
      button:hover {{ background: #0f578f; }}
      .error {{ margin: 0 0 1rem; color: #a12622; font-weight: 650; }}
    </style>
  </head>
  <body>
    <main>
      <h1>Invoice Review</h1>
      <p>Enter the shared test password to continue.</p>
      {error_message}
      <form method="post" action="/login">
        <input type="hidden" name="next" value="{escaped_next}" />
        <label for="password">Password</label>
        <input id="password" name="password" type="password"
               autocomplete="current-password" required autofocus />
        <button type="submit">Continue</button>
      </form>
    </main>
  </body>
</html>"""
    return HTMLResponse(
        content=content,
        status_code=status_code,
        headers={
            **_SECURITY_HEADERS,
            "Content-Security-Policy": (
                "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
                "base-uri 'none'; frame-ancestors 'none'"
            ),
            "X-Frame-Options": "DENY",
        },
    )


app.mount("/", StaticFiles(directory=_FRONTEND_DIRECTORY, html=True), name="frontend")
