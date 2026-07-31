"""Document Intelligence orchestration for invoices and receipts."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.schemas.document_intelligence import DocumentIntelligenceField
from app.schemas.financial_document import (
    DocumentIntelligenceExtractionResult,
    FinancialDocumentExtractionResult,
    FinancialDocumentType,
)


@dataclass(frozen=True, slots=True)
class DocumentAnalysis:
    """A provider-independent Document Intelligence analysis result."""

    document_path: Path
    document_type: FinancialDocumentType
    model_id: str
    result: FinancialDocumentExtractionResult
    raw_fields: Mapping[str, DocumentIntelligenceField]


class DocumentIntelligenceProvider(Protocol):
    """The provider contract used by the application service."""

    def analyze_document(
        self,
        *,
        model_id: str,
        document_path: Path,
    ) -> DocumentIntelligenceExtractionResult:
        """Analyze a local document and return provider-normalized Pydantic models."""


class DocumentIntelligenceService:
    """Choose the Azure prebuilt model for each supported document type."""

    _MODEL_IDS = {
        FinancialDocumentType.INVOICE: "prebuilt-invoice",
        FinancialDocumentType.RECEIPT: "prebuilt-receipt",
    }

    def __init__(self, provider: DocumentIntelligenceProvider) -> None:
        self._provider = provider

    def analyze_invoice(self, document_path: Path) -> DocumentAnalysis:
        """Analyze an invoice with Azure's ``prebuilt-invoice`` model."""

        return self.analyze(document_path, FinancialDocumentType.INVOICE)

    def analyze_receipt(self, document_path: Path) -> DocumentAnalysis:
        """Analyze a receipt with Azure's ``prebuilt-receipt`` model."""

        return self.analyze(document_path, FinancialDocumentType.RECEIPT)

    def analyze(
        self,
        document_path: Path,
        document_type: FinancialDocumentType,
    ) -> DocumentAnalysis:
        """Analyze a supported financial document with its dedicated prebuilt model."""

        model_id = self._MODEL_IDS[document_type]
        provider_result = self._provider.analyze_document(
            model_id=model_id,
            document_path=document_path,
        )
        return DocumentAnalysis(
            document_path=document_path,
            document_type=document_type,
            model_id=model_id,
            result=provider_result.extraction,
            raw_fields=provider_result.raw_fields,
        )
