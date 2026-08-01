"""Dependency composition for the financial-document pipeline."""

from app.config import Settings, get_settings
from app.pipeline.base import Pipeline
from app.pipeline.classification import ClassificationStep
from app.pipeline.extraction import ExtractionStep
from app.pipeline.gl_categorization import GlCategorizationStep
from app.pipeline.validation import ValidationStep
from app.providers.azure_document_intelligence import AzureDocumentIntelligenceProvider
from app.providers.azure_openai_responses import AzureOpenAIResponsesProvider
from app.services.document_classification_service import DocumentClassificationService
from app.services.document_intelligence_service import DocumentIntelligenceService
from app.services.gl_categorization_service import GlCategorizationService


def build_financial_document_pipeline(settings: Settings | None = None) -> Pipeline:
    """Build all pipeline steps with shared, explicitly injected providers."""

    resolved_settings = settings or get_settings()
    azure_openai = AzureOpenAIResponsesProvider(
        endpoint=resolved_settings.azure_openai_endpoint,
        deployment_name=resolved_settings.azure_openai_deployment,
        api_key=resolved_settings.azure_openai_api_key,
    )
    document_intelligence = AzureDocumentIntelligenceProvider(
        endpoint=resolved_settings.document_intelligence_endpoint,
        key=resolved_settings.document_intelligence_key,
    )

    classification_service = DocumentClassificationService(azure_openai)
    extraction_service = DocumentIntelligenceService(document_intelligence)
    gl_service = GlCategorizationService(azure_openai)

    return Pipeline(
        (
            ClassificationStep(classification_service),
            ExtractionStep(extraction_service),
            ValidationStep(),
            GlCategorizationStep(gl_service),
        )
    )
