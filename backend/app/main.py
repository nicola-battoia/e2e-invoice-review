"""FastAPI application construction and dependency wiring."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.accounting.routes import router as accounting_router
from app.auth.logging import configure_auth_logging
from app.auth.repository import AuthRepository
from app.auth.routes import router as auth_router
from app.auth.service import AuthService
from app.config import APP_CONFIG, AppConfig, AuthSettings, get_auth_settings
from app.correction_email import CorrectionEmailService, build_correction_email_service
from app.database import Database
from app.invoices.repository import ReviewRepository
from app.invoices.routes import register_review_exception_handlers
from app.invoices.routes import router as reviews_router
from app.invoices.schemas import HealthResponse
from app.invoices.service import ReviewService
from app.pipeline import Pipeline, build_financial_document_pipeline
from app.providers.microsoft_identity import MsalMicrosoftIdentityProvider


def create_app(
    *,
    config: AppConfig = APP_CONFIG,
    pipeline_factory: Callable[[], Pipeline] = build_financial_document_pipeline,
    correction_email_service_factory: Callable[
        [], CorrectionEmailService
    ] = build_correction_email_service,
    auth_settings: AuthSettings | None = None,
    docs_enabled: bool = True,
) -> FastAPI:
    """Build the API while keeping Azure provider construction lazy."""

    resolved_auth_settings = auth_settings or get_auth_settings()
    configure_auth_logging()
    database = Database(config.database_path)
    repository = ReviewRepository(database)
    review_service = ReviewService(
        repository=repository,
        config=config,
        pipeline_factory=pipeline_factory,
        correction_email_service_factory=correction_email_service_factory,
    )
    auth_service = AuthService(
        repository=AuthRepository(database),
        settings=resolved_auth_settings,
        identity_provider_factory=lambda: MsalMicrosoftIdentityProvider(
            resolved_auth_settings
        ),
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        database.initialize()
        review_service.initialize()
        yield

    application = FastAPI(
        title="Invoice Review API",
        version="0.1.0",
        description=(
            "Local API for uploading and reviewing one invoice or receipt at a time. "
            "Processing remains synchronous and provider-backed."
        ),
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    application.state.review_service = review_service
    application.state.auth_service = auth_service

    @application.middleware("http")
    async def prevent_api_caching(request: Request, call_next) -> Response:
        """Keep sessions, CSRF values, and owner-scoped data out of HTTP caches."""

        response = await call_next(request)
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
        return response

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[resolved_auth_settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )
    application.include_router(auth_router)
    application.include_router(reviews_router)
    application.include_router(accounting_router)
    register_review_exception_handlers(application)

    @application.get("/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        """Report local API readiness without contacting Azure."""

        return HealthResponse(status="ok")

    return application


app = create_app()
