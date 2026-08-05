"""Provider-independent review workflow and HTTP boundary schemas."""

from datetime import UTC, date, datetime, time
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.accounting.catalog import GlAccount, GlAccountCode
from app.accounting.schemas import GlSuggestion
from app.invoices.validation import ValidationIssue
from app.schemas.document_classification import DocumentClassification
from app.schemas.financial_document import (
    FinancialDocumentExtractionResult,
    FinancialDocumentType,
)


class ReviewStatus(StrEnum):
    """Lifecycle states for one locally persisted review."""

    UPLOADED = "uploaded"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"
    APPROVED = "approved"
    REJECTED = "rejected"


class ReviewRecord(BaseModel):
    """The complete provider-independent review aggregate stored by the repository."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    owner_user_id: str
    original_filename: str
    stored_filename: str
    content_type: str
    size_bytes: int = Field(ge=1)
    status: ReviewStatus = ReviewStatus.UPLOADED
    classification: DocumentClassification | None = None
    extraction: FinancialDocumentExtractionResult | None = None
    model_id: str | None = None
    validation_issues: list[ValidationIssue] = Field(default_factory=list)
    gl_suggestion: GlSuggestion | None = None
    selected_gl_account_code: GlAccountCode | None = None
    rejection_reason: str | None = None
    processing_error: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class EditableLineItem(BaseModel):
    """Reviewer-supplied values that replace one extracted line item."""

    model_config = ConfigDict(extra="forbid")

    description: str | None = None
    quantity: Decimal | None = None
    unit: str | None = None
    unit_price: Decimal | None = None
    total_price: Decimal | None = None
    product_code: str | None = None
    item_date: date | None = None
    tax: Decimal | None = None


class ReviewFieldCorrections(BaseModel):
    """Editable normalized values; omitted fields keep their current extraction."""

    model_config = ConfigDict(extra="forbid")

    vendor_name: str | None = None
    vendor_vat_id: str | None = None
    customer_name: str | None = None
    customer_vat_id: str | None = None
    invoice_number: str | None = None
    invoice_date: date | None = None
    due_date: date | None = None
    purchase_order: str | None = None
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    subtotal: Decimal | None = None
    total_tax: Decimal | None = None
    invoice_total: Decimal | None = None
    line_items: list[EditableLineItem] | None = None
    merchant_address: str | None = None
    merchant_phone_number: str | None = None
    transaction_time: time | None = None
    receipt_type: str | None = None
    country_region: str | None = None
    tip: Decimal | None = None


class ReviewUpdate(BaseModel):
    """Corrections and reviewer-owned GL selection applied in one revision."""

    model_config = ConfigDict(extra="forbid")

    fields: ReviewFieldCorrections | None = None
    selected_gl_account_code: GlAccountCode | None = None

    @model_validator(mode="after")
    def require_an_update(self) -> "ReviewUpdate":
        """Reject empty PATCH requests while allowing an explicit GL clear."""

        has_field_updates = self.fields is not None and bool(self.fields.model_fields_set)
        has_gl_update = "selected_gl_account_code" in self.model_fields_set
        if not has_field_updates and not has_gl_update:
            raise ValueError("Provide at least one field correction or a GL account selection.")
        return self


class RejectionRequest(BaseModel):
    """Reviewer explanation stored with a rejected review."""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=500)


class ReviewSummary(BaseModel):
    """Compact review-history item for the future frontend list."""

    model_config = ConfigDict(extra="forbid")

    id: str
    original_filename: str
    content_type: str
    size_bytes: int
    status: ReviewStatus
    document_type: FinancialDocumentType | None
    vendor_name: str | None
    invoice_number: str | None
    invoice_total: Decimal | None
    currency: str | None
    issue_count: int
    error_count: int
    created_at: datetime
    updated_at: datetime


class ReviewResponse(BaseModel):
    """Complete API representation of one review."""

    model_config = ConfigDict(extra="forbid")

    id: str
    original_filename: str
    content_type: str
    size_bytes: int
    status: ReviewStatus
    document_url: str
    classification: DocumentClassification | None
    extraction: FinancialDocumentExtractionResult | None
    model_id: str | None
    validation_issues: list[ValidationIssue]
    gl_suggestion: GlSuggestion | None
    selected_gl_account: GlAccount | None
    rejection_reason: str | None
    processing_error: str | None
    approval_blockers: list[str]
    supplier_action_required: bool
    created_at: datetime
    updated_at: datetime


class HealthResponse(BaseModel):
    """Small readiness response that does not require provider credentials."""

    status: Literal["ok"]
