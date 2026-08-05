"""Synchronous orchestration for the local financial-document review workflow."""

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from app.config import AppConfig
from app.correction_email.schemas import CorrectionEmailDraft
from app.correction_email.service import CorrectionEmailService, supplier_fixable_issues
from app.invoices.repository import ReviewRepository
from app.invoices.schemas import (
    EditableLineItem,
    RejectionRequest,
    ReviewFieldCorrections,
    ReviewRecord,
    ReviewStatus,
    ReviewUpdate,
)
from app.invoices.validation import (
    ValidationIssue,
    is_duplicate_invoice,
    validate_financial_document,
)
from app.pipeline import Pipeline, UnsupportedDocumentError
from app.schemas.financial_document import (
    ExtractionField,
    ExtractionSource,
    FinancialDocumentExtractionResult,
    InvoiceExtraction,
    LineItem,
    Money,
    ReceiptExtraction,
)

logger = logging.getLogger(__name__)

_SUPPORTED_UPLOADS = {
    ".jpeg": "image/jpeg",
    ".jpg": "image/jpeg",
    ".pdf": "application/pdf",
    ".png": "image/png",
}
_COMMON_FIELDS = {
    "vendor_name",
    "vendor_vat_id",
    "customer_name",
    "customer_vat_id",
    "invoice_number",
    "invoice_date",
    "due_date",
    "purchase_order",
    "currency",
}
_MONEY_FIELDS = {"subtotal", "total_tax", "invoice_total"}
_RECEIPT_FIELDS = {
    "merchant_address",
    "merchant_phone_number",
    "transaction_time",
    "receipt_type",
    "country_region",
}


class ReviewServiceError(RuntimeError):
    """Base class for workflow failures translated by the HTTP layer."""


class ReviewNotFoundError(ReviewServiceError):
    """Raised when a requested review does not exist."""


class ReviewConflictError(ReviewServiceError):
    """Raised when an action is invalid for the review's current state."""


class InvalidUploadError(ReviewServiceError):
    """Raised when an upload is malformed or unsupported."""


class UploadTooLargeError(InvalidUploadError):
    """Raised when an upload exceeds the fixed application limit."""


class UnsupportedUploadTypeError(InvalidUploadError):
    """Raised when an upload is not a supported PDF or image."""


class InvalidCorrectionError(ReviewServiceError):
    """Raised when a correction does not fit the classified document type."""


class UnsupportedReviewDocumentError(ReviewServiceError):
    """Raised when classification returns the unsupported ``other`` label."""


class ReviewProcessingError(ReviewServiceError):
    """Raised when a configured provider or pipeline step fails."""


class CorrectionEmailProviderError(ReviewServiceError):
    """Raised when the optional correction-email provider call fails."""


class ReviewService:
    """Coordinate uploads, pipeline runs, corrections, and reviewer decisions."""

    def __init__(
        self,
        *,
        repository: ReviewRepository,
        config: AppConfig,
        pipeline_factory: Callable[[], Pipeline],
        correction_email_service_factory: Callable[[], CorrectionEmailService],
    ) -> None:
        self._repository = repository
        self._config = config
        self._pipeline_factory = pipeline_factory
        self._correction_email_service_factory = correction_email_service_factory
        self._upload_directory = config.upload_directory

    def initialize(self) -> None:
        """Create local persistence without loading provider credentials."""

        self._upload_directory.mkdir(parents=True, exist_ok=True)

    def upload(
        self,
        *,
        owner_user_id: str,
        filename: str | None,
        stream: BinaryIO,
    ) -> ReviewRecord:
        """Validate and persist one document without running paid providers."""

        original_filename, suffix = _validate_filename(filename)
        payload = _read_limited(stream, self._config.max_upload_bytes)
        canonical_content_type = _validate_file_signature(payload, suffix)

        review_id = str(uuid4())
        stored_filename = f"{review_id}{suffix}"
        owner_directory = self._upload_directory / owner_user_id
        owner_directory.mkdir(parents=True, exist_ok=True)
        document_path = owner_directory / stored_filename
        document_path.write_bytes(payload)

        review = ReviewRecord(
            id=review_id,
            owner_user_id=owner_user_id,
            original_filename=original_filename,
            stored_filename=stored_filename,
            content_type=canonical_content_type,
            size_bytes=len(payload),
        )
        try:
            return self._repository.create(review)
        except Exception:
            document_path.unlink(missing_ok=True)
            raise

    def list_reviews(self, owner_user_id: str) -> tuple[ReviewRecord, ...]:
        """Return one user's review history newest first."""

        return tuple(self._repository.list(owner_user_id))

    def get_review(self, owner_user_id: str, review_id: str) -> ReviewRecord:
        """Return one review or raise a workflow-specific not-found error."""

        review = self._repository.get(owner_user_id, review_id)
        if review is None:
            raise ReviewNotFoundError(f"Review {review_id} was not found.")
        return review

    def get_document(self, owner_user_id: str, review_id: str) -> tuple[ReviewRecord, Path]:
        """Return safe document metadata and its private storage path."""

        review = self.get_review(owner_user_id, review_id)
        document_path = self._document_path(review)
        if not document_path.is_file():
            raise ReviewProcessingError("The uploaded document is missing from local storage.")
        return review, document_path

    def process(self, owner_user_id: str, review_id: str) -> ReviewRecord:
        """Run the existing financial-document pipeline once and persist its output."""

        review = self.get_review(owner_user_id, review_id)
        if review.status in {ReviewStatus.READY, ReviewStatus.APPROVED, ReviewStatus.REJECTED}:
            return review
        if review.status is ReviewStatus.PROCESSING:
            raise ReviewConflictError("This review is already being processed.")

        processing_review = review.model_copy(
            update={
                "status": ReviewStatus.PROCESSING,
                "processing_error": None,
                "updated_at": _now(),
            }
        )
        self._repository.save(processing_review)

        try:
            context = self._pipeline_factory().run(self._document_path(processing_review))
            if (
                context.classification is None
                or context.extraction is None
                or context.model_id is None
                or context.gl_suggestion is None
            ):
                raise RuntimeError("The pipeline completed without all required review outputs.")
        except UnsupportedDocumentError as exc:
            self._mark_failed(processing_review, str(exc))
            raise UnsupportedReviewDocumentError(str(exc)) from exc
        except Exception as exc:
            logger.exception("Pipeline failed for review %s", review_id)
            self._mark_failed(
                processing_review,
                "Document processing failed. Check the backend logs and provider configuration.",
            )
            raise ReviewProcessingError(
                "Document processing failed. Check the backend logs and provider configuration."
            ) from exc

        ready_review = processing_review.model_copy(
            update={
                "status": ReviewStatus.READY,
                "classification": context.classification,
                "extraction": context.extraction,
                "model_id": context.model_id,
                "validation_issues": self._validate(
                    context.extraction,
                    processing_review.owner_user_id,
                    processing_review.id,
                ),
                "gl_suggestion": context.gl_suggestion,
                "selected_gl_account_code": None,
                "rejection_reason": None,
                "processing_error": None,
                "updated_at": _now(),
            }
        )
        return self._repository.save(ready_review)

    def update(
        self, owner_user_id: str, review_id: str, update: ReviewUpdate
    ) -> ReviewRecord:
        """Apply reviewer corrections and re-run deterministic validation."""

        review = self._require_ready(owner_user_id, review_id)
        if review.extraction is None:
            raise ReviewConflictError("Process the document before correcting it.")

        extraction = review.extraction
        if update.fields is not None and update.fields.model_fields_set:
            extraction = _apply_corrections(extraction, update.fields)

        selected_gl_account_code = review.selected_gl_account_code
        if "selected_gl_account_code" in update.model_fields_set:
            selected_gl_account_code = update.selected_gl_account_code

        issues = self._validate(extraction, owner_user_id, review.id)
        corrected_review = review.model_copy(
            update={
                "extraction": extraction,
                "validation_issues": issues,
                "selected_gl_account_code": selected_gl_account_code,
                "updated_at": _now(),
            }
        )
        return self._repository.save(corrected_review)

    def approve(self, owner_user_id: str, review_id: str) -> ReviewRecord:
        """Approve a ready review only when deterministic blockers are resolved."""

        review = self._require_ready(owner_user_id, review_id)
        blockers = approval_blockers(review)
        if blockers:
            raise ReviewConflictError("Cannot approve this review: " + " ".join(blockers))
        approved = review.model_copy(
            update={"status": ReviewStatus.APPROVED, "updated_at": _now()}
        )
        return self._repository.save(approved)

    def reject(
        self, owner_user_id: str, review_id: str, request: RejectionRequest
    ) -> ReviewRecord:
        """Reject a ready review and retain the reviewer's reason."""

        review = self._require_ready(owner_user_id, review_id)
        reason = request.reason.strip()
        if not reason:
            raise InvalidCorrectionError("A rejection reason cannot contain only whitespace.")
        rejected = review.model_copy(
            update={
                "status": ReviewStatus.REJECTED,
                "rejection_reason": reason,
                "updated_at": _now(),
            }
        )
        return self._repository.save(rejected)

    def draft_correction_email(
        self, owner_user_id: str, review_id: str
    ) -> CorrectionEmailDraft:
        """Generate an eligible ready review's draft without persisting or sending it."""

        review = self._require_ready(owner_user_id, review_id)
        if review.extraction is None or not supplier_action_required(review):
            raise ReviewConflictError(
                "A correction email requires a ready review with supplier-fixable issues."
            )

        try:
            return self._correction_email_service_factory().draft(
                review.extraction,
                review.validation_issues,
            )
        except Exception as exc:
            logger.exception("Correction-email drafting failed for review %s", review_id)
            raise CorrectionEmailProviderError(
                "Correction-email drafting failed. Check the backend logs and provider "
                "configuration."
            ) from exc

    def delete(self, owner_user_id: str, review_id: str) -> None:
        """Explicitly delete one review and its locally stored source document."""

        review = self.get_review(owner_user_id, review_id)
        if review.status is ReviewStatus.PROCESSING:
            raise ReviewConflictError("A review cannot be deleted while it is processing.")
        document_path = self._document_path(review)
        if not self._repository.delete(owner_user_id, review_id):
            raise ReviewNotFoundError(f"Review {review_id} was not found.")
        document_path.unlink(missing_ok=True)
        try:
            document_path.parent.rmdir()
        except OSError:
            pass

    def _require_ready(self, owner_user_id: str, review_id: str) -> ReviewRecord:
        review = self.get_review(owner_user_id, review_id)
        if review.status is not ReviewStatus.READY:
            raise ReviewConflictError(
                f"This action requires a ready review; current status is {review.status.value}."
            )
        return review

    def _validate(
        self,
        extraction: FinancialDocumentExtractionResult,
        owner_user_id: str,
        review_id: str,
    ) -> list[ValidationIssue]:
        existing_extractions = [
            review.extraction
            for review in self._repository.list(owner_user_id)
            if review.id != review_id and review.extraction is not None
        ]
        return validate_financial_document(
            extraction,
            expected_customer_name=self._config.expected_customer_name,
            expected_customer_vat_id=self._config.expected_customer_vat_id,
            min_confidence=self._config.min_field_confidence,
            duplicate_invoice=is_duplicate_invoice(extraction, existing_extractions),
        )

    def _document_path(self, review: ReviewRecord) -> Path:
        owner_root = (self._upload_directory / review.owner_user_id).resolve()
        document_path = (owner_root / review.stored_filename).resolve()
        if document_path.parent != owner_root:
            raise ReviewProcessingError("The stored document path is invalid.")
        return document_path

    def _mark_failed(self, review: ReviewRecord, message: str) -> None:
        failed = review.model_copy(
            update={
                "status": ReviewStatus.FAILED,
                "processing_error": message,
                "updated_at": _now(),
            }
        )
        self._repository.save(failed)


def approval_blockers(review: ReviewRecord) -> list[str]:
    """Return human-readable reasons the current review cannot be approved."""

    if review.status is ReviewStatus.APPROVED:
        return []
    if review.status is ReviewStatus.REJECTED:
        return ["This review has been rejected."]
    if review.status is not ReviewStatus.READY:
        return ["The document must be processed and ready for review."]

    blockers = [issue.message for issue in review.validation_issues if issue.severity == "error"]
    if review.selected_gl_account_code is None:
        blockers.append("Select a GL account before approval.")
    return blockers


def supplier_action_required(review: ReviewRecord) -> bool:
    """Report whether a ready review has an issue suitable for a supplier request."""

    return review.status is ReviewStatus.READY and bool(
        supplier_fixable_issues(review.validation_issues)
    )


def _validate_filename(filename: str | None) -> tuple[str, str]:
    if filename is None:
        raise InvalidUploadError("The upload must include a filename.")
    normalized = Path(filename.replace("\\", "/")).name
    if not normalized or len(normalized) > 255:
        raise InvalidUploadError("The upload filename must contain 1 to 255 characters.")
    suffix = Path(normalized).suffix.lower()
    if suffix not in _SUPPORTED_UPLOADS:
        supported = ", ".join(sorted(_SUPPORTED_UPLOADS))
        raise UnsupportedUploadTypeError(f"Use a supported document type: {supported}.")
    return normalized, suffix


def _read_limited(stream: BinaryIO, max_bytes: int) -> bytes:
    payload = bytearray()
    while chunk := stream.read(min(1024 * 1024, max_bytes + 1 - len(payload))):
        payload.extend(chunk)
        if len(payload) > max_bytes:
            raise UploadTooLargeError(
                f"The upload exceeds the {max_bytes // (1024 * 1024)} MB limit."
            )
    if not payload:
        raise InvalidUploadError("The uploaded document is empty.")
    return bytes(payload)


def _validate_file_signature(payload: bytes, suffix: str) -> str:
    is_valid = False
    if suffix == ".pdf":
        is_valid = payload.startswith(b"%PDF-")
    elif suffix == ".png":
        is_valid = payload.startswith(b"\x89PNG\r\n\x1a\n")
    elif suffix in {".jpg", ".jpeg"}:
        is_valid = payload.startswith(b"\xff\xd8\xff")
    if not is_valid:
        raise UnsupportedUploadTypeError(
            "The file contents do not match its PDF, PNG, or JPEG extension."
        )
    return _SUPPORTED_UPLOADS[suffix]


def _apply_corrections(
    extraction: FinancialDocumentExtractionResult,
    corrections: ReviewFieldCorrections,
) -> FinancialDocumentExtractionResult:
    field_names = corrections.model_fields_set
    receipt_only_updates = field_names & (_RECEIPT_FIELDS | {"tip"})
    if receipt_only_updates and isinstance(extraction, InvoiceExtraction):
        fields = ", ".join(sorted(receipt_only_updates))
        raise InvalidCorrectionError(f"Invoice reviews do not expose receipt fields: {fields}.")

    updates: dict[str, object] = {}
    for field_name in field_names & _COMMON_FIELDS:
        current = getattr(extraction, field_name)
        updates[field_name] = _reviewer_field(getattr(corrections, field_name), current)

    currency = (
        corrections.currency
        if "currency" in field_names
        else extraction.currency.value
    )
    for field_name in field_names & _MONEY_FIELDS:
        current = getattr(extraction, field_name)
        updates[field_name] = _money_correction(
            getattr(corrections, field_name),
            currency,
            current,
        )

    if "line_items" in field_names:
        line_items = corrections.line_items or []
        updates["line_items"] = [_editable_line_item(item, currency) for item in line_items]

    if isinstance(extraction, ReceiptExtraction):
        for field_name in field_names & _RECEIPT_FIELDS:
            current = getattr(extraction, field_name)
            updates[field_name] = _reviewer_field(getattr(corrections, field_name), current)
        if "tip" in field_names:
            updates["tip"] = _money_correction(corrections.tip, currency, extraction.tip)

    return extraction.model_copy(update=updates)


def _reviewer_field(value: object | None, current: ExtractionField) -> ExtractionField:
    return current.model_copy(
        update={
            "value": value,
            "confidence": None,
            "source": ExtractionSource.REVIEWER,
        }
    )


def _money_correction(
    amount: Decimal | None,
    currency: str | None,
    current: ExtractionField[Money],
) -> ExtractionField[Money]:
    value = Money(amount=amount, currency_code=currency) if amount is not None else None
    return current.model_copy(
        update={
            "value": value,
            "confidence": None,
            "source": ExtractionSource.REVIEWER,
        }
    )


def _editable_line_item(item: EditableLineItem, currency: str | None) -> LineItem:
    return LineItem(
        description=_reviewer_field(item.description, ExtractionField[str]()),
        quantity=_reviewer_field(item.quantity, ExtractionField[Decimal]()),
        unit=_reviewer_field(item.unit, ExtractionField[str]()),
        unit_price=_money_correction(item.unit_price, currency, ExtractionField[Money]()),
        total_price=_money_correction(
            item.total_price,
            currency,
            ExtractionField[Money](),
        ),
        product_code=_reviewer_field(item.product_code, ExtractionField[str]()),
        item_date=_reviewer_field(item.item_date, ExtractionField[date]()),
        tax=_money_correction(item.tax, currency, ExtractionField[Money]()),
    )


def _now() -> datetime:
    return datetime.now(UTC)
