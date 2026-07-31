"""Pydantic models for the SDK-free Azure Document Intelligence response."""

from datetime import date, time
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DocumentFieldType(StrEnum):
    """Field types emitted by Document Intelligence."""

    STRING = "string"
    DATE = "date"
    TIME = "time"
    PHONE_NUMBER = "phoneNumber"
    NUMBER = "number"
    INTEGER = "integer"
    SELECTION_MARK = "selectionMark"
    COUNTRY_REGION = "countryRegion"
    SIGNATURE = "signature"
    ARRAY = "array"
    OBJECT = "object"
    CURRENCY = "currency"
    ADDRESS = "address"
    BOOLEAN = "boolean"
    SELECTION_GROUP = "selectionGroup"


class DocumentIntelligenceCurrency(BaseModel):
    """A monetary value emitted by Document Intelligence."""

    model_config = ConfigDict(extra="forbid")

    amount: Decimal
    currency_symbol: str | None = Field(default=None, alias="currencySymbol")
    currency_code: str | None = Field(default=None, alias="currencyCode")


class DocumentIntelligenceField(BaseModel):
    """A recursive field value from a prebuilt Document Intelligence model."""

    model_config = ConfigDict(extra="ignore")

    field_type: DocumentFieldType | str = Field(alias="type")
    value_string: str | None = Field(default=None, alias="valueString")
    value_date: date | None = Field(default=None, alias="valueDate")
    value_time: time | None = Field(default=None, alias="valueTime")
    value_phone_number: str | None = Field(default=None, alias="valuePhoneNumber")
    value_number: Decimal | None = Field(default=None, alias="valueNumber")
    value_integer: int | None = Field(default=None, alias="valueInteger")
    value_selection_mark: str | None = Field(default=None, alias="valueSelectionMark")
    value_signature: str | None = Field(default=None, alias="valueSignature")
    value_country_region: str | None = Field(default=None, alias="valueCountryRegion")
    value_array: list["DocumentIntelligenceField"] | None = Field(default=None, alias="valueArray")
    value_object: dict[str, "DocumentIntelligenceField"] | None = Field(
        default=None,
        alias="valueObject",
    )
    value_currency: DocumentIntelligenceCurrency | None = Field(default=None, alias="valueCurrency")
    value_address: dict[str, Any] | None = Field(default=None, alias="valueAddress")
    value_boolean: bool | None = Field(default=None, alias="valueBoolean")
    value_selection_group: list[str] | None = Field(default=None, alias="valueSelectionGroup")
    content: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)


class DocumentIntelligenceDocument(BaseModel):
    """The semantic document and its named extracted fields."""

    model_config = ConfigDict(extra="ignore")

    doc_type: str = Field(alias="docType")
    confidence: float = Field(ge=0, le=1)
    fields: dict[str, DocumentIntelligenceField] = Field(default_factory=dict)


class DocumentIntelligenceAnalysisResult(BaseModel):
    """The relevant, provider-normalized shape returned by ``AnalyzeResult.as_dict()``."""

    model_config = ConfigDict(extra="ignore")

    api_version: str = Field(alias="apiVersion")
    model_id: str = Field(alias="modelId")
    content: str
    documents: list[DocumentIntelligenceDocument] = Field(default_factory=list)
