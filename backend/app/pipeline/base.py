"""Reusable synchronous document-processing pipeline primitives."""

import logging
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.accounting.schemas import GlSuggestion
from app.invoices.validation import ValidationIssue
from app.schemas.document_classification import DocumentClassification
from app.schemas.document_intelligence import DocumentIntelligenceField
from app.schemas.financial_document import FinancialDocumentExtractionResult

logger = logging.getLogger(__name__)


class PipelinePrerequisiteError(RuntimeError):
    """Raised when a pipeline step runs without the output it requires."""


class UnsupportedDocumentError(ValueError):
    """Raised when classification cannot route a document to an extraction model."""


class PipelineContext(BaseModel):
    """Provider-independent state returned by each pipeline step."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    document_path: Path
    classification: DocumentClassification | None = None
    extraction: FinancialDocumentExtractionResult | None = None
    model_id: str | None = None
    raw_fields: Mapping[str, DocumentIntelligenceField] = Field(default_factory=dict)
    validation_issues: list[ValidationIssue] = Field(default_factory=list)
    gl_suggestion: GlSuggestion | None = None


class PipelineStep(Protocol):
    """One independently scoped transformation in the document chain."""

    name: str

    def run(self, context: PipelineContext) -> PipelineContext:
        """Return the context for the next pipeline step."""


class Pipeline:
    """Run an ordered sequence of synchronous steps against one document."""

    def __init__(self, steps: Sequence[PipelineStep]) -> None:
        self._steps = tuple(steps)

    def run(self, document_path: Path) -> PipelineContext:
        """Run every configured step and return the completed context."""

        context = PipelineContext(document_path=document_path)
        logger.info("Pipeline started for %s (%d steps)", document_path.name, len(self._steps))
        for index, step in enumerate(self._steps, start=1):
            logger.info("[%d/%d] Starting step: %s", index, len(self._steps), step.name)
            context = step.run(context)
            logger.info("[%d/%d] Finished step: %s", index, len(self._steps), step.name)
        logger.info("Pipeline completed for %s", document_path.name)
        return context
