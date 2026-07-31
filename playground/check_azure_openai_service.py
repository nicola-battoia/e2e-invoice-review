"""Send one harmless prompt through the Azure OpenAI application service.

Run from ``backend`` with the locked environment and local ``.env`` present:

    uv run --locked --no-sync python ../playground/check_azure_openai_service.py
"""

import argparse
import json
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIRECTORY = REPOSITORY_ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIRECTORY))

from app.config import get_settings  # noqa: E402
from app.providers.azure_openai import AzureOpenAIChatProvider  # noqa: E402
from app.services.azure_openai_service import AzureOpenAIService  # noqa: E402

DEFAULT_PROMPT = "What is the capital of France?"


def parse_arguments() -> argparse.Namespace:
    """Parse an optional harmless prompt for the connection check."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--prompt",
        default=DEFAULT_PROMPT,
        help="prompt to send to the configured deployment",
    )
    return parser.parse_args()


def main() -> None:
    """Run one Azure OpenAI request and print the provider-independent result."""

    arguments = parse_arguments()
    settings = get_settings()
    # prompt = "What is the capital of France?"
    provider = AzureOpenAIChatProvider(
        endpoint=settings.azure_openai_endpoint,
        api_key=settings.azure_openai_api_key,
    )
    service = AzureOpenAIService(
        provider,
        deployment_name=settings.azure_openai_deployment,
    )
    completion = service.complete(arguments.prompt)
    print(
        json.dumps(
            {
                "deployment_name": completion.deployment_name,
                "content": completion.content,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
