"""Pipeline step that applies deterministic Northstar validation policy."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from app.config import APP_CONFIG
from app.invoices.validation import validate_financial_document

if TYPE_CHECKING:
    from app.pipeline.base import PipelineContext

logger = logging.getLogger(__name__)


class ValidationStep:
    """Collect every policy error and warning for a normalized extraction."""

    name = "validation"

    def run(self, context: PipelineContext) -> PipelineContext:
        """Validate the extraction without changing any extracted value."""

        from app.pipeline.base import PipelinePrerequisiteError

        if context.extraction is None:
            raise PipelinePrerequisiteError(
                "ValidationStep requires extraction from ExtractionStep."
            )

        issues = validate_financial_document(
            context.extraction,
            expected_customer_name=APP_CONFIG.expected_customer_name,
            expected_customer_vat_id=APP_CONFIG.expected_customer_vat_id,
            min_confidence=APP_CONFIG.min_field_confidence,
        )
        error_count = sum(issue.severity == "error" for issue in issues)
        logger.info(
            "Validation finished with %d findings (%d errors)",
            len(issues),
            error_count,
        )
        return context.model_copy(update={"validation_issues": issues})
