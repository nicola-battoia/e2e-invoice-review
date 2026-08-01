# Build-along guide

The complete guided build lives at <https://learn.datalumina.com/docs/invoice-review>. This local guide records the first checkpoint represented by the `main` branch.

## Starter outcome

The repository installs reproducibly, starts a minimal FastAPI service and React interface, and includes the business brief plus fictional source documents.

## Why this boundary exists

The starter removes the completed workflow while preserving every prerequisite needed to build it. You begin with the user, the source documents, and explicit service boundaries instead of reverse-engineering a finished application.

## Commands

```bash
cd backend
uv sync --locked

cd ../frontend
pnpm install --frozen-lockfile

cd ..
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
./scripts/dev.sh --check
./scripts/dev.sh
```

## Important locations

- `docs/client-brief.md`: the recurring finance problem and definition of done
- `docs/architecture.md`: the intended boundaries and data flow
- `samples/`: the fictional evaluation corpus and manifest
- `backend/app/main.py`: the initial API boundary
- `frontend/src/App.tsx`: the initial interface boundary

## What you should observe

- `GET http://localhost:8000/health` returns `{"status":"ok"}`.
- `http://localhost:5173` shows the Invoice Review starter screen.
- No Azure request occurs at this checkpoint.

## Checkpoint

- [ ] Locked backend and frontend installs succeed.
- [ ] Backend lint passes.
- [ ] Frontend type-check, lint, and production build pass.
- [ ] `./scripts/dev.sh --check` reports that Invoice Review is ready to start.
- [ ] The health endpoint and starter screen load locally.

Continue with the [online tutorial](https://learn.datalumina.com/docs/invoice-review).

## Azure OpenAI connection check

### Outcome

The shared Azure OpenAI Responses provider sends reusable prompt text to the
configured Azure AI Foundry deployment and validates strict structured output.
PydanticAI and Azure client types remain contained inside the adapter.

### Why

Connection details and credentials belong in `backend/.env`, loaded only by
`app.config`. This avoids copying credentials into scripts or application code
and leaves the same provider ready for document classification and GL suggestion.
Prompt text lives separately under `app/services/prompts/`, so application
services can reuse it with another structured-output provider.

### Commands

```bash
cd backend
uv run --locked --no-sync ruff check app ../playground
uv run --locked --no-sync python ../playground/check_azure_openai_responses.py
```

### What you should observe

The check makes one Responses request using `AZURE_OPENAI_ENDPOINT`,
`AZURE_OPENAI_API_KEY`, and `AZURE_OPENAI_DEPLOYMENT` from `backend/.env`. It
prints the configured deployment name and the strict status
`INVOICE_REVIEW_CONNECTION_OK`. The script has no command-line arguments.

### Provider usage and cleanup

Each run makes one token-metered Azure OpenAI request and sends no document or
local file. It writes no local output, so no cleanup command is needed. Run it
only against the local fictional/demo configuration; the subscription's Azure
OpenAI pricing and retention settings apply.

## Document Intelligence provider check

### Outcome

The application service chooses `prebuilt-invoice` for invoices and
`prebuilt-receipt` for receipts. The Azure adapter validates its SDK-free JSON
with Pydantic, then returns a normalized, typed financial-document extraction.

### Why

Invoices and receipts use different prebuilt schemas. The shared Pydantic model
keeps values, source text, confidence, and provenance together while allowing
receipt merchant, transaction date, and total to map deterministically to the
common vendor, invoice-date, and invoice-total fields. Keeping model selection
in a small service makes that policy visible, while keeping the Azure client in
the adapter prevents Azure SDK types from entering the application layer.

### Commands

```bash
cd backend
uv run --locked --no-sync ruff check app ../playground
uv run --locked --no-sync python ../playground/analyze_document_intelligence_samples.py
uv run --locked --no-sync python ../playground/analyze_document_intelligence_samples.py --all
```

### What you should observe

The default playground check prints raw field JSON and normalized Pydantic JSON
for the fictional English invoice `01-en-happy-classic.pdf` using
`prebuilt-invoice` and the fictional Dutch fuel receipt
`13-nl-fuel-receipt.png` using `prebuilt-receipt`. Add `--all` to evaluate all
12 invoices and the receipt.

### Provider usage and cleanup

The default playground run makes two analyze requests across two one-page
documents. The `--all` corpus run makes 13 requests across 14 pages. Both stay
within the F0 tier's first-two-pages-per-document limit, 500-page monthly
allowance, one-request-per-second limit, and the application's 4 MB upload
policy. It writes no local output files. Azure retains analyze responses for up
to 24 hours, then removes them automatically; no local cleanup command is
required. Do not run it against real invoices or receipts.

## Azure OpenAI document classification

### Outcome

The first pipeline step sends a fictional PDF, PNG, or JPEG to the configured Azure OpenAI
deployment through the Responses API. PydanticAI constrains the provider response to one
strict field whose value is `invoice`, `receipt`, or `other`. A dedicated classification service
validates the file, imports its reusable prompt, and calls the shared structured-output provider.

### Why

Classification happens before Document Intelligence model selection, so an invoice can be
routed to `prebuilt-invoice` and a receipt to `prebuilt-receipt`. The `other` label prevents
an unrelated or unreadable upload from being forced into a financial-document workflow.
Keeping the output to one provider-independent Pydantic model makes this step easy to inspect
and reuse in later orchestration. The pipeline step itself only controls sequencing and the
unsupported-`other` branch; it does not construct clients, read settings, or contain prompts.

### Commands

```bash
cd backend
uv sync --locked
uv run --locked --no-sync ruff check app ../playground
uv run --locked --no-sync python ../playground/classify_document_samples.py
```

### What you should observe

The playground evaluator has no command-line arguments. It reads its three selected filenames
from `SAMPLE_FILENAMES`, prints the expected and actual label for each document, and finishes
with `Matched 3/3 selected samples.` when every classification matches the fictional manifest.
Edit that tuple in the script to evaluate different generated samples.

### Provider usage and cleanup

The default evaluator makes three token-metered Azure OpenAI Responses requests: one PDF
invoice, one scanned PNG invoice, and one PNG receipt. The source bytes are sent to the
configured Azure deployment, and the subscription's pricing and retention settings apply.
The script writes no output files, so no local cleanup is needed. Use only the fictional
corpus under `samples/generated/`.

### Checkpoint

- [ ] The locked backend install succeeds with `pydantic-ai-slim[openai]==2.11.0`.
- [ ] Ruff passes for `backend/app` and `playground`.
- [ ] The selected invoice PDF, invoice image, and receipt image receive their expected labels.

## Chained extraction, validation, and GL categorization

### Outcome

The financial-document pipeline now runs four explicit synchronous steps in order:
classification, Document Intelligence extraction, deterministic validation, and Azure OpenAI GL
categorization. The extraction step routes the strict classification to `prebuilt-invoice` or
`prebuilt-receipt`, then keeps the existing provider-independent Pydantic mapping, source evidence,
and raw diagnostic fields in the pipeline context. A classification of `other` stops before an
extraction request is made.

The validation step collects every error and warning without changing extracted values. Invoice
rules validate the required identities and fields, supplier and customer EU VAT identifiers,
Northstar customer identity, date order, positive totals, and subtotal-plus-VAT reconciliation.
Receipt rules use their separate paid-expense policy. Both policies use a one-cent tolerance and
warn when primary confidence is below 80 percent; invoices also warn when the PO is missing.

The GL step sends only normalized financial fields—not the source document, raw Azure response, or
validation findings—to Azure OpenAI. Strict structured output selects one code from a fixed
ten-account tutorial catalog and includes a confidence plus a short reason. Application code
resolves the official account name from the catalog, so the model cannot create accounting policy
or mark its suggestion as approved. Its service imports reusable prompt text from
`app/services/prompts/gl_categorization.py` and supplies the catalog plus document fields as JSON.

### Why

Each pipeline step has one reason to change and declares the context it requires. Azure SDK types
remain inside provider adapters, while ordinary Python owns VAT, arithmetic, the GL catalog, and
company policy. That separation lets later orchestration consume normalized extraction, structured
issues, and a reviewable suggestion without allowing a model response to become business policy.
Classification and GL categorization share one Azure Responses adapter, while their independent
services own their inputs, prompts, output schemas, and post-response rules.

### Commands

```bash
cd backend
uv run --locked --no-sync ruff check app ../playground
uv run --locked --no-sync python ../playground/run_financial_document_pipeline.py
```

### What you should observe

The evaluator has no command-line arguments. It reads five filenames from `SAMPLE_FILENAMES` and
prints the classification, selected Document Intelligence model, representative normalized fields,
line-item count, structured validation issues, and the suggested GL code, name, confidence, and
reason. The happy invoice and receipt have no policy errors, while the invalid-VAT, total-mismatch,
and missing-PO documents expose their matching corpus issue codes. Low-confidence warnings may also
appear because they reflect the live extraction.

The final lines are `Matched 5/5 selected pipeline samples.` when classification, extraction, and
policy findings agree with the fictional manifest, followed by `Validated 5/5 GL suggestions
against the fixed catalog.` Edit `SAMPLE_FILENAMES` to change this explicit spot check.

### Provider usage and cleanup

The default evaluator makes ten token-metered Azure OpenAI Responses requests—five document
classifications and five text-only GL suggestions—and five Azure Document Intelligence analyze
requests across five one-page fictional documents. Requests are sequential and respect the
document-analysis F0 rate interval. The script writes no output files, so no local cleanup is
needed. Use only the fictional corpus under `samples/generated/`; provider pricing and retention
settings still apply.

### Checkpoint

- [ ] Ruff passes for the backend and playground scripts.
- [ ] Invoices use `prebuilt-invoice`; the receipt uses `prebuilt-receipt`.
- [ ] Normalized supplier, customer, VAT, dates, currency, totals, and line items are visible.
- [ ] EU VAT, invoice arithmetic, receipt arithmetic, PO, and confidence findings are structured.
- [ ] The five selected fictional samples match their expected policy codes.
- [ ] Every GL suggestion resolves to one fixed catalog account with confidence and reasoning.
