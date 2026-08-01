"""Check the shared Azure OpenAI Responses structured-output provider.

Run from ``backend`` with the locked environment and local ``.env`` present:

    uv run --locked --no-sync python ../playground/check_azure_openai_responses.py

This script intentionally has no command-line arguments.
"""

import json
import sys
from pathlib import Path
from typing import Literal

import nest_asyncio
from pydantic import BaseModel, ConfigDict

sys.path.append(
    str((REPOSITORY_ROOT := Path(__file__).resolve().parents[1]) / "backend")
)

from app.config import get_settings  # noqa: E402
from app.providers.azure_openai_responses import (  # noqa: E402
    AzureOpenAIResponsesProvider,
)
from app.services.prompts.connection_check import (  # noqa: E402
    CONNECTION_CHECK_INSTRUCTIONS,
    CONNECTION_CHECK_USER_PROMPT,
)

nest_asyncio.apply()


class ConnectionCheckOutput(BaseModel):
    """Strict response expected from the harmless provider check."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["INVOICE_REVIEW_CONNECTION_OK"]


def main() -> None:
    """Send one harmless strict request through the shared Responses provider."""

    settings = get_settings()
    provider = AzureOpenAIResponsesProvider(
        endpoint=settings.azure_openai_endpoint,
        deployment_name=settings.azure_openai_deployment,
        api_key=settings.azure_openai_api_key,
    )
    output = provider.generate(
        instructions=CONNECTION_CHECK_INSTRUCTIONS,
        user_parts=(CONNECTION_CHECK_USER_PROMPT,),
        output_type=ConnectionCheckOutput,
    )
    print(
        json.dumps(
            {
                "deployment_name": settings.azure_openai_deployment,
                "status": output.status,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
