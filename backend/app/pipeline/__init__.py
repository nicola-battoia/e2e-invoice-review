"""Composition helpers for the chained financial-document pipeline."""

from app.config import Settings, get_settings
from app.pipeline.base import (
    Pipeline,
    PipelineContext,
    PipelinePrerequisiteError,
    UnsupportedDocumentError,
)
from app.pipeline.classification import ClassificationStep, DocumentClassifier
from app.pipeline.extraction import ExtractionStep
from app.pipeline.gl_categorization import GlCategorizationStep
from app.pipeline.validation import ValidationStep
from app.providers.azure_document_intelligence import AzureDocumentIntelligenceProvider
from app.providers.azure_openai_gl import AzureOpenAIGlCategorizationProvider
from app.services.document_intelligence_service import DocumentIntelligenceService
from app.services.gl_categorization_service import GlCategorizationService

__all__ = [
    "Pipeline",
    "PipelineContext",
    "PipelinePrerequisiteError",
    "UnsupportedDocumentError",
    "build_financial_document_pipeline",
]


def build_financial_document_pipeline(settings: Settings | None = None) -> Pipeline:
    """Build classification, extraction, validation, and GL suggestion steps."""

    resolved_settings = settings or get_settings()
    provider = AzureDocumentIntelligenceProvider(
        endpoint=resolved_settings.document_intelligence_endpoint,
        key=resolved_settings.document_intelligence_key,
    )
    document_intelligence_service = DocumentIntelligenceService(provider)
    gl_provider = AzureOpenAIGlCategorizationProvider(
        endpoint=resolved_settings.azure_openai_endpoint,
        deployment_name=resolved_settings.azure_openai_deployment,
        api_key=resolved_settings.azure_openai_api_key,
    )
    gl_service = GlCategorizationService(gl_provider)
    return Pipeline(
        (
            ClassificationStep(DocumentClassifier(resolved_settings)),
            ExtractionStep(document_intelligence_service),
            ValidationStep(),
            GlCategorizationStep(gl_service),
        )
    )
