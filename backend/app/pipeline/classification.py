"""Azure OpenAI classification for uploaded financial documents."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict
from pydantic_ai import Agent, BinaryContent
from pydantic_ai.models.openai import OpenAIResponsesModel
from pydantic_ai.providers.azure import AzureProvider

from app.config import Settings, get_settings

if TYPE_CHECKING:
    from app.pipeline.base import PipelineContext

CLASSIFICATION_PROMPT = "Classify the attached document."

CLASSIFICATION_INSTRUCTIONS = """\
Classify the supplied financial document by its content and purpose.

- Choose "invoice" for a supplier bill that requests payment. It commonly has an invoice
  number, supplier and customer details, line items, a payment due date, or payment terms.
- Choose "receipt" for proof of an expense that has already been paid. It commonly has a
  merchant, transaction date or time, payment method, and total.
- Choose "other" when the document is neither an invoice nor a receipt, or when the content
  is too incomplete or unreadable to distinguish safely.

Use the document's meaning rather than relying on a single keyword. Return only the requested
structured classification.
"""

MEDIA_TYPES = {
    ".jpeg": "image/jpeg",
    ".jpg": "image/jpeg",
    ".pdf": "application/pdf",
    ".png": "image/png",
}

DocumentType = Literal["invoice", "receipt", "other"]


class DocumentClassification(BaseModel):
    """Strict, provider-independent document classification."""

    model_config = ConfigDict(extra="forbid")

    document_type: DocumentType


class DocumentClassifier:
    """Classify a local PDF, PNG, or JPEG with Azure OpenAI Responses."""

    def __init__(self, settings: Settings | None = None) -> None:
        resolved_settings = settings or get_settings()
        provider = AzureProvider(
            azure_endpoint=_azure_openai_base_url(resolved_settings.azure_openai_endpoint),
            api_key=resolved_settings.azure_openai_api_key,
        )
        model = OpenAIResponsesModel(
            model_name=resolved_settings.azure_openai_deployment,
            provider=provider,
        )
        self._agent = Agent(
            model=model,
            output_type=DocumentClassification,
            instructions=CLASSIFICATION_INSTRUCTIONS,
        )

    def classify(self, document_path: Path) -> DocumentClassification:
        """Return one strict label for a supported local document."""

        if not document_path.is_file():
            raise FileNotFoundError(f"Document does not exist or is not a file: {document_path}")

        media_type = MEDIA_TYPES.get(document_path.suffix.lower())
        if media_type is None:
            supported_extensions = ", ".join(sorted(MEDIA_TYPES))
            raise ValueError(
                f"Unsupported document type {document_path.suffix!r}. "
                f"Use one of: {supported_extensions}"
            )

        result = self._agent.run_sync(
            user_prompt=[
                CLASSIFICATION_PROMPT,
                BinaryContent(
                    data=document_path.read_bytes(),
                    media_type=media_type,
                ),
            ]
        )
        return result.output


class ClassificationStep:
    """Classify a document and stop the chain when no financial model applies."""

    name = "classification"

    def __init__(self, classifier: DocumentClassifier | None = None) -> None:
        self._classifier = classifier or DocumentClassifier()

    def run(self, context: PipelineContext) -> PipelineContext:
        """Store the strict label required by the extraction step."""

        from app.pipeline.base import UnsupportedDocumentError

        classification = self._classifier.classify(context.document_path)
        if classification.document_type == "other":
            raise UnsupportedDocumentError(
                f"{context.document_path.name} is neither an invoice nor a receipt."
            )
        return context.model_copy(update={"classification": classification})


def _azure_openai_base_url(endpoint: str) -> str:
    """Accept either Azure's v1 base URL or its displayed Responses URL."""

    normalized_endpoint = endpoint.rstrip("/")
    if normalized_endpoint.endswith("/openai/v1/responses"):
        return normalized_endpoint.removesuffix("/responses")
    return normalized_endpoint
