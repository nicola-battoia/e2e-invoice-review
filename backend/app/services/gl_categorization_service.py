"""Application service for provider-independent GL suggestions."""

from decimal import Decimal
from typing import Protocol

from app.accounting.catalog import require_gl_account
from app.accounting.schemas import (
    GlCategorizationInput,
    GlLineItemInput,
    GlModelOutput,
    GlSuggestion,
)
from app.schemas.financial_document import (
    ExtractionField,
    FinancialDocumentExtractionResult,
    LineItem,
    Money,
    ReceiptExtraction,
)


class GlCategorizationProvider(Protocol):
    """Provider contract used by the GL categorization service."""

    def suggest(self, categorization_input: GlCategorizationInput) -> GlModelOutput:
        """Return a strict model suggestion from normalized financial fields."""


class GlCategorizationService:
    """Prepare model input and resolve its output against the fixed catalog."""

    def __init__(self, provider: GlCategorizationProvider) -> None:
        self._provider = provider

    def suggest(self, extraction: FinancialDocumentExtractionResult) -> GlSuggestion:
        """Return a catalog-backed suggestion for one normalized extraction."""

        model_output = self._provider.suggest(build_gl_categorization_input(extraction))
        account = require_gl_account(model_output.account_code)
        return GlSuggestion(
            account_code=account.code,
            account_name=account.name,
            confidence=model_output.confidence,
            reasoning=model_output.reasoning,
        )


def build_gl_categorization_input(
    extraction: FinancialDocumentExtractionResult,
) -> GlCategorizationInput:
    """Project an extraction into the only fields the GL provider may receive."""

    receipt_type = None
    country_region = None
    if isinstance(extraction, ReceiptExtraction):
        receipt_type = extraction.receipt_type.value
        country_region = extraction.country_region.value

    return GlCategorizationInput(
        document_type=extraction.document_type,
        vendor_name=extraction.vendor_name.value,
        vendor_vat_id=extraction.vendor_vat_id.value,
        currency=extraction.currency.value,
        subtotal=_money_amount(extraction.subtotal),
        total_tax=_money_amount(extraction.total_tax),
        total=_money_amount(extraction.invoice_total),
        receipt_type=receipt_type,
        country_region=country_region,
        line_items=[_line_item_input(item) for item in extraction.line_items],
    )


def _line_item_input(item: LineItem) -> GlLineItemInput:
    return GlLineItemInput(
        description=item.description.value,
        quantity=item.quantity.value,
        unit=item.unit.value,
        unit_price=_money_amount(item.unit_price),
        total_price=_money_amount(item.total_price),
        product_code=item.product_code.value,
    )


def _money_amount(field: ExtractionField[Money]) -> Decimal | None:
    if field.value is None:
        return None
    return field.value.amount
