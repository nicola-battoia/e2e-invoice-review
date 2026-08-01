"""Provider-independent document-classification schemas."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

DocumentType = Literal["invoice", "receipt", "other"]


class DocumentClassification(BaseModel):
    """Strict classification used to route a supported financial document."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    document_type: DocumentType
