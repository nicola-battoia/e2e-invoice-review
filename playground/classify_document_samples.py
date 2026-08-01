"""Classify selected fictional documents with Azure OpenAI.

Run from ``backend`` with the locked environment and local ``.env`` present:

    uv run --locked --no-sync python ../playground/classify_document_samples.py

Edit ``SAMPLE_FILENAMES`` below to choose different corpus documents. This
script intentionally has no command-line arguments.
"""

import json
import sys
from pathlib import Path

import nest_asyncio

sys.path.append(
    str((REPOSITORY_ROOT := Path(__file__).resolve().parents[1]) / "backend")
)

from app.config import get_settings  # noqa: E402
from app.providers.azure_openai_responses import (  # noqa: E402
    AzureOpenAIResponsesProvider,
)
from app.services.document_classification_service import (  # noqa: E402
    DocumentClassificationService,
)

nest_asyncio.apply()

SAMPLE_FILENAMES = (
    "01-en-happy-classic.pdf",
    "11-fr-scan-quality.png",
    "13-nl-fuel-receipt.png",
)


def expected_document_types() -> dict[str, str]:
    """Load expected labels for the fictional corpus."""

    manifest_path = REPOSITORY_ROOT / "samples" / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    return {entry["filename"]: entry["document_type"] for entry in manifest}


def main() -> None:
    """Classify the samples selected in this file and print each comparison."""

    settings = get_settings()
    provider = AzureOpenAIResponsesProvider(
        endpoint=settings.azure_openai_endpoint,
        deployment_name=settings.azure_openai_deployment,
        api_key=settings.azure_openai_api_key,
    )
    classifier = DocumentClassificationService(provider)
    expected_types = expected_document_types()
    samples_directory = REPOSITORY_ROOT / "samples" / "generated"
    correct = 0

    for filename in SAMPLE_FILENAMES:
        document_path = samples_directory / filename
        classification = classifier.classify(document_path)
        expected = expected_types[filename]
        matches = classification.document_type == expected
        correct += matches
        print(
            json.dumps(
                {
                    "filename": filename,
                    "expected": expected,
                    "actual": classification.document_type,
                    "matches": matches,
                }
            )
        )

    print(f"Matched {correct}/{len(SAMPLE_FILENAMES)} selected samples.")


if __name__ == "__main__":
    main()
