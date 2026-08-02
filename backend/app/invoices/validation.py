"""Pure deterministic policy for normalized invoices and receipts."""

from collections.abc import Iterable
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict
from stdnum.eu import vat

from app.schemas.financial_document import (
    FinancialDocumentExtractionResult,
    InvoiceExtraction,
    ReceiptExtraction,
)

TOTAL_TOLERANCE = Decimal("0.01")
ValidationSeverity = Literal["error", "warning"]


class ValidationIssue(BaseModel):
    """One deterministic policy finding attached to a normalized field."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    code: str
    field: str | None
    severity: ValidationSeverity
    message: str


def normalize_name(value: str) -> str:
    """Normalize insignificant casing and whitespace in a company name."""

    return " ".join(value.casefold().split())


def normalize_vat_id(value: str) -> str:
    """Normalize punctuation, spacing, and casing in an EU VAT identifier."""

    return vat.compact(value).upper()


def validate_financial_document(
    extraction: FinancialDocumentExtractionResult,
    *,
    expected_customer_name: str,
    expected_customer_vat_id: str,
    min_confidence: float,
    duplicate_invoice: bool = False,
) -> list[ValidationIssue]:
    """Return all Northstar policy findings without changing the extraction."""

    if isinstance(extraction, ReceiptExtraction):
        return _validate_receipt(extraction, min_confidence=min_confidence)
    return _validate_invoice(
        extraction,
        expected_customer_name=expected_customer_name,
        expected_customer_vat_id=expected_customer_vat_id,
        min_confidence=min_confidence,
        duplicate_invoice=duplicate_invoice,
    )


def _validate_invoice(
    invoice: InvoiceExtraction,
    *,
    expected_customer_name: str,
    expected_customer_vat_id: str,
    min_confidence: float,
    duplicate_invoice: bool,
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []

    vendor_name = invoice.vendor_name.value
    if not vendor_name or not vendor_name.strip():
        issues.append(_issue("vendor_name_required", "vendor_name", "Supplier name is required."))

    vendor_vat_id = invoice.vendor_vat_id.value
    if not vendor_vat_id or not vendor_vat_id.strip():
        issues.append(
            _issue(
                "vendor_vat_id_required",
                "vendor_vat_id",
                "Supplier VAT number is required.",
            )
        )
    elif not vat.is_valid(vendor_vat_id):
        issues.append(
            _issue(
                "vendor_vat_id_invalid",
                "vendor_vat_id",
                "Supplier VAT number has an invalid EU format or checksum.",
            )
        )

    customer_name = invoice.customer_name.value
    if not customer_name or not customer_name.strip():
        issues.append(
            _issue("customer_name_required", "customer_name", "Customer name is required.")
        )
    elif normalize_name(customer_name) != normalize_name(expected_customer_name):
        issues.append(
            _issue(
                "customer_name_mismatch",
                "customer_name",
                f"Customer must be {expected_customer_name}.",
            )
        )

    customer_vat_id = invoice.customer_vat_id.value
    if not customer_vat_id or not customer_vat_id.strip():
        issues.append(
            _issue(
                "customer_vat_id_required",
                "customer_vat_id",
                "Customer VAT number is required.",
            )
        )
    else:
        if not vat.is_valid(customer_vat_id):
            issues.append(
                _issue(
                    "customer_vat_id_invalid",
                    "customer_vat_id",
                    "Customer VAT number has an invalid EU format or checksum.",
                )
            )
        if normalize_vat_id(customer_vat_id) != normalize_vat_id(expected_customer_vat_id):
            issues.append(
                _issue(
                    "customer_vat_id_mismatch",
                    "customer_vat_id",
                    "Customer VAT number does not match Northstar's configured VAT number.",
                )
            )

    invoice_number = invoice.invoice_number.value
    if not invoice_number or not invoice_number.strip():
        issues.append(
            _issue("invoice_number_required", "invoice_number", "Invoice number is required.")
        )
    elif duplicate_invoice:
        issues.append(
            _issue(
                "duplicate_invoice",
                "invoice_number",
                "This supplier and invoice number already exist in local review history.",
            )
        )
    if invoice.invoice_date.value is None:
        issues.append(_issue("invoice_date_required", "invoice_date", "Invoice date is required."))

    invoice_total = invoice.invoice_total.value
    if invoice_total is None:
        issues.append(
            _issue("invoice_total_required", "invoice_total", "Invoice total is required.")
        )
    elif invoice_total.amount <= 0:
        issues.append(
            _issue(
                "invoice_total_non_positive",
                "invoice_total",
                "Invoice total must be greater than zero.",
            )
        )

    currency = invoice.currency.value
    if not currency or not currency.strip():
        issues.append(_issue("currency_required", "currency", "Currency is required."))

    invoice_date = invoice.invoice_date.value
    due_date = invoice.due_date.value
    if invoice_date is not None and due_date is not None and due_date < invoice_date:
        issues.append(
            _issue(
                "due_date_before_invoice_date",
                "due_date",
                "Due date cannot be before the invoice date.",
            )
        )

    subtotal = invoice.subtotal.value
    total_tax = invoice.total_tax.value
    if (
        subtotal is not None
        and total_tax is not None
        and invoice_total is not None
        and abs(subtotal.amount + total_tax.amount - invoice_total.amount) > TOTAL_TOLERANCE
    ):
        issues.append(
            _issue(
                "invoice_total_mismatch",
                "invoice_total",
                "Subtotal plus VAT does not match the invoice total.",
            )
        )

    purchase_order = invoice.purchase_order.value
    if not purchase_order or not purchase_order.strip():
        issues.append(
            _issue(
                "purchase_order_missing",
                "purchase_order",
                "Purchase-order reference is missing.",
                severity="warning",
            )
        )

    issues.extend(
        _low_confidence_issues(
            (
                ("vendor_name", invoice.vendor_name.confidence),
                ("vendor_vat_id", invoice.vendor_vat_id.confidence),
                ("customer_name", invoice.customer_name.confidence),
                ("customer_vat_id", invoice.customer_vat_id.confidence),
                ("invoice_number", invoice.invoice_number.confidence),
                ("invoice_date", invoice.invoice_date.confidence),
                ("invoice_total", invoice.invoice_total.confidence),
            ),
            min_confidence=min_confidence,
        )
    )
    return issues


def is_duplicate_invoice(
    extraction: FinancialDocumentExtractionResult,
    existing_extractions: Iterable[FinancialDocumentExtractionResult],
) -> bool:
    """Compare normalized supplier and invoice keys without persistence concerns."""

    candidate_key = _invoice_identity_key(extraction)
    if candidate_key is None:
        return False
    return any(
        _invoice_identity_key(existing) == candidate_key
        for existing in existing_extractions
    )


def _invoice_identity_key(
    extraction: FinancialDocumentExtractionResult,
) -> tuple[str, str] | None:
    if not isinstance(extraction, InvoiceExtraction):
        return None
    vendor_name = extraction.vendor_name.value
    invoice_number = extraction.invoice_number.value
    if (
        not vendor_name
        or not vendor_name.strip()
        or not invoice_number
        or not invoice_number.strip()
    ):
        return None
    return normalize_name(vendor_name), invoice_number.casefold().strip()


def _validate_receipt(
    receipt: ReceiptExtraction,
    *,
    min_confidence: float,
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []

    merchant_name = receipt.vendor_name.value
    if not merchant_name or not merchant_name.strip():
        issues.append(
            _issue("merchant_name_required", "vendor_name", "Merchant name is required.")
        )
    if receipt.invoice_date.value is None:
        issues.append(
            _issue(
                "transaction_date_required",
                "invoice_date",
                "Transaction date is required.",
            )
        )

    currency = receipt.currency.value
    if not currency or not currency.strip():
        issues.append(
            _issue("receipt_currency_required", "currency", "Receipt currency is required.")
        )

    receipt_total = receipt.invoice_total.value
    if receipt_total is None:
        issues.append(
            _issue("receipt_total_required", "invoice_total", "Receipt total is required.")
        )
    elif receipt_total.amount <= 0:
        issues.append(
            _issue(
                "receipt_total_non_positive",
                "invoice_total",
                "Receipt total must be greater than zero.",
            )
        )

    total_tax = receipt.total_tax.value
    if total_tax is None:
        issues.append(
            _issue("receipt_vat_required", "total_tax", "Receipt VAT total is required.")
        )

    subtotal = receipt.subtotal.value
    if (
        subtotal is not None
        and total_tax is not None
        and receipt_total is not None
        and abs(subtotal.amount + total_tax.amount - receipt_total.amount) > TOTAL_TOLERANCE
    ):
        issues.append(
            _issue(
                "receipt_total_mismatch",
                "invoice_total",
                "Receipt subtotal plus VAT does not match the total.",
            )
        )

    issues.extend(
        _low_confidence_issues(
            (
                ("vendor_name", receipt.vendor_name.confidence),
                ("invoice_date", receipt.invoice_date.confidence),
                ("total_tax", receipt.total_tax.confidence),
                ("invoice_total", receipt.invoice_total.confidence),
            ),
            min_confidence=min_confidence,
        )
    )
    return issues


def _low_confidence_issues(
    fields: tuple[tuple[str, float | None], ...],
    *,
    min_confidence: float,
) -> list[ValidationIssue]:
    return [
        _issue(
            "low_confidence",
            field,
            (
                f"Document Intelligence confidence for {field.replace('_', ' ')} "
                f"is below {min_confidence:.0%}."
            ),
            severity="warning",
        )
        for field, confidence in fields
        if confidence is not None and confidence < min_confidence
    ]


def _issue(
    code: str,
    field: str | None,
    message: str,
    *,
    severity: ValidationSeverity = "error",
) -> ValidationIssue:
    return ValidationIssue(
        code=code,
        field=field,
        severity=severity,
        message=message,
    )
