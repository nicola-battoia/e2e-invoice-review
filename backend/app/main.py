"""FastAPI application construction and dependency wiring."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.accounting.routes import router as accounting_router
from app.config import APP_CONFIG, AppConfig
from app.correction_email import CorrectionEmailService, build_correction_email_service
from app.invoices.repository import ReviewRepository
from app.invoices.routes import register_review_exception_handlers
from app.invoices.routes import router as reviews_router
from app.invoices.schemas import HealthResponse
from app.invoices.service import ReviewService
from app.pipeline import Pipeline, build_financial_document_pipeline


def create_app(
    *,
    config: AppConfig = APP_CONFIG,
    pipeline_factory: Callable[[], Pipeline] = build_financial_document_pipeline,
    correction_email_service_factory: Callable[
        [], CorrectionEmailService
    ] = build_correction_email_service,
) -> FastAPI:
    """Build the API while keeping Azure provider construction lazy."""

    repository = ReviewRepository(config.database_path)
    review_service = ReviewService(
        repository=repository,
        config=config,
        pipeline_factory=pipeline_factory,
        correction_email_service_factory=correction_email_service_factory,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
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
    )
    application.state.review_service = review_service
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )
    application.include_router(reviews_router)
    application.include_router(accounting_router)
    register_review_exception_handlers(application)

    @application.get("/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        """Report local API readiness without contacting Azure."""

        return HealthResponse(status="ok")

    return application


app = create_app()
