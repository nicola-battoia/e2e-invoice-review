"""Prompt text for the harmless Azure OpenAI Responses connection check."""

CONNECTION_CHECK_USER_PROMPT = "Return the configured connection-check status."

CONNECTION_CHECK_INSTRUCTIONS = """\
Return the exact status INVOICE_REVIEW_CONNECTION_OK using the requested structured output. Do not
add any explanation.
"""
