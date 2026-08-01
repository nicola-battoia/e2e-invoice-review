"""Document Intelligence extraction step for the financial-document pipeline."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from app.schemas.financial_document import FinancialDocumentType
from app.services.document_intelligence_service import DocumentIntelligenceService

if TYPE_CHECKING:
    from app.pipeline.base import PipelineContext

logger = logging.getLogger(__name__)


class ExtractionStep:
    """Route the classification to the matching Document Intelligence model."""

    name = "extraction"

    def __init__(self, service: DocumentIntelligenceService) -> None:
        self._service = service

    def run(self, context: PipelineContext) -> PipelineContext:
        """Store the normalized extraction and provider-independent diagnostics."""

        from app.pipeline.base import PipelinePrerequisiteError, UnsupportedDocumentError

        if context.classification is None:
            raise PipelinePrerequisiteError(
                "ExtractionStep requires classification from ClassificationStep."
            )

        label = context.classification.document_type
        if label == "other":
            raise UnsupportedDocumentError(
                f"{context.document_path.name} is neither an invoice nor a receipt."
            )

        document_type = FinancialDocumentType(label)
        analysis = self._service.analyze(context.document_path, document_type)
        logger.info(
            "Extracted %s with %s (%d line items)",
            document_type.value,
            analysis.model_id,
            len(analysis.result.line_items),
        )
        return context.model_copy(
            update={
                "extraction": analysis.result,
                "model_id": analysis.model_id,
                "raw_fields": dict(analysis.raw_fields),
            }
        )
