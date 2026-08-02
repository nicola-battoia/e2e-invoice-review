"""Prepare safe correction-email inputs and request one strict draft."""

import json
from decimal import Decimal

from app.correction_email.schemas import (
    CorrectionEmailDocument,
    CorrectionEmailDraft,
    CorrectionEmailInput,
    CorrectionEmailIssue,
    CorrectionEmailLineItem,
)
from app.invoices.validation import ValidationIssue
from app.providers.structured_output import StructuredOutputProvider
from app.schemas.financial_document import (
    ExtractionField,
    FinancialDocumentExtractionResult,
    LineItem,
    Money,
    ReceiptExtraction,
)
from app.services.prompts.correction_email import (
    CORRECTION_EMAIL_INSTRUCTIONS,
    CORRECTION_EMAIL_USER_PROMPT,
)

# Only these deterministic policy findings may be disclosed in a supplier correction request.
# Duplicate detection and low-confidence review warnings intentionally remain internal.
SUPPLIER_FIXABLE_ISSUE_CODES = frozenset(
    {
        "vendor_name_required",
        "vendor_vat_id_required",
        "vendor_vat_id_invalid",
        "customer_name_required",
        "customer_name_mismatch",
        "customer_vat_id_required",
        "customer_vat_id_invalid",
        "customer_vat_id_mismatch",
        "invoice_number_required",
        "invoice_date_required",
        "invoice_total_required",
        "invoice_total_non_positive",
        "currency_required",
        "due_date_before_invoice_date",
        "invoice_total_mismatch",
        "purchase_order_missing",
        "merchant_name_required",
        "transaction_date_required",
        "receipt_currency_required",
        "receipt_total_required",
        "receipt_total_non_positive",
        "receipt_vat_required",
        "receipt_total_mismatch",
    }
)


class CorrectionEmailService:
    """Generate an ephemeral draft from normalized values and eligible issues only."""

    def __init__(self, provider: StructuredOutputProvider) -> None:
        self._provider = provider

    def draft(
        self,
        extraction: FinancialDocumentExtractionResult,
        issues: list[ValidationIssue],
    ) -> CorrectionEmailDraft:
        """Return one strict draft without reading, persisting, or sending a source document."""

        eligible_issues = supplier_fixable_issues(issues)
        if not eligible_issues:
            raise ValueError("No supplier-fixable issues are available for a correction email.")

        payload = CorrectionEmailInput(
            document=_normalized_document(extraction),
            eligible_issues=[
                CorrectionEmailIssue.model_validate(issue.model_dump())
                for issue in eligible_issues
            ],
        )
        return self._provider.generate(
            instructions=CORRECTION_EMAIL_INSTRUCTIONS,
            user_parts=(
                CORRECTION_EMAIL_USER_PROMPT,
                json.dumps(payload.model_dump(mode="json", exclude_none=True), indent=2),
            ),
            output_type=CorrectionEmailDraft,
        )


def supplier_fixable_issues(issues: list[ValidationIssue]) -> list[ValidationIssue]:
    """Filter findings through the application-owned correction-email policy."""

    return [issue for issue in issues if issue.code in SUPPLIER_FIXABLE_ISSUE_CODES]


def _normalized_document(
    extraction: FinancialDocumentExtractionResult,
) -> CorrectionEmailDocument:
    receipt_values: dict[str, object] = {}
    if isinstance(extraction, ReceiptExtraction):
        receipt_values = {
            "merchant_address": extraction.merchant_address.value,
            "merchant_phone_number": extraction.merchant_phone_number.value,
            "transaction_time": extraction.transaction_time.value,
            "receipt_type": extraction.receipt_type.value,
            "country_region": extraction.country_region.value,
            "tip": _money_amount(extraction.tip),
        }

    return CorrectionEmailDocument(
        document_type=extraction.document_type,
        supplier_or_merchant_name=extraction.vendor_name.value,
        supplier_or_merchant_vat_id=extraction.vendor_vat_id.value,
        customer_name=extraction.customer_name.value,
        customer_vat_id=extraction.customer_vat_id.value,
        document_number=extraction.invoice_number.value,
        document_date=extraction.invoice_date.value,
        due_date=extraction.due_date.value,
        purchase_order=extraction.purchase_order.value,
        currency=extraction.currency.value,
        subtotal=_money_amount(extraction.subtotal),
        total_tax=_money_amount(extraction.total_tax),
        total=_money_amount(extraction.invoice_total),
        line_items=[_normalized_line_item(item) for item in extraction.line_items],
        **receipt_values,
    )


def _normalized_line_item(item: LineItem) -> CorrectionEmailLineItem:
    return CorrectionEmailLineItem(
        description=item.description.value,
        quantity=item.quantity.value,
        unit=item.unit.value,
        unit_price=_money_amount(item.unit_price),
        total_price=_money_amount(item.total_price),
        product_code=item.product_code.value,
        item_date=item.item_date.value,
        tax=_money_amount(item.tax),
    )


def _money_amount(field: ExtractionField[Money]) -> Decimal | None:
    return field.value.amount if field.value is not None else None
