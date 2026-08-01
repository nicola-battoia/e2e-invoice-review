"""Document-classification step for the financial-document pipeline."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.services.document_classification_service import DocumentClassificationService

if TYPE_CHECKING:
    from app.pipeline.base import PipelineContext


class ClassificationStep:
    """Classify a document and stop the chain when no financial model applies."""

    name = "classification"

    def __init__(self, service: DocumentClassificationService) -> None:
        self._service = service

    def run(self, context: PipelineContext) -> PipelineContext:
        """Store the strict label required by the extraction step."""

        from app.pipeline.base import UnsupportedDocumentError

        classification = self._service.classify(context.document_path)
        if classification.document_type == "other":
            raise UnsupportedDocumentError(
                f"{context.document_path.name} is neither an invoice nor a receipt."
            )
        return context.model_copy(update={"classification": classification})
