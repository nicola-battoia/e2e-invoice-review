"""Provider-independent financial-document extraction schemas."""

from datetime import date, time
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.document_intelligence import DocumentIntelligenceField


class FinancialDocumentType(StrEnum):
    """The financial document types accepted by this application."""

    INVOICE = "invoice"
    RECEIPT = "receipt"


class ExtractionSource(StrEnum):
    """The source of a normalized extraction field."""

    DOCUMENT_INTELLIGENCE = "document_intelligence"
    REVIEWER = "reviewer"


class ExtractionField[Value](BaseModel):
    """A typed value with the source evidence supplied by the extraction provider."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    value: Value | None = None
    content: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    source: ExtractionSource = ExtractionSource.DOCUMENT_INTELLIGENCE


class Money(BaseModel):
    """A decimal monetary amount and its optional ISO 4217 currency code."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    amount: Decimal
    currency_code: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")


class LineItem(BaseModel):
    """A normalized line item shared by invoice and receipt extraction."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    description: ExtractionField[str] = Field(default_factory=ExtractionField)
    quantity: ExtractionField[Decimal] = Field(default_factory=ExtractionField)
    unit: ExtractionField[str] = Field(default_factory=ExtractionField)
    unit_price: ExtractionField[Money] = Field(default_factory=ExtractionField)
    total_price: ExtractionField[Money] = Field(default_factory=ExtractionField)
    product_code: ExtractionField[str] = Field(default_factory=ExtractionField)
    item_date: ExtractionField[date] = Field(default_factory=ExtractionField)
    tax: ExtractionField[Money] = Field(default_factory=ExtractionField)


class FinancialDocumentExtraction(BaseModel):
    """Common normalized fields used by invoice and receipt review policies.

    Receipt values are mapped into this shared contract: its merchant becomes
    ``vendor_name``, transaction date becomes ``invoice_date``, and total becomes
    ``invoice_total``. Invoice-only fields remain empty for receipts.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    document_type: FinancialDocumentType
    model_id: str
    document_confidence: float = Field(ge=0, le=1)
    vendor_name: ExtractionField[str] = Field(default_factory=ExtractionField)
    vendor_vat_id: ExtractionField[str] = Field(default_factory=ExtractionField)
    customer_name: ExtractionField[str] = Field(default_factory=ExtractionField)
    customer_vat_id: ExtractionField[str] = Field(default_factory=ExtractionField)
    invoice_number: ExtractionField[str] = Field(default_factory=ExtractionField)
    invoice_date: ExtractionField[date] = Field(default_factory=ExtractionField)
    due_date: ExtractionField[date] = Field(default_factory=ExtractionField)
    purchase_order: ExtractionField[str] = Field(default_factory=ExtractionField)
    currency: ExtractionField[str] = Field(default_factory=ExtractionField)
    subtotal: ExtractionField[Money] = Field(default_factory=ExtractionField)
    total_tax: ExtractionField[Money] = Field(default_factory=ExtractionField)
    invoice_total: ExtractionField[Money] = Field(default_factory=ExtractionField)
    line_items: list[LineItem] = Field(default_factory=list)


class InvoiceExtraction(FinancialDocumentExtraction):
    """A normalized invoice extraction."""

    document_type: Literal[FinancialDocumentType.INVOICE] = FinancialDocumentType.INVOICE


class ReceiptExtraction(FinancialDocumentExtraction):
    """A normalized receipt extraction with its receipt-only evidence."""

    document_type: Literal[FinancialDocumentType.RECEIPT] = FinancialDocumentType.RECEIPT
    merchant_address: ExtractionField[str] = Field(default_factory=ExtractionField)
    merchant_phone_number: ExtractionField[str] = Field(default_factory=ExtractionField)
    transaction_time: ExtractionField[time] = Field(default_factory=ExtractionField)
    receipt_type: ExtractionField[str] = Field(default_factory=ExtractionField)
    country_region: ExtractionField[str] = Field(default_factory=ExtractionField)
    tip: ExtractionField[Money] = Field(default_factory=ExtractionField)


FinancialDocumentExtractionResult = InvoiceExtraction | ReceiptExtraction


class DocumentIntelligenceExtractionResult(BaseModel):
    """A typed extraction plus the raw fields retained for diagnostics and provenance."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    extraction: FinancialDocumentExtractionResult
    raw_fields: dict[str, DocumentIntelligenceField]
