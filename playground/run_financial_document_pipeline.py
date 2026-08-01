"""Run the chained financial-document pipeline against selected fictional samples.

Run from ``backend`` with the locked environment and local ``.env`` present:

    uv run --locked --no-sync python ../playground/run_financial_document_pipeline.py

Edit ``SAMPLE_FILENAMES`` below to choose different corpus documents. This
script intentionally has no command-line arguments.
"""

import json
import sys
from pathlib import Path
from time import monotonic, sleep

import nest_asyncio

sys.path.append(
    str((REPOSITORY_ROOT := Path(__file__).resolve().parents[1]) / "backend")
)

from app.accounting.catalog import get_gl_account  # noqa: E402
from app.pipeline import build_financial_document_pipeline  # noqa: E402
from app.schemas.financial_document import ExtractionField, Money  # noqa: E402

nest_asyncio.apply()

SAMPLE_FILENAMES = (
    "01-en-happy-classic.pdf",
    "06-de-invalid-vendor-vat.pdf",
    "08-en-total-mismatch.pdf",
    "09-nl-missing-po.pdf",
    "13-nl-fuel-receipt.png",
)


def _money_amount(field: ExtractionField[Money]) -> str | None:
    if field.value is None:
        return None
    return str(field.value.amount)


def main() -> None:
    """Run selected samples through extraction, validation, and GL suggestion."""

    manifest = json.loads((REPOSITORY_ROOT / "samples" / "manifest.json").read_text())
    expected_by_filename = {entry["filename"]: entry for entry in manifest}
    samples_directory = REPOSITORY_ROOT / "samples" / "generated"
    pipeline = build_financial_document_pipeline()
    matched = 0
    valid_gl_suggestions = 0
    previous_request_started_at: float | None = None

    for filename in SAMPLE_FILENAMES:
        if previous_request_started_at is not None:
            sleep(max(0, 1 - (monotonic() - previous_request_started_at)))
        previous_request_started_at = monotonic()

        context = pipeline.run(samples_directory / filename)
        context.gl_suggestion
        if (
            context.classification is None
            or context.extraction is None
            or context.gl_suggestion is None
        ):
            raise RuntimeError(
                f"Pipeline completed without all expected outputs for {filename}."
            )

        expected = expected_by_filename[filename]
        actual_policy_codes = {
            issue.code
            for issue in context.validation_issues
            if issue.code != "low_confidence"
        }
        expected_policy_codes = set(expected["expected_issue_codes"])
        matches = (
            context.classification.document_type == expected["document_type"]
            and actual_policy_codes == expected_policy_codes
        )
        matched += matches
        gl_catalog_valid = (
            get_gl_account(context.gl_suggestion.account_code) is not None
        )
        valid_gl_suggestions += gl_catalog_valid

        extraction = context.extraction
        print(
            json.dumps(
                {
                    "filename": filename,
                    "classification": context.classification.document_type,
                    "model_id": context.model_id,
                    "vendor_name": extraction.vendor_name.value,
                    "vendor_vat_id": extraction.vendor_vat_id.value,
                    "customer_name": extraction.customer_name.value,
                    "customer_vat_id": extraction.customer_vat_id.value,
                    "currency": extraction.currency.value,
                    "subtotal": _money_amount(extraction.subtotal),
                    "total_tax": _money_amount(extraction.total_tax),
                    "total": _money_amount(extraction.invoice_total),
                    "line_item_count": len(extraction.line_items),
                    "expected_policy_codes": sorted(expected_policy_codes),
                    "issues": [
                        issue.model_dump(mode="json")
                        for issue in context.validation_issues
                    ],
                    "gl_suggestion": context.gl_suggestion.model_dump(mode="json"),
                    "gl_catalog_valid": gl_catalog_valid,
                    "matches_manifest": matches,
                },
                indent=2,
                sort_keys=True,
            )
        )

    print(f"Matched {matched}/{len(SAMPLE_FILENAMES)} selected pipeline samples.")
    print(
        f"Validated {valid_gl_suggestions}/{len(SAMPLE_FILENAMES)} "
        "GL suggestions against the fixed catalog."
    )


if __name__ == "__main__":
    main()
