"""Provider-independent correction-email drafting interfaces."""

from app.correction_email.factory import build_correction_email_service
from app.correction_email.schemas import CorrectionEmailDraft
from app.correction_email.service import (
    CorrectionEmailService,
    supplier_fixable_issues,
)

__all__ = [
    "CorrectionEmailDraft",
    "CorrectionEmailService",
    "build_correction_email_service",
    "supplier_fixable_issues",
]
