"""Prompt text for invoice, receipt, and other document classification."""

CLASSIFICATION_USER_PROMPT = "Classify the attached document."

CLASSIFICATION_INSTRUCTIONS = """\
Classify the supplied financial document by its content and purpose.

- Choose "invoice" for a supplier bill that requests payment. It commonly has an invoice
  number, supplier and customer details, line items, a payment due date, or payment terms.
- Choose "receipt" for proof of an expense that has already been paid. It commonly has a
  merchant, transaction date or time, payment method, and total.
- Choose "other" when the document is neither an invoice nor a receipt, or when the content
  is too incomplete or unreadable to distinguish safely.

Use the document's meaning rather than relying on a single keyword. Return only the requested
structured classification.
"""
