"""Prompt text for general-ledger categorization."""

GL_CATEGORIZATION_USER_PROMPT = (
    "Suggest the best GL account for the normalized document fields and fixed catalog."
)

GL_CATEGORIZATION_INSTRUCTIONS = """\
Categorize an extracted invoice or receipt into exactly one account from the fixed catalog in the
user payload.

Use only the normalized vendor or merchant name, document type, line-item descriptions and values,
receipt details, and totals supplied by the application. Invoices commonly represent supplier
services or purchases; receipts commonly represent expenses that have already been paid. Choose
the miscellaneous account only when no more specific account is reasonably supported.

Return exactly one catalog code, a confidence from 0 to 1, and a brief evidence-based reason. Never
invent another account or infer that the suggestion has been approved.
"""
