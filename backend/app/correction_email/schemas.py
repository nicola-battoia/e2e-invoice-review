"""Strict provider-independent schemas for correction-email generation."""

from datetime import date, time
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.financial_document import FinancialDocumentType


class CorrectionEmailDraft(BaseModel):
    """A generated draft that the frontend may display and copy, but never send."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    recipient_name: str = Field(min_length=1, max_length=160)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=4000)


class CorrectionEmailIssue(BaseModel):
    """One backend-approved issue that a supplier or merchant can correct."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    code: str
    field: str | None
    severity: str
    message: str


class CorrectionEmailLineItem(BaseModel):
    """Normalized line-item values without extraction evidence or provider types."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    description: str | None = None
    quantity: Decimal | None = None
    unit: str | None = None
    unit_price: Decimal | None = None
    total_price: Decimal | None = None
    product_code: str | None = None
    item_date: date | None = None
    tax: Decimal | None = None


class CorrectionEmailDocument(BaseModel):
    """Only normalized values relevant to a supplier correction request."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    document_type: FinancialDocumentType
    supplier_or_merchant_name: str | None = None
    supplier_or_merchant_vat_id: str | None = None
    customer_name: str | None = None
    customer_vat_id: str | None = None
    document_number: str | None = None
    document_date: date | None = None
    due_date: date | None = None
    purchase_order: str | None = None
    currency: str | None = None
    subtotal: Decimal | None = None
    total_tax: Decimal | None = None
    total: Decimal | None = None
    merchant_address: str | None = None
    merchant_phone_number: str | None = None
    transaction_time: time | None = None
    receipt_type: str | None = None
    country_region: str | None = None
    tip: Decimal | None = None
    line_items: list[CorrectionEmailLineItem] = Field(default_factory=list)


class CorrectionEmailInput(BaseModel):
    """Complete provider payload for one on-demand draft."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    document: CorrectionEmailDocument
    eligible_issues: list[CorrectionEmailIssue]
