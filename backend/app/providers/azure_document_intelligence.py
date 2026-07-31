"""Azure AI Document Intelligence adapter.

Azure SDK objects stay in this module. Callers receive validated Pydantic
models and no Azure SDK types escape the provider boundary.
"""

from pathlib import Path

from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.core.credentials import AzureKeyCredential

from app.schemas.document_intelligence import (
    DocumentIntelligenceAnalysisResult,
    DocumentIntelligenceDocument,
    DocumentIntelligenceField,
)
from app.schemas.financial_document import (
    DocumentIntelligenceExtractionResult,
    ExtractionField,
    InvoiceExtraction,
    LineItem,
    Money,
    ReceiptExtraction,
)

INVOICE_MODEL_ID = "prebuilt-invoice"
RECEIPT_MODEL_ID = "prebuilt-receipt"


class AzureDocumentIntelligenceProvider:
    """Send local documents to an Azure Document Intelligence model."""

    def __init__(self, *, endpoint: str, key: str) -> None:
        self._client = DocumentIntelligenceClient(
            endpoint=endpoint,
            credential=AzureKeyCredential(key),
        )

    def analyze_document(
        self,
        *,
        model_id: str,
        document_path: Path,
    ) -> DocumentIntelligenceExtractionResult:
        """Analyze ``document_path`` and normalize its validated provider response."""

        if not document_path.is_file():
            raise FileNotFoundError(f"Document does not exist or is not a file: {document_path}")

        with document_path.open("rb") as document:
            poller = self._client.begin_analyze_document(model_id, body=document)
            result = poller.result()

        analysis = DocumentIntelligenceAnalysisResult.model_validate(result.as_dict())
        document = _single_document(analysis, document_path)
        raw_fields = document.fields

        if model_id == INVOICE_MODEL_ID:
            extraction = _normalize_invoice(analysis.model_id, document)
        elif model_id == RECEIPT_MODEL_ID:
            extraction = _normalize_receipt(analysis.model_id, document)
        else:
            raise ValueError(f"Unsupported Document Intelligence model: {model_id}")

        return DocumentIntelligenceExtractionResult(
            extraction=extraction,
            raw_fields=raw_fields,
        )


def _single_document(
    analysis: DocumentIntelligenceAnalysisResult,
    document_path: Path,
) -> DocumentIntelligenceDocument:
    if len(analysis.documents) != 1:
        raise ValueError(
            "Expected exactly one financial document from "
            f"{document_path.name}, received {len(analysis.documents)}."
        )
    return analysis.documents[0]


def _normalize_invoice(
    model_id: str,
    document: DocumentIntelligenceDocument,
) -> InvoiceExtraction:
    fields = document.fields
    return InvoiceExtraction(
        model_id=model_id,
        document_confidence=document.confidence,
        vendor_name=_string_field(fields, "VendorName"),
        vendor_vat_id=_string_field(fields, "VendorTaxId"),
        customer_name=_string_field(fields, "CustomerName"),
        customer_vat_id=_string_field(fields, "CustomerTaxId"),
        invoice_number=_string_field(fields, "InvoiceId"),
        invoice_date=_date_field(fields, "InvoiceDate"),
        due_date=_date_field(fields, "DueDate"),
        purchase_order=_string_field(fields, "PurchaseOrder"),
        currency=_currency_field(fields, "InvoiceTotal", "SubTotal", "TotalTax"),
        subtotal=_money_field(fields, "SubTotal", "Subtotal"),
        total_tax=_money_field(fields, "TotalTax"),
        invoice_total=_money_field(fields, "InvoiceTotal"),
        line_items=_line_items(fields),
    )


def _normalize_receipt(
    model_id: str,
    document: DocumentIntelligenceDocument,
) -> ReceiptExtraction:
    fields = document.fields
    return ReceiptExtraction(
        model_id=model_id,
        document_confidence=document.confidence,
        vendor_name=_string_field(fields, "MerchantName"),
        invoice_date=_date_field(fields, "TransactionDate"),
        currency=_currency_field(fields, "Total", "Subtotal", "TotalTax", "Tip"),
        subtotal=_money_field(fields, "Subtotal", "SubTotal"),
        total_tax=_money_field(fields, "TotalTax"),
        invoice_total=_money_field(fields, "Total"),
        line_items=_line_items(fields),
        merchant_address=_content_field(fields, "MerchantAddress"),
        merchant_phone_number=_phone_field(fields, "MerchantPhoneNumber"),
        transaction_time=_time_field(fields, "TransactionTime"),
        receipt_type=_string_field(fields, "ReceiptType"),
        country_region=_country_region_field(fields, "CountryRegion"),
        tip=_money_field(fields, "Tip"),
    )


def _line_items(fields: dict[str, DocumentIntelligenceField]) -> list[LineItem]:
    items = fields.get("Items")
    if items is None or items.value_array is None:
        return []

    line_items = []
    for item in items.value_array:
        if item.value_object is None:
            continue
        item_fields = item.value_object
        line_items.append(
            LineItem(
                description=_string_field(item_fields, "Description"),
                quantity=_decimal_field(item_fields, "Quantity"),
                unit=_string_field(item_fields, "Unit", "QuantityUnit"),
                unit_price=_money_field(item_fields, "UnitPrice", "Price"),
                total_price=_money_field(item_fields, "Amount", "TotalPrice"),
                product_code=_string_field(item_fields, "ProductCode"),
                item_date=_date_field(item_fields, "Date"),
                tax=_money_field(item_fields, "Tax"),
            )
        )
    return line_items


def _string_field(
    fields: dict[str, DocumentIntelligenceField],
    *names: str,
) -> ExtractionField[str]:
    field = _first_field(fields, *names)
    return _extraction_field(field, field.value_string if field is not None else None)


def _phone_field(
    fields: dict[str, DocumentIntelligenceField],
    *names: str,
) -> ExtractionField[str]:
    field = _first_field(fields, *names)
    return _extraction_field(field, field.value_phone_number if field is not None else None)


def _content_field(
    fields: dict[str, DocumentIntelligenceField],
    *names: str,
) -> ExtractionField[str]:
    field = _first_field(fields, *names)
    return _extraction_field(field, field.content if field is not None else None)


def _country_region_field(
    fields: dict[str, DocumentIntelligenceField],
    *names: str,
) -> ExtractionField[str]:
    field = _first_field(fields, *names)
    return _extraction_field(field, field.value_country_region if field is not None else None)


def _date_field(
    fields: dict[str, DocumentIntelligenceField],
    *names: str,
) -> ExtractionField:
    field = _first_field(fields, *names)
    return _extraction_field(field, field.value_date if field is not None else None)


def _time_field(
    fields: dict[str, DocumentIntelligenceField],
    *names: str,
) -> ExtractionField:
    field = _first_field(fields, *names)
    return _extraction_field(field, field.value_time if field is not None else None)


def _decimal_field(
    fields: dict[str, DocumentIntelligenceField],
    *names: str,
) -> ExtractionField:
    field = _first_field(fields, *names)
    if field is None:
        return ExtractionField()
    value = field.value_number
    if value is None and field.value_integer is not None:
        value = field.value_integer
    return _extraction_field(field, value)


def _money_field(
    fields: dict[str, DocumentIntelligenceField],
    *names: str,
) -> ExtractionField[Money]:
    field = _first_field(fields, *names)
    if field is None or field.value_currency is None:
        return _extraction_field(field, None)
    return _extraction_field(
        field,
        Money(
            amount=field.value_currency.amount,
            currency_code=field.value_currency.currency_code,
        ),
    )


def _currency_field(
    fields: dict[str, DocumentIntelligenceField],
    *names: str,
) -> ExtractionField[str]:
    for name in names:
        field = fields.get(name)
        if field is not None and field.value_currency is not None:
            return _extraction_field(field, field.value_currency.currency_code)
    return ExtractionField()


def _first_field(
    fields: dict[str, DocumentIntelligenceField],
    *names: str,
) -> DocumentIntelligenceField | None:
    for name in names:
        field = fields.get(name)
        if field is not None:
            return field
    return None


def _extraction_field(
    field: DocumentIntelligenceField | None,
    value: object | None,
) -> ExtractionField:
    if field is None:
        return ExtractionField()
    return ExtractionField(
        value=value,
        content=field.content,
        confidence=field.confidence,
    )
