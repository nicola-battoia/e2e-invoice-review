"""General-ledger categorization step for the financial-document pipeline."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from app.services.gl_categorization_service import GlCategorizationService

if TYPE_CHECKING:
    from app.pipeline.base import PipelineContext

logger = logging.getLogger(__name__)


class GlCategorizationStep:
    """Suggest one catalog-backed GL category from normalized extraction fields."""

    name = "gl_categorization"

    def __init__(self, service: GlCategorizationService) -> None:
        self._service = service

    def run(self, context: PipelineContext) -> PipelineContext:
        """Store a provider-independent suggestion for reviewer consideration."""

        from app.pipeline.base import PipelinePrerequisiteError

        if context.extraction is None:
            raise PipelinePrerequisiteError(
                "GlCategorizationStep requires extraction from ExtractionStep."
            )

        suggestion = self._service.suggest(context.extraction)
        logger.info(
            "Suggested GL account %s (%s, confidence %.2f)",
            suggestion.account_code.value,
            suggestion.account_name,
            suggestion.confidence,
        )
        return context.model_copy(update={"gl_suggestion": suggestion})
