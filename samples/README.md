# Sample invoices

The project uses a generated golden corpus of 12 fictional invoices plus one Dutch fuel receipt in English, Dutch, German, and French. `manifest.json` records the expected document type, normalized fields, and policy outcomes. No private document or random internet scrape belongs in this repository.

Inspect the committed manifest with:

```bash
jq '{documents: length, pages: ([.[].pages] | add)}' samples/manifest.json
```

Evaluate the complete golden corpus against the configured live Azure resource with:

```bash
cd backend
uv run --locked --no-sync python ../playground/analyze_document_intelligence_samples.py --all
```

The extraction evaluator routes each manifest entry to `prebuilt-invoice` or `prebuilt-receipt`,
prints normalized fields, and continues past individual provider failures. Running it consumes 13
Azure analyze transactions across 14 pages. The selected complete-pipeline evaluator runs five
representative documents through classification, Document Intelligence extraction, deterministic
validation, and GL suggestion:

```bash
cd backend
uv run --locked --no-sync python ../playground/run_financial_document_pipeline.py
```

The committed set contains eleven PDFs and two PNG images. VAT values are fictional checksum examples and are never presented as verified business registrations.

Microsoft's official sample invoice is downloaded locally for the first Azure provider check and ignored by Git:

```bash
curl -L \
  https://raw.githubusercontent.com/Azure-Samples/cognitive-services-REST-api-samples/master/curl/form-recognizer/sample-invoice.pdf \
  -o samples/sample-invoice.pdf
```

Optional external research datasets:

- [FATURA](https://zenodo.org/records/8261508): 10,000 synthetic English invoices across 50 layouts, CC BY 4.0.
- [DocILE](https://docile.rossum.ai/): annotated and synthetic business documents with research access.
- [CORD](https://github.com/clovaai/cord): Indonesian receipts, useful for expanding receipt evaluation.
- [SROIE](https://arxiv.org/abs/2103.10213): scanned receipt OCR benchmark.
