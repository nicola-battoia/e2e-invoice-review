"""Run Azure Document Intelligence against the fictional sample corpus.

Run from ``backend`` so the locked project environment is used:

    uv run --locked --no-sync python ../playground/analyze_document_intelligence_samples.py
    uv run --locked --no-sync python ../playground/analyze_document_intelligence_samples.py --all
"""

import argparse
import json
import sys
from collections.abc import Iterable
from pathlib import Path
from time import monotonic, sleep

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIRECTORY = REPOSITORY_ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIRECTORY))

from app.config import get_settings  # noqa: E402
from app.providers.azure_document_intelligence import (  # noqa: E402
    AzureDocumentIntelligenceProvider,
)
from app.schemas.financial_document import FinancialDocumentType  # noqa: E402
from app.services.document_intelligence_service import (  # noqa: E402
    DocumentAnalysis,
    DocumentIntelligenceService,
)

DEFAULT_SAMPLES = (
    "01-en-happy-classic.pdf",
    "13-nl-fuel-receipt.png",
)


def parse_arguments() -> argparse.Namespace:
    """Parse the optional full-corpus switch."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--all",
        action="store_true",
        help="analyze all 13 fictional documents from samples/manifest.json",
    )
    return parser.parse_args()


def print_analysis(analysis: DocumentAnalysis) -> None:
    """Print raw field JSON and the normalized Pydantic extraction without writing files."""

    output = {
        "filename": analysis.document_path.name,
        "model_id": analysis.model_id,
        "raw_field_names": list(analysis.raw_fields),
        "raw_fields": {
            name: field.model_dump(by_alias=True, mode="json")
            for name, field in analysis.raw_fields.items()
        },
        "normalized": analysis.result.model_dump(mode="json"),
    }
    print(json.dumps(output, indent=2, sort_keys=True))


def manifest_samples() -> list[tuple[Path, FinancialDocumentType]]:
    """Return every fictional corpus document with its expected document type."""

    manifest = json.loads((REPOSITORY_ROOT / "samples" / "manifest.json").read_text())
    samples_directory = REPOSITORY_ROOT / "samples" / "generated"
    return [
        (samples_directory / entry["filename"], FinancialDocumentType(entry["document_type"]))
        for entry in manifest
    ]


def default_samples() -> list[tuple[Path, FinancialDocumentType]]:
    """Return one invoice and one receipt for a low-usage spot check."""

    return [
        sample
        for sample in manifest_samples()
        if sample[0].name in DEFAULT_SAMPLES
    ]


def analyze_samples(
    service: DocumentIntelligenceService,
    samples: Iterable[tuple[Path, FinancialDocumentType]],
) -> list[DocumentAnalysis]:
    """Analyze samples sequentially, leaving at least one second between request starts."""

    analyses = []
    previous_request_started_at: float | None = None
    failures = []
    for document_path, document_type in samples:
        if previous_request_started_at is not None:
            sleep(max(0, 1 - (monotonic() - previous_request_started_at)))
        previous_request_started_at = monotonic()
        try:
            analysis = service.analyze(document_path, document_type)
        except Exception as error:
            failures.append(document_path.name)
            print(json.dumps({"filename": document_path.name, "error": str(error)}))
            continue
        analyses.append(analysis)

    if failures:
        raise RuntimeError(f"Document Intelligence failed for: {', '.join(failures)}")
    return analyses


def main() -> None:
    """Analyze one sample of each type, or the complete fictional corpus."""

    arguments = parse_arguments()
    settings = get_settings()
    provider = AzureDocumentIntelligenceProvider(
        endpoint=settings.document_intelligence_endpoint,
        key=settings.document_intelligence_key,
    )
    service = DocumentIntelligenceService(provider)
    samples = manifest_samples() if arguments.all else default_samples()
    for analysis in analyze_samples(service, samples):
        print_analysis(analysis)


if __name__ == "__main__":
    main()
