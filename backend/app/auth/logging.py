"""Logging safeguards for credential-bearing Microsoft callback URLs."""

import logging

_CALLBACK_PATH = "/api/auth/microsoft/callback"


class _CallbackQueryRedactionFilter(logging.Filter):
    """Remove OAuth query parameters from Uvicorn access-log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3:
            request_target = args[2]
            if isinstance(request_target, str) and request_target.startswith(
                f"{_CALLBACK_PATH}?"
            ):
                redacted = list(args)
                redacted[2] = _CALLBACK_PATH
                record.args = tuple(redacted)
        return True


def configure_auth_logging() -> None:
    """Install the callback redaction once on Uvicorn's access logger."""

    logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(item, _CallbackQueryRedactionFilter) for item in logger.filters):
        logger.addFilter(_CallbackQueryRedactionFilter())
