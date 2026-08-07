# Implementation journal

This journal records the application from its minimal foundation through document processing,
review workflows, Azure deployment, and backend-owned Microsoft identity.

## Foundation baseline

The repository installs reproducibly, starts a minimal FastAPI service and React interface, and includes the business brief plus fictional source documents.

## Why this boundary exists

The initial baseline kept only the user, fictional source documents, locked environments, and
explicit service boundaries. The later milestones below add the working application incrementally.

## Commands

```bash
cd backend
uv sync --locked

cd ../frontend
pnpm install --frozen-lockfile

cd ..
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
./dev.sh
```

## Important locations

- `docs/client-brief.md`: the recurring finance problem and definition of done
- `docs/architecture.md`: the intended boundaries and data flow
- `samples/`: the fictional evaluation corpus and manifest
- `backend/app/main.py`: the initial API boundary
- `frontend/src/App.tsx`: the initial interface boundary

## What you should observe

- `GET http://localhost:8000/health` returns `{"status":"ok"}`.
- `http://localhost:5173` shows the initial Invoice Review screen.
- No Azure request occurs at this checkpoint.

## Verification record

- [ ] Locked backend and frontend installs succeed.
- [ ] Backend lint passes.
- [ ] Frontend type-check, lint, and production build pass.
- [ ] `./dev.sh` starts the backend and frontend together.
- [ ] The health endpoint and initial screen load locally.

The next milestone validates the Azure OpenAI connection boundary.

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

### Verification record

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
ten-account Northstar catalog and includes a confidence plus a short reason. Application code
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

### Verification record

- [ ] Ruff passes for the backend and playground scripts.
- [ ] Invoices use `prebuilt-invoice`; the receipt uses `prebuilt-receipt`.
- [ ] Normalized supplier, customer, VAT, dates, currency, totals, and line items are visible.
- [ ] EU VAT, invoice arithmetic, receipt arithmetic, PO, and confidence findings are structured.
- [ ] The five selected fictional samples match their expected policy codes.
- [ ] Every GL suggestion resolves to one fixed catalog account with confidence and reasoning.

## FastAPI review API

For the complete route contract, request examples, lifecycle, and pipeline diagrams, see
[`api-layer.md`](api-layer.md).

### Outcome

The backend now exposes the existing financial-document pipeline through a lightweight FastAPI
interface designed for the later React review flow. Upload and processing are separate actions: an
upload is validated, saved under a generated filename, and recorded in SQLite before the user
chooses to trigger any paid provider call. Processing then runs classification, Document
Intelligence extraction, deterministic validation, and GL suggestion synchronously and persists
the provider-independent result.

One review resource supports document preview, history, typed field corrections, reviewer-owned GL
selection, approval, rejection with a reason, and explicit deletion. Corrected fields keep the
source-document content evidence but are marked with `source: "reviewer"`; deterministic validation
runs again after every correction. Approval is blocked while any policy error remains or until the
reviewer selects an account from `GET /api/gl-accounts`. The model's suggestion is never selected
automatically.

The API does not send email. Email ingestion and sending remain outside this local application's
boundary. The correction-email slice exposes only an on-demand draft that Maya can copy.

### Why

HTTP parsing and status-code translation live in `app/invoices/routes.py`, workflow transitions and
file validation live in `app/invoices/service.py`, and SQLAlchemy/SQLite access lives in
`app/invoices/repository.py`. Azure construction remains lazy, so `/health`, uploads, history, and
OpenAPI work without provider credentials. Normal FastAPI `def` handlers keep the synchronous
SQLite and Azure clients off the async event loop, while fixed localhost CORS origins prepare the
API for the Vite frontend without adding authentication or deployment concerns.

The review lifecycle is explicit:

```text
uploaded -> processing -> ready -> approved
                |           |
                v           v
              failed      rejected
```

A failed review can be processed again, and processing an already completed review returns its
stored result instead of repeating paid Azure calls.

### API workflow

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Check local API readiness without loading Azure settings. |
| `POST` | `/api/reviews` | Upload one multipart PDF, PNG, or JPEG up to 4 MB. |
| `GET` | `/api/reviews` | List compact review history, newest first. |
| `GET` | `/api/reviews/{id}` | Fetch the complete current review. |
| `GET` | `/api/reviews/{id}/document` | Stream the original upload for inline preview. |
| `POST` | `/api/reviews/{id}/process` | Run and persist the four-step provider pipeline. |
| `PATCH` | `/api/reviews/{id}` | Correct normalized fields and/or select a GL account. |
| `POST` | `/api/reviews/{id}/approve` | Approve a ready, error-free review with a selected GL account. |
| `POST` | `/api/reviews/{id}/reject` | Reject a ready review with a reason. |
| `POST` | `/api/reviews/{id}/correction-email` | Generate an eligible read-only draft without storing or sending it. |
| `DELETE` | `/api/reviews/{id}` | Delete the review row and locally stored document. |
| `GET` | `/api/gl-accounts` | Return the fixed selectable Northstar GL catalog. |

### Commands

```bash
cd backend
uv run --locked --no-sync ruff check app ../playground
uv run --locked --no-sync uvicorn app.main:app --reload

curl http://localhost:8000/health
curl -F "file=@../samples/generated/01-en-happy-classic.pdf" \
  http://localhost:8000/api/reviews
curl -X POST http://localhost:8000/api/reviews/REVIEW_ID/process
curl -X PATCH http://localhost:8000/api/reviews/REVIEW_ID \
  -H "Content-Type: application/json" \
  -d '{"fields":{"purchase_order":"PO-REVIEWED"},"selected_gl_account_code":"6100"}'
curl -X POST http://localhost:8000/api/reviews/REVIEW_ID/approve
curl -X DELETE http://localhost:8000/api/reviews/REVIEW_ID
```

Replace `REVIEW_ID` with the `id` returned by the upload. Use `POST
/api/reviews/REVIEW_ID/reject` with `{"reason":"Supplier correction required."}` instead of
approval when reviewing the rejection branch. Interactive request and response documentation is
available at `http://localhost:8000/docs`.

### What you should observe

- Upload returns `201` with status `uploaded`; it does not contact Azure.
- Process returns status `ready`, normalized evidence, all deterministic issues, a GL suggestion,
  and `approval_blockers` for the frontend to display.
- An unsupported document ends in `failed` and returns `422`; provider or configuration failures
  also remain visible as a retryable `failed` review.
- PATCH returns revalidated fields, and each corrected field reports `source: "reviewer"`.
- Approval returns `409` until validation errors are fixed and a valid catalog account is selected.
- The source file and SQLite database stay under ignored `backend/data/`; DELETE removes the source
  file and its review history row.

### Provider usage and cleanup

`POST /api/reviews/{id}/process` contacts Azure for the core review. For one supported document it
makes two token-metered Azure OpenAI Responses requests (classification and GL suggestion) and one
Azure Document Intelligence analysis request. The optional correction-email endpoint makes one
additional text-only Azure OpenAI call. All other API operations are local. Use only the fictional
corpus, and delete each review with `DELETE /api/reviews/{id}` after the walkthrough when you do not
want to retain its local history.

### Verification record

- [ ] Ruff passes for `backend/app` and `playground`.
- [ ] `/health` and `/docs` load without Azure credentials.
- [ ] PDF, PNG, and JPEG signature checks reject spoofed, empty, unsupported, and over-4-MB files.
- [ ] Upload and process remain separate, and a completed process is not billed twice on retry.
- [ ] Corrections re-run deterministic policy and expose reviewer provenance.
- [ ] Approval requires no validation errors plus an explicit valid GL selection.
- [ ] Rejection stores a non-empty reason, and finalized reviews cannot be edited.
- [ ] Deletion removes both the SQLite history row and local source document.

## Welcome upload and analysis screen

### Outcome

The React application now opens on one responsive Northstar welcome screen. A finance reviewer can
select or drop one PDF, PNG, or JPEG, inspect a browser-local preview, and explicitly start analysis.
The interface uploads the document first, then calls the existing synchronous review pipeline, and
finishes with a compact summary of its document type, validation counts, approval blockers, and GL
suggestion.

The frontend keeps the six meaningful states visible: idle, selected, uploading, processing, ready,
and error. If processing fails after upload, the retained review ID lets the user retry only the
pipeline call instead of storing a duplicate document. Detailed field editing, decisions, history,
and deletion remain later interface slices.

### Why

File selection and preview use native browser APIs, so no document leaves the browser before the
reviewer selects **Analyze document**. HTTP stays behind the typed `src/lib/api.ts` boundary, which
decodes untrusted JSON and maps the backend's snake-case response into the smaller application model
needed by this screen. `src/lib/env.ts` is the only module that reads `VITE_API_BASE_URL`. React owns
the local workflow with a reducer; no router, global state library, HTTP wrapper, or component
framework is needed.

### Commands

```bash
cd frontend
pnpm install --frozen-lockfile
pnpm exec tsc -b --pretty false
pnpm lint
pnpm build
pnpm dev

cd ../backend
uv run --locked --no-sync ruff check app ../playground
uv run --locked --no-sync uvicorn app.main:app --reload
```

Open `http://localhost:5173`, choose a fictional document such as
`samples/generated/01-en-happy-classic.pdf`, inspect its preview, and select **Analyze document**.
The frontend uses `VITE_API_BASE_URL` from `frontend/.env`, which defaults to
`http://localhost:8000` in the committed example.

### What you should observe

- Selecting a valid PDF or image shows its local preview, format, and size without a network call.
- Empty, unsupported, multiple, and over-4-MB selections show an accessible local error.
- **Analyze document** sends `POST /api/reviews` and waits for its `201 uploaded` response before
  sending `POST /api/reviews/{id}/process`.
- Upload and processing have separate, honest progress messages without simulated percentages.
- A successful process shows the classified type, error and warning counts, approval-blocker count,
  and catalog-validated GL suggestion.
- Upload errors retain the selected file. Processing errors retain the uploaded review ID, and a
  retry uses the process endpoint without creating another upload.
- A processing `422` asks for a different invoice or receipt; a `409` asks the reviewer to wait and
  retry the existing review.

### Provider usage and cleanup

File selection and local preview make no request. `POST /api/reviews` writes the fictional document
and review row locally but makes no Azure call. For one supported document,
`POST /api/reviews/{id}/process` makes two token-metered Azure OpenAI Responses requests
(classification and GL suggestion) plus one Azure Document Intelligence analysis request. Do not
use private or real financial documents for this walkthrough.

The welcome slice intentionally has no deletion control. To remove the locally stored source and
SQLite review row after the walkthrough, replace `REVIEW_ID` with the upload response's `id`:

```bash
curl -X DELETE http://localhost:8000/api/reviews/REVIEW_ID
```

### Verification record

- [ ] The locked frontend install, TypeScript build, ESLint, and production build pass.
- [ ] Missing or invalid `VITE_API_BASE_URL` fails clearly during application startup.
- [ ] PDF and PNG previews work without uploading either file.
- [ ] File selection works with mouse, keyboard, and drag-and-drop at desktop and narrow widths.
- [ ] Upload and process requests occur in order, and active controls prevent duplicate submission.
- [ ] The happy-path fictional invoice reaches the compact ready summary.
- [ ] Backend, validation, unsupported-document, conflict, and provider errors remain visible and
  recoverable as appropriate.
- [ ] A process retry reuses the existing review ID.

## Complete frontend review workflow and correction email

### Outcome

The React application now covers the complete internal state machine without a router: welcome,
local preview and upload, estimated processing, editable review, accepted or rejected decision,
and local history. A persistent header exposes **New review** and **History** from every screen and
releases transient object URLs whenever the reviewer leaves an upload.

Processing displays four explicit estimated stages at 0, 2.5, 6, and 7.5 seconds while the single
synchronous process request is open. Timers stop on completion, failure, and unmount. A successful
response opens the review immediately; a provider failure retains the stored review ID so retrying
calls only the process endpoint.

Invoice and receipt forms expose every normalized field with source text, provenance, and
confidence. Structured issues render generically with errors first and link to matching inputs.
Reviewers can add or remove complete line-item rows, explicitly choose or override the suggested GL
account, and keep all edits local until **Accept**. Accept PATCHes only changed fields and the GL
selection, uses the revalidated response, and approves only when `approval_blockers` is empty.
Warnings remain visible without blocking approval.

Rejection requires a 1–500 character reason and explains that unsaved edits are excluded. Finalized
reviews reopen read-only. History lists uploaded, processing, failed, ready, approved, and rejected
states; each can be reopened for the appropriate process, retry, edit, or read-only action. Explicit
deletion waits for the backend's `204` before removing the row from the screen.

The backend now also exposes `POST /api/reviews/{id}/correction-email`. A backend-owned allowlist
computes `supplier_action_required` from supplier-fixable issue codes. Only a ready, eligible review
may request a draft. The shared strict Azure OpenAI provider receives normalized values and eligible
issues only—never the source document—and returns `{recipient_name, subject, body}`. The application
does not persist or send the draft. The frontend exposes read-only recipient, subject, and body plus
**Copy email** and **Close**, including clipboard-failure guidance.

Persisted invoice identities also feed the pure backend validator. A normalized supplier plus
invoice-number match returns `duplicate_invoice`; the generic frontend issue renderer displays it,
while duplicate policy remains entirely outside TypeScript.

### Why

The browser owns transient form and navigation state, while the backend remains authoritative for
validation, lifecycle transitions, catalog policy, and supplier-action eligibility. This keeps
unsaved edits explicit, prevents a model suggestion from becoming accounting policy, and lets every
server response replace the current provider-independent review safely. Correction-email inputs are
projected through a dedicated service so provider code cannot accidentally receive the source file,
raw extraction response, or internal-only findings such as low confidence and duplicate detection.

### Commands

```bash
cd backend
uv sync --locked
uv run --locked --no-sync ruff check app ../playground
uv run --locked --no-sync uvicorn app.main:app --reload

cd ../frontend
pnpm install --frozen-lockfile
pnpm exec tsc -b --pretty false
pnpm lint
pnpm build
pnpm dev

cd ..
git diff --check
```

Open `http://localhost:5173` and use only files under `samples/generated/`. To inspect the optional
draft contract directly after processing an eligible review, replace `REVIEW_ID` below:

```bash
curl -X POST http://localhost:8000/api/reviews/REVIEW_ID/correction-email
curl -X DELETE http://localhost:8000/api/reviews/REVIEW_ID
```

### What you should observe

- Welcome, upload, estimated processing, review, decisions, and history remain in one React page.
- The processing stage advances at the documented estimates but never delays a completed response.
- Invoice fields include both parties, VAT IDs, references, dates, currency, totals, and line items.
- Receipt fields include merchant details, transaction date/time, country, totals, VAT, tip, line
  items, and reviewer-owned GL expense categorization.
- Errors appear before warnings in the complete issue list, unknown future issue codes still render,
  and field-specific findings link to their inputs.
- Local changes show as unsaved, replacement line items are sent only when changed, and Accept
  remains unavailable until document-specific required values and a GL choice are present.
- A failed revalidation saves corrections but remains editable; a clean revalidation approves and
  shows an accepted read-only confirmation.
- Reject stores the reason, returns to a fresh welcome screen with confirmation, and reopens
  read-only from history.
- Eligible reviews generate a copyable correction-email draft. Ineligible requests return `409`,
  provider failures return `502`, and no email is stored or sent.
- Uploaded and failed history items expose process or retry; ready items resume editing; finalized
  items are read-only; confirmed deletion removes the item only after `204`.
- Keyboard focus is visible, dialogs close with Escape when idle, and the layout remains usable at
  narrow and wide viewport widths.

### Provider usage and cleanup

One supported process makes two token-metered Azure OpenAI calls—document classification and
text-only GL suggestion—plus one Azure Document Intelligence analysis. Generating a correction
email makes one optional additional text-only Azure OpenAI call. Upload, history, reads, corrections,
approval, rejection, and deletion are local. Use fictional samples only; provider pricing and
retention settings apply.

Delete each walkthrough review through its History control or with:

```bash
curl -X DELETE http://localhost:8000/api/reviews/REVIEW_ID
```

This removes both the SQLite row and local source file. The generated email is never persisted, so
it has no cleanup step.

### Verification record

- [ ] Locked backend and frontend installs succeed without changing either lockfile.
- [ ] Backend Ruff, frontend TypeScript, ESLint, production build, and `git diff --check` pass.
- [ ] Estimated progress and provider-failure retry reuse the same review ID.
- [ ] Happy invoice acceptance and explicit GL override survive history reopening.
- [ ] Missing or invalid supplier VAT, customer VAT mismatch, total mismatch, missing PO, and a
  generic duplicate issue render in the appropriate summary and field contexts.
- [ ] Receipt-specific fields and VAT-total policy are editable and revalidated.
- [ ] Revalidation failure stays editable; successful approval becomes read-only.
- [ ] Rejection, welcome confirmation, and rejected history reopening preserve the reason.
- [ ] Correction-email success, Copy/Close, ineligible state, and provider failure are visible.
- [ ] Every lifecycle state reopens correctly, confirmed deletion reaches the empty state, and the
  keyboard and responsive walkthrough passes.

## Password-protected Azure container deployment

> This milestone records the earlier shared-password deployment. The Microsoft-login slice below
> supersedes its password routes, cookies, secrets, and current operator commands.

### Outcome

The completed React and FastAPI application can now be built as one Linux/AMD64 image and deployed
to Azure Container Apps. FastAPI remains the only runtime server: a deployment entrypoint mounts the
compiled React files after the existing health, API, and documentation routes. The frontend and API
therefore share one HTTPS origin without changing the existing API contract.

The generated Container Apps hostname is protected twice. Azure ingress accepts traffic only from
one required IPv4 CIDR, and a password-only form then guards the UI, API, documentation, assets, and
uploaded documents. The only password exception is `/health`, which remains behind the Azure CIDR
restriction and lets startup, readiness, and liveness probes inspect the process. A successful login
creates an eight-hour signed `Secure`, `HttpOnly`, `SameSite=Strict` cookie; logout, expiry, password
rotation, or session-secret rotation invalidates it.

Two Bicep deployments create the test infrastructure: ACR Basic, Standard LRS Azure Files, Log
Analytics, a Container Apps consumption environment, Key Vault, a user-assigned identity, and one
Container App. The identity pulls the image and resolves versionless Key Vault secret references.
SQLite and uploads retain their existing `backend/data/` location, mounted from the 5-GB file share.
Single revision mode, one Uvicorn worker, and `minReplicas=1`/`maxReplicas=1` make the deployment's
low-concurrency deployment boundary explicit. The Azure Files volume uses only Container Apps-supported
UID, GID, file-mode, directory-mode, strict-cache, and `nobrl` mount options. Disabling SMB byte-range
lock requests is acceptable only for this enforced single-client test shape; never scale it out.

### Why

The deployment code stays under `services/`, so local `./dev.sh` behavior and the provider/domain
boundaries remain unchanged. The image uses locked pnpm and uv installs, contains no local `.env`,
sample corpus, database, upload, virtual environment, or Node build tools, and runs as an unprivileged
UID. ACR performs the build remotely, so deployment does not depend on a local Docker daemon.

The IP rule is the primary test boundary; the shared password is defense in depth, not production
identity. Key Vault keeps the provider keys and authentication secrets out of Bicep, image layers,
and Container App plain-text environment values. The vault requests seven-day soft delete and omits
the irreversible purge-protection switch. Immutable Git-SHA tags and digest-based deployment make
the active artifact and rollback target inspectable.

### Commands

Read the complete operator and recovery instructions in `services/azure/README.md`. The first run is:

```bash
az login
export SUBSCRIPTION_ID="replace-with-subscription-id"
az account set --subscription "$SUBSCRIPTION_ID"
az extension add --name containerapp --upgrade

export LOCATION=northeurope
export RESOURCE_GROUP=rg-invoice-review
export APP_NAME=invoice-review
export ALLOWED_IPV4_CIDR="replace-with-your-public-ip/32"

set -a
source backend/.env
set +a

read -r -s "INVOICE_REVIEW_PASSWORD?Application password: "
export INVOICE_REVIEW_PASSWORD
echo

./services/azure/deploy.sh
unset INVOICE_REVIEW_PASSWORD
```

Verify the committed slice before provisioning Azure:

```bash
cd backend
uv run --locked --no-sync ruff check app ../playground ../services

cd ../frontend
pnpm exec tsc -b --pretty false
pnpm lint
pnpm build

cd ..
az bicep build --file services/azure/foundation.bicep --stdout >/dev/null
az bicep build --file services/azure/application.bicep --stdout >/dev/null
bash -n services/azure/deploy.sh
git diff --check
```

### What you should observe

- The deploy script rejects a missing or differently named project resource group, missing provider
  values, passwords shorter than 16 characters, invalid app names, non-IPv4 CIDRs, mismatched
  subscriptions, and dirty working trees before provisioning. It never creates a resource group.
- The foundation deployment can be rerun without replacing the file share or stored review data.
- A deployment reports success only after the exact new revision is running at max scale and healthy;
  it never mistakes the previous active revision for the new deployment.
- Secret values never appear in source control, image build arguments, Bicep parameters, or normal
  script output.
- A non-allowlisted connection cannot reach `/health` or `/login`.
- On the allowlisted network, `/health` returns `{"status":"ok"}`, `/` redirects to `/login`, and
  unauthenticated `/api` calls return `401`.
- A wrong password sets no cookie. A correct password unlocks the same-origin application and API;
  logout returns to the login page.
- Azure reports one application container, one active revision, one configured replica, three
  health probes, the Azure Files mount, the managed identity, Key Vault references, and one allow
  restriction.
- Uploading a fictional document without processing, restarting the revision, and reopening
  history demonstrates that the SQLite row and source file survived on Azure Files.
- A later paid fictional walkthrough covers upload, processing, corrections, GL selection,
  approval or rejection, correction draft, history, and deletion.

### Provider usage and cleanup

Infrastructure deployment and `/health` do not call Azure OpenAI or Document Intelligence. ACR
build, Container Apps, ACR storage, Azure Files, Key Vault operations, and Log Analytics have their
own Azure meters. Processing a supported fictional document has the same provider usage as local
operation.

The deployment script never deletes Azure resources. The existing `rg-invoice-review` is shared with
Document Intelligence and Azure AI/OpenAI and must not be deleted as application cleanup. Any later
cleanup must resolve and remove only the application-hosting resources after explicit review. Key
Vault soft delete retains its name for seven days.

### Live deployment result — 2026-08-02

The application is deployed in the existing `rg-invoice-review` resource group. Final revision
`invoice-review--r20260802023050` is healthy with one replica and runs immutable image digest
`sha256:80a76625ea5658ced58653f116a0fb54408fbac000d81c428356de9992491974`. The only ingress allow
rule is the operator network's single-host IPv4 `/32`; the real hostname and address stay out of
source control.

An Azure-hosted ACR task outside that CIDR received `403` from `/`, `/login`, `/health`, and `/api`.
From the allowlisted network, health, shared-password login, secure cookie flags, protected UI/API,
docs, OpenAPI, document access, unsafe-redirect rejection, logout, and password rotation passed.
The pre-rotation cookie returned `401` after the final deployment.

A fictional upload survived a real revision restart with its database row and document hash intact.
Live fictional provider checks covered classification, Document Intelligence extraction,
deterministic validation, GL suggestion and selection, reviewer correction, approval,
supplier-correction drafting, rejection, history, and deletion. Current-revision logs contained no
runtime error lines or Key Vault secret values.

### Verification record

- [x] Ruff, TypeScript, ESLint, frontend production build, both Bicep builds, shell syntax, and
  `git diff --check` pass without changing either dependency lockfile.
- [x] The image builds remotely from the committed Git SHA and the app deploys by digest.
- [x] The allowlisted network reaches health and login; a second network reaches neither.
- [x] Login failure, login success, protected API/docs/document access, logout, and password rotation
  behave as documented.
- [x] The deployed revision has one container, one worker, one configured replica, and persistent
  `backend/data/` storage.
- [x] The complete fictional browser workflow passes and container logs expose no secrets.
- [x] A known-good ACR tag can be redeployed with `IMAGE_TAG_OVERRIDE`.

## Allowlisted Microsoft login and per-user reviews

### Outcome

The shared deployment password is removed. The public React shell first checks `GET /api/session`
and otherwise shows only **Sign in with Microsoft**. FastAPI owns a confidential authorization-code
flow for personal Microsoft accounts, calls Graph `/me`, admits only exact configured email
addresses, encrypts each MSAL token cache, and issues an eight-hour opaque application session.

Every review row has a stable owner user ID. History, processing, corrections, decisions,
correction drafting, deletion, duplicate checks, and source-file preview are all owner-scoped.
State-changing requests also require the session CSRF value and the exact configured frontend
origin. Outlook sending remains unavailable even though `Mail.Send` consent is retained for its
later explicit-action slice.

### Why

The browser never receives Microsoft access/refresh tokens or the client secret. Email controls
admission but `(issuer, subject)` controls identity, so an address is not used as a database primary
key. The allowlist stays in deployment configuration so removing an address blocks existing API
sessions after configuration reload. Existing unowned review rows are never assigned by guesswork;
startup stops until the operator backs up and explicitly clears the fictional legacy data.

### Commands

If the existing local database contains fictional reviews, stop the backend and move the unowned
database and uploads into an ignored, recoverable checkpoint before starting this schema. This is
the explicit reset; do not assign those rows to a guessed Microsoft account:

```bash
LEGACY_BACKUP_DIRECTORY="backend/data/legacy-before-microsoft-login-$(date -u +%Y%m%d%H%M%S)"
mkdir -p "$LEGACY_BACKUP_DIRECTORY"
mv backend/data/invoice-review.sqlite3 "$LEGACY_BACKUP_DIRECTORY/"
if [[ -d backend/data/uploads ]]; then
  mv backend/data/uploads "$LEGACY_BACKUP_DIRECTORY/"
fi
printf 'Legacy demo data moved to %s\n' "$LEGACY_BACKUP_DIRECTORY"
```

Starting the backend now creates a fresh owned schema. To recover the old demo, stop the backend,
move the new database/uploads to another checkpoint, and move the saved files back into
`backend/data/`.

Generate a local Fernet key without saving it in source control, copy both example environment
files, and fill in the confidential app values plus exact allowed accounts:

```bash
cd backend
uv run --locked --no-sync python -c \
  'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
uv sync --locked
uv run --locked --no-sync ruff check app ../playground ../services

cd ../frontend
pnpm install --frozen-lockfile
pnpm exec tsc -b --pretty false
pnpm lint
pnpm build
```

Create/update the separate personal-account confidential registration after setting the already
deployed HTTPS origin:

```bash
export PRODUCTION_BASE_URL="https://replace-with-container-app-origin"
./services/azure/provision-microsoft-auth.sh
```

Run the one-year credential command printed by that script, then copy the Client ID and secret into
`backend/.env` together with the generated Fernet key, exact allowed personal accounts, and the
local redirect/front-end values from `backend/.env.example`. Keep `frontend/.env` limited to
`VITE_API_BASE_URL=http://localhost:8000`.

For deployment, first snapshot the Azure Files share and clear the fictional legacy reviews through
the old UI. Export `LEGACY_DATA_RESET_CONFIRMED=true`, `MICROSOFT_CLIENT_ID`, the locally verified
`MICROSOFT_CLIENT_SECRET`, its UTC `MICROSOFT_CLIENT_SECRET_EXPIRES_AT`, and the comma-separated
`MICROSOFT_ALLOWED_EMAILS` in addition to the existing Azure provider variables, then run
`./services/azure/deploy.sh`. The script validates the exact Entra registration, stores the client
secret in Key Vault with its credential expiry, and creates a stable Fernet key there on first
deployment. The first auth-boundary rollout preserves the old Container App secret definitions only
until the password revision is inactive; it never passes the old password variables to the new
revision.

### What you should observe

- `/health` is public; the root renders the login shell and production API documentation is off.
- An unauthenticated review or GL request returns `401` JSON rather than frontend HTML.
- An allowed personal account enters the application and sees its display name/email in the header.
- An unlisted account finishes Microsoft authentication but receives no user, connection, or app
  session and returns to a clear access-denied login screen.
- Two allowed accounts have disjoint history and document access; cross-user review IDs return
  `404`.
- Missing/replayed callback state fails, and mutations with a missing token or wrong `Origin` return
  `403`.
- Logout revokes the database session. A backend restart preserves unexpired sessions and encrypted
  connection caches.
- The database contains only token hashes for browser credentials and encrypted MSAL/auth-flow
  values; application logs contain none of those values.

### Live local result — 2026-08-04

Local Microsoft login is working end to end after the recoverable legacy-database reset,
`provision-microsoft-auth.sh`, and confidential-app values in `backend/.env`.

The six pre-ownership fictional reviews and their uploads were moved into an ignored checkpoint
under `backend/data/` before the first owned-schema startup. `./dev.sh` now serves the login gate at
`http://localhost:5173`, keeps `/health` public on port 8000, and completes the backend-owned
authorization-code callback on port 8000.

Verified locally:

- an unauthenticated `/api/reviews` call returns `401` JSON;
- an allowlisted personal account signs in, sees its display name/email in the header, and completes
  the fictional upload/process/review/history workflow with owner-scoped data;
- a second allowlisted account has disjoint history and cannot open the first account's review IDs;
- an unlisted personal account finishes Microsoft authentication but receives no application session
  and returns to the access-denied login screen;
- logout revokes the session; callback replay and CSRF/Origin rejection behave as documented;
- Microsoft consent lists `User.Read` and `Mail.Send` only, and the UI exposes no Outlook send
  action.

### Live production result — 2026-08-07

The Microsoft-login slice now runs in the existing `invoice-review` Container App. Before migration,
Azure Files snapshot `2026-08-07T00:00:50.0000000Z` captured the old SQLite database and all five
legacy uploads. The five fictional reviews were deleted through the shared-password UI, followed by
an independent `integrity=ok`, zero-row, and zero-upload check.

Commit `3658342` passed the locked installs and all documented static/build checks. Deployment
preflight confirmed the personal-account Entra audience, disabled public-client flow, exact
localhost/production callbacks, and delegated `User.Read` plus `Mail.Send` only. The client-secret
version in Key Vault expires with its Entra credential at `2027-08-04T19:07:53Z`; the production
Fernet key is stable and has no routine expiry.

Revision `invoice-review--r20260807000504` first activated the owned schema. After hosted Microsoft
sign-in was confirmed, cleanup revision `invoice-review--r20260807101030` reused digest
`sha256:bea8b7fa4ebba1226be856c7ec81128154ccdb3dc69019c533b64b6d7b6be9a7` and removed the two
transitional Container App password-secret references. The obsolete values remain in Key Vault for
later manual retirement.

Verified on the deployed origin:

- one healthy revision serves 100% of traffic with one worker/replica and the existing operator
  network restriction;
- `/health` and the public login shell are reachable, protected APIs return `401` without a session,
  and production API documentation is unavailable;
- the login transaction cookie is `Secure`, `HttpOnly`, `SameSite=Lax`, and scoped to `/api`;
- exact-origin CORS succeeds while a different origin is rejected; missing and modified callback
  inputs fail with a fixed safe marker;
- the owned database is at schema version 1 with valid 64-character application/CSRF hashes and
  Fernet ciphertext for auth flows/token caches;
- two allowlisted Microsoft identities and encrypted connections persisted across the cleanup
  revision, and the operator confirmed hosted Microsoft sign-in works;
- consent remains `User.Read` plus `Mail.Send`, and no Outlook send route/control exists.

The remaining hosted auth drills are cross-account review/file isolation with created reviews, an
unlisted-account denial, logout and authenticated CSRF rejection, browser-session survival across a
restart, and live allowlist removal/restoration. These remain unchecked even though their local
walkthrough passed. After those drills, the next implementation slice is explicit Outlook sending;
inbox access and automatic ingestion remain later work.

### Verification record

- [x] `msal==1.37.0`, `httpx==0.28.1`, and `cryptography==49.0.0` are exact direct pins and the
  locked install succeeds.
- [x] Ruff, TypeScript, ESLint, the production frontend build, Bicep builds, shell syntax, and
  `git diff --check` pass.
- [x] The recoverable legacy-database reset creates a fresh owned schema instead of guessing
  ownership.
- [x] `./dev.sh` serves the Microsoft login gate and completes local confidential-app login.
- [x] Two allowlisted personal accounts pass the isolated review/file walkthrough locally.
- [x] One unlisted account is denied without persisted identity or session state.
- [x] Callback replay, logout, CSRF, exact-Origin, and session persistence across backend restart
  are manually verified locally.
- [x] Consent contains `User.Read` and `Mail.Send` only; no Outlook send endpoint or control exists.
- [x] The Microsoft-login revision deploys to the existing Container App and replaces the earlier
  shared-password runtime; the follow-up cleanup removes its transitional Container App secret
  references.
- [ ] Live allowlist removal blocks API access after configuration reload on the deployed origin.
- [ ] Hosted verification repeats the two-account, one-denied-account, and logout walkthrough from
  the allowlisted network.

## Portfolio documentation and public branch

### Outcome

The portfolio branch presents the current application directly: the root README describes implemented
behavior, identity/security boundaries, local setup, deployment, verification, and roadmap. Public
documentation no longer depends on recording sequence or branch context. The chronological detail is
retained in this engineering journal, while the unfinished Outlook work is reduced to a focused
roadmap.

### Why

The working application had outgrown its minimal baseline documentation. A portfolio reader should
see the deployed product and its engineering decisions first, with implementation history available
as supporting evidence rather than the landing experience.

### Changes

- Reconciled product and pricing claims with the actual classification, extraction, validation, GL,
  and correction-draft pipeline.
- Updated project and agent references to the existing backend, frontend, authentication, and Azure
  layout.
- Removed copied Outlook prototype material after preserving its relevant lessons in the roadmap.
- Captured a sanitized deployed-application gallery with the fictional happy-path and total-mismatch
  documents, then deleted both hosted reviews and signed out.

### Verification record

- [x] All tracked prose and docstrings pass the portfolio-language audit.
- [x] Every tracked relative Markdown link resolves.
- [x] The gallery contains only generated demonstration data and no account details, review IDs,
  browser chrome, Azure identifiers, or private files.
- [x] Locked backend/frontend checks, Bicep builds, shell syntax, and `git diff --check` pass.

## Public portfolio access and open personal-account login

### Outcome

The portfolio deployment accepts any personal Microsoft account and gives each authenticated
identity an isolated review/file workspace. The Container App login shell and `/health` endpoint are
reachable from the public internet; protected APIs still require an application session, and every
review/document operation remains owner-scoped.

### Why

The hosted application is now intended to be directly inspectable from the portfolio README. The
earlier operator-network and exact-email gates prevented a new visitor from reaching or entering the
demo even though Microsoft authentication, CSRF, encrypted token storage, and per-user ownership
were already implemented.

### Changes

- Removed `MICROSOFT_ALLOWED_EMAILS` from backend settings, callback admission, session loading,
  local examples, Container App configuration, and deployment inputs.
- Kept the `PersonalMicrosoftAccount` Entra audience and stable issuer/subject identity; Graph `/me`
  still supplies profile/display email data.
- Removed the Container App IP restriction by deploying an explicit empty
  `ipSecurityRestrictions` array.
- Added deployment postconditions that require zero ingress restrictions and no obsolete Microsoft
  allowlist environment variable.
- Published the live URL at the start of the README with a fictional/non-sensitive-document notice
  and documented the unbounded authenticated usage/cost consideration.

### Verification record

- [x] Locked backend/frontend installs and all static/build checks pass.
- [x] Both Bicep templates compile and both deployment scripts pass shell syntax checks.
- [x] Revision `invoice-review--r20260807141256` is healthy at 100% traffic on immutable digest
  `sha256:e1053b404b6b17cfbf796cfb89239866601207797072b471c0776a33cf767ada`, with
  public ingress and no email-allowlist setting.
- [x] Public `/health` and the login shell work outside the former operator network; protected APIs
  still return `401` without a session.
- [x] A personal Microsoft account completes login, receives an owner-scoped workspace, and can log
  out back to the signed-out gate. A separate ACR task (`cg6`) also reached `/health`, independently
  confirming that the former operator-network restriction is gone.

## Portfolio correction-email gallery

### Outcome

The README product walkthrough now shows the complete supplier-correction feature: a review with a
supplier-fixable deterministic issue exposes **Generate correction email**, and the resulting
Azure OpenAI draft presents a read-only recipient, subject, body, and Copy action. The accompanying
copy states explicitly that the application does not persist or send the draft.

### Hosted capture

- Processed committed fictional sample `08-en-total-mismatch.pdf` in the public Container App.
- Confirmed `invoice_total_mismatch` made the review eligible for supplier correction.
- Generated a live draft that reconciled EUR 100.00 subtotal plus EUR 21.00 VAT against the stated
  EUR 125.00 total and requested correction of the EUR 4.00 difference.
- Cropped the authenticated frames to exclude the account header, browser chrome, review ID, Azure
  identifiers, and any non-fictional information.
- Closed the draft, deleted the temporary review and its source file through History, confirmed the
  empty state, and signed out.

### Verification record

- [x] Both new assets are valid PNG files and contain only fictional portfolio data.
- [x] Every tracked relative Markdown link resolves and the portfolio-language audit remains clean.
- [x] Frontend TypeScript, ESLint, production build, and `git diff --check` pass.
