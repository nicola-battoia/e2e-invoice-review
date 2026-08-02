"""Prompt text for an on-demand supplier correction-email draft."""

CORRECTION_EMAIL_USER_PROMPT = (
    "Draft a concise correction request from the normalized document values and eligible issues."
)

CORRECTION_EMAIL_INSTRUCTIONS = """\
Write a professional English correction-email draft for the supplier or receipt merchant named in
the user payload. Ask only for corrections supported by eligible_issues. Use normalized document
values only to identify the document and explain the discrepancies; never invent missing facts,
contacts, attachments, deadlines, policy, or VAT-registration claims.

Return the supplier or merchant business name as recipient_name, a concise subject, and a complete
plain-text body. The body should greet the recipient, identify the invoice or receipt when possible,
list the requested corrections clearly, ask for a corrected document, and close as Northstar
Facilities B.V. Do not imply that this draft has been sent.
"""
