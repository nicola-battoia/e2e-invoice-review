"""Provider-independent document-classification application service."""

from pathlib import Path

from app.providers.structured_output import BinaryAttachment, StructuredOutputProvider
from app.schemas.document_classification import DocumentClassification
from app.services.prompts.classification import (
    CLASSIFICATION_INSTRUCTIONS,
    CLASSIFICATION_USER_PROMPT,
)

MEDIA_TYPES = {
    ".jpeg": "image/jpeg",
    ".jpg": "image/jpeg",
    ".pdf": "application/pdf",
    ".png": "image/png",
}


class DocumentClassificationService:
    """Classify a local PDF, PNG, or JPEG through a structured-output provider."""

    def __init__(self, provider: StructuredOutputProvider) -> None:
        self._provider = provider

    def classify(self, document_path: Path) -> DocumentClassification:
        """Validate and classify one supported local document."""

        if not document_path.is_file():
            raise FileNotFoundError(f"Document does not exist or is not a file: {document_path}")

        media_type = MEDIA_TYPES.get(document_path.suffix.lower())
        if media_type is None:
            supported_extensions = ", ".join(sorted(MEDIA_TYPES))
            raise ValueError(
                f"Unsupported document type {document_path.suffix!r}. "
                f"Use one of: {supported_extensions}"
            )

        return self._provider.generate(
            instructions=CLASSIFICATION_INSTRUCTIONS,
            user_parts=(
                CLASSIFICATION_USER_PROMPT,
                BinaryAttachment(
                    data=document_path.read_bytes(),
                    media_type=media_type,
                ),
            ),
            output_type=DocumentClassification,
        )
