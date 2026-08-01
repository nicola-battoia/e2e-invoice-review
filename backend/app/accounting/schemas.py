"""Provider-independent inputs and outputs for GL categorization."""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.accounting.catalog import GlAccountCode
from app.schemas.financial_document import FinancialDocumentType


class GlLineItemInput(BaseModel):
    """The normalized line-item evidence relevant to GL categorization."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    description: str | None = None
    quantity: Decimal | None = None
    unit: str | None = None
    unit_price: Decimal | None = None
    total_price: Decimal | None = None
    product_code: str | None = None


class GlCategorizationInput(BaseModel):
    """Normalized financial fields sent to the categorization provider."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    document_type: FinancialDocumentType
    vendor_name: str | None = None
    vendor_vat_id: str | None = None
    currency: str | None = None
    subtotal: Decimal | None = None
    total_tax: Decimal | None = None
    total: Decimal | None = None
    receipt_type: str | None = None
    country_region: str | None = None
    line_items: list[GlLineItemInput] = Field(default_factory=list)


class GlModelOutput(BaseModel):
    """Strict structured choice returned by the AI provider."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    account_code: GlAccountCode
    confidence: float = Field(ge=0, le=1)
    reasoning: str = Field(min_length=1, max_length=240)


class GlSuggestion(BaseModel):
    """Catalog-validated GL suggestion exposed to the application."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    account_code: GlAccountCode
    account_name: str
    confidence: float = Field(ge=0, le=1)
    reasoning: str
