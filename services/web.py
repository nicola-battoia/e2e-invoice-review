"""Single-container entrypoint serving the public login shell and protected API."""

from pathlib import Path

from fastapi import Request
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

from app.main import create_app

_FRONTEND_DIRECTORY = Path(__file__).resolve().parents[1] / "frontend" / "dist"
_SECURITY_HEADERS = {
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
}

if not (_FRONTEND_DIRECTORY / "index.html").is_file():
    raise RuntimeError(
        f"Compiled frontend not found at {_FRONTEND_DIRECTORY}. "
        "Build it before starting services.web."
    )

app = create_app(docs_enabled=False)


@app.middleware("http")
async def add_deployment_security_headers(request: Request, call_next) -> Response:
    """Apply browser hardening without treating static assets as authenticated."""

    response = await call_next(request)
    for header, value in _SECURITY_HEADERS.items():
        response.headers.setdefault(header, value)
    if request.url.path.startswith("/api"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


app.mount("/", StaticFiles(directory=_FRONTEND_DIRECTORY, html=True), name="frontend")
