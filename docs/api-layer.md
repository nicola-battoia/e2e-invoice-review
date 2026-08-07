# API layer reference

This document explains how the Invoice Review FastAPI layer exposes the backend pipeline and
on-demand correction-email drafting to the React frontend. It covers the application boundaries,
review lifecycle, endpoint contract, pipeline execution, correction semantics, persistence, and
expected errors.

## At a glance

- Default backend URL: `http://localhost:8000`
- Interactive API documentation: `http://localhost:8000/docs`
- OpenAPI JSON: `http://localhost:8000/openapi.json`
- Frontend origin allowed by CORS and CSRF: exact `FRONTEND_BASE_URL`, locally
  `http://localhost:5173`
- Local review database: `backend/data/invoice-review.sqlite3`
- Local source documents: `backend/data/uploads/`
- Maximum upload size: 4 MB
- Supported uploads: PDF, PNG, JPEG, one document per upload

Microsoft login, `/health`, and the compiled login shell are public. Every review, document, and GL
route requires an authenticated application session; mutations additionally require the session CSRF
header and exact frontend `Origin`. The process endpoint contacts Azure for the core review. The optional correction-email endpoint
makes one additional text-only Azure OpenAI call. Uploading, reading, correcting, approving,
rejecting, listing, previewing, and deleting reviews are local operations.

## Application structure

The API follows the repository's intended separation of concerns:

```mermaid
flowchart LR
    frontend["React frontend"] -->|"HTTP and JSON"| routes["FastAPI routes"]
    routes -->|"Typed commands"| service["Review service"]
    service --> pipeline["Financial-document pipeline"]
    service --> repository["Review repository"]
    service --> storage["Local document storage"]
    service --> email["Correction-email service"]
    pipeline --> openai["Azure OpenAI Responses"]
    pipeline --> intelligence["Azure Document Intelligence"]
    email --> openai
    repository --> sqlite[("SQLite")]
```

The important modules are:

| Module | Responsibility |
| --- | --- |
| `backend/app/main.py` | Constructs FastAPI, initializes local storage, wires dependencies, and configures CORS. |
| `backend/app/auth/` | Owns Microsoft login orchestration, users, application sessions, CSRF, and encrypted connection state. |
| `backend/app/invoices/routes.py` | Parses HTTP input, declares response models, streams documents, and maps service failures to HTTP statuses. |
| `backend/app/invoices/service.py` | Owns upload validation, pipeline orchestration, corrections, lifecycle transitions, and approval policy. |
| `backend/app/invoices/repository.py` | Owns SQLAlchemy models, SQLite sessions, serialization, and database operations. |
| `backend/app/invoices/schemas.py` | Defines review statuses, API request models, response models, and editable fields. |
| `backend/app/pipeline/` | Runs classification, extraction, deterministic validation, and GL suggestion in order. |
| `backend/app/correction_email/` | Owns supplier-fixable issue policy, safe normalized inputs, strict draft output, and lazy provider construction. |
| `backend/app/providers/` | Contains Azure SDK-specific code so SDK objects do not cross into the API or domain. |

Azure provider construction is lazy. Starting the server, loading `/health`, opening local `/docs`,
and uploading a document do not require Azure provider credentials. Microsoft authentication
settings are required at startup because login is the application boundary. Azure credentials are
read only when the process endpoint builds the pipeline.

## Review lifecycle

Every upload creates one persistent review with a stable UUID. The frontend should treat `status`
as the source of truth for the actions currently available.

```mermaid
stateDiagram-v2
    [*] --> uploaded: POST /api/reviews
    uploaded --> processing: POST /api/reviews/{id}/process
    failed --> processing: retry process
    processing --> ready: pipeline succeeds
    processing --> failed: unsupported document or provider failure
    ready --> ready: PATCH corrections or GL selection
    ready --> approved: POST approve
    ready --> rejected: POST reject
    ready --> [*]: DELETE review
    approved --> [*]: DELETE review
    rejected --> [*]: DELETE review
    uploaded --> [*]: DELETE review
    failed --> [*]: DELETE review
```

| Status | Meaning | Frontend behavior |
| --- | --- | --- |
| `uploaded` | The source file and initial review row are saved locally. | Show preview and a Process action. |
| `processing` | The synchronous pipeline is running. | Disable edits, decisions, and deletion; show progress. |
| `ready` | Extraction, validation, and GL suggestion are available. | Show the review form, corrections, GL selection, Approve, and Reject. |
| `failed` | Classification or another pipeline step failed. | Show `processing_error` and allow a retry or deletion. |
| `approved` | The reviewer accepted the document. | Treat the review as read-only. |
| `rejected` | The reviewer rejected the document with a reason. | Treat the review as read-only. |

Calling the process endpoint for a review that is already `ready`, `approved`, or `rejected`
returns the stored review instead of repeating paid Azure calls. A `failed` review can be retried.

## Endpoint summary

| Method | Endpoint | Provider usage | Purpose |
| --- | --- | --- | --- |
| `GET` | `/health` | None | Check local API readiness. |
| `GET` | `/api/auth/microsoft/start` | Microsoft identity | Start a ten-minute confidential authorization-code flow. |
| `GET` | `/api/auth/microsoft/callback` | Microsoft identity and Graph `/me` | Complete login for a personal Microsoft account. |
| `GET` | `/api/session` | None | Return ordinary current-user, CSRF, and expiry state. |
| `POST` | `/api/logout` | None | Revoke the application session and clear its cookies. |
| `POST` | `/api/reviews` | None | Validate and store one uploaded document. |
| `GET` | `/api/reviews` | None | List compact review history, newest first. |
| `GET` | `/api/reviews/{id}` | None | Fetch the complete current review. |
| `GET` | `/api/reviews/{id}/document` | None | Stream the original document for inline preview. |
| `POST` | `/api/reviews/{id}/process` | Azure OpenAI and Document Intelligence | Run the backend pipeline synchronously. |
| `PATCH` | `/api/reviews/{id}` | None | Correct fields and/or explicitly select a GL account. |
| `POST` | `/api/reviews/{id}/approve` | None | Approve an eligible ready review. |
| `POST` | `/api/reviews/{id}/reject` | None | Reject a ready review with a reason. |
| `POST` | `/api/reviews/{id}/correction-email` | Azure OpenAI | Generate one eligible read-only draft without persisting or sending it. |
| `DELETE` | `/api/reviews/{id}` | None | Delete the database row and stored source file. |
| `GET` | `/api/gl-accounts` | None | Return the fixed Northstar GL catalog. |

Review IDs owned by another user return `404`. Source documents live beneath that owner's upload
directory, duplicate detection considers only that owner's history, and email remains profile and
display data rather than the stable user key.

## Recommended frontend flow

```mermaid
sequenceDiagram
    actor user as Finance administrator
    participant ui as React frontend
    participant api as FastAPI
    participant db as SQLite and local files
    participant azure as Azure providers

    user->>ui: Choose a PDF or image
    ui->>api: POST /api/reviews with multipart file
    api->>db: Store source and uploaded review
    api-->>ui: 201 ReviewResponse with status uploaded
    ui->>api: GET document_url
    api-->>ui: Inline PDF or image
    user->>ui: Click Process
    ui->>api: POST /api/reviews/{id}/process
    api->>db: Set status to processing
    api->>azure: Classify, extract, and suggest GL
    azure-->>api: Provider-independent structured results
    api->>db: Save ready review
    api-->>ui: 200 ReviewResponse with status ready
    user->>ui: Correct fields and select GL
    ui->>api: PATCH /api/reviews/{id}
    api->>db: Save corrections and validation results
    api-->>ui: Revalidated ReviewResponse
    alt Approve
        ui->>api: POST /api/reviews/{id}/approve
        api-->>ui: ReviewResponse with status approved
    else Reject
        ui->>api: POST /api/reviews/{id}/reject
        api-->>ui: ReviewResponse with status rejected
    end
    opt Supplier-fixable issues and no unsaved frontend edits
        ui->>api: POST /api/reviews/{id}/correction-email
        api->>azure: Normalized fields and eligible issues only
        azure-->>api: Strict recipient, subject, and body
        api-->>ui: Ephemeral read-only draft
    end
```

The process request is synchronous. The HTTP response stays open while the providers run; there is
no queue, worker, or background job. FastAPI uses ordinary `def` handlers for these synchronous
SQLite and Azure clients.

## How the process endpoint runs the pipeline

`POST /api/reviews/{id}/process` changes the review to `processing`, resolves the private source
path, constructs the existing pipeline, and runs four steps in a fixed order.

```mermaid
flowchart TD
    source["Stored PDF, PNG, or JPEG"] --> classify["1. Document classification"]
    classify -->|"invoice"| invoice["Route to prebuilt-invoice"]
    classify -->|"receipt"| receipt["Route to prebuilt-receipt"]
    classify -->|"other"| unsupported["Store failed status and return 422"]
    invoice --> extract["2. Document Intelligence extraction"]
    receipt --> extract
    extract --> normalized["Provider-independent normalized extraction"]
    normalized --> validate["3. Deterministic invoice or receipt validation"]
    validate --> gl["4. Azure OpenAI GL suggestion"]
    gl --> context["Completed pipeline context"]
    context --> persist["Store ready review in SQLite"]
    persist --> response["Return ReviewResponse"]
```

### Step 1: classification

The original document is sent to Azure OpenAI Responses with strict structured output. The only
accepted labels are `invoice`, `receipt`, and `other`.

- `invoice` selects the invoice extraction model.
- `receipt` selects the receipt extraction model.
- `other` stops the pipeline before Document Intelligence is called.

### Step 2: Document Intelligence extraction

The classification determines which Azure Document Intelligence prebuilt model receives the
source document:

- Invoice: `prebuilt-invoice`
- Receipt: `prebuilt-receipt`

The provider adapter converts Azure SDK output into the shared financial-document schemas. Every
normalized field contains its value plus extraction evidence:

```json
{
  "value": "FR61954506077",
  "content": "FR 61 954 506 077",
  "confidence": 0.96,
  "source": "document_intelligence"
}
```

Azure SDK objects never enter the service, repository, or HTTP response models.

### Step 3: deterministic validation

Ordinary Python applies the appropriate Northstar policy to the normalized extraction. Validation
does not change extracted values and does not make another provider call. It collects all errors
and warnings as structured issues:

```json
{
  "code": "invoice_total_mismatch",
  "field": "invoice_total",
  "severity": "error",
  "message": "Subtotal plus VAT does not match the invoice total."
}
```

Errors block approval. Warnings remain visible but do not block approval. Invoice and receipt rules
remain separate because a paid receipt does not require invoice-only fields such as an invoice
number, customer VAT number, purchase order, or due date.

For invoice reviews, the service also supplies the pure validator with normalized supplier and
invoice-number identities from other persisted reviews. A matching pair adds the structured
`duplicate_invoice` error. The repository remains responsible only for storage, TypeScript does not
reimplement the rule, and deleting local history removes that identity from later comparisons.

### Step 4: GL categorization

Only normalized financial fields are sent to Azure OpenAI; the original file, raw Azure response,
and validation findings are not included. Strict output selects one code from the fixed Northstar
catalog and returns a confidence and short reason.

The result is only a suggestion:

```json
{
  "account_code": "6100",
  "account_name": "Cleaning services",
  "confidence": 0.91,
  "reasoning": "The invoice primarily covers contracted cleaning services."
}
```

The frontend must still ask the reviewer to select a GL account. The backend never copies the
model suggestion into `selected_gl_account` automatically.

### Success and failure behavior

On success, the service stores the classification, normalized extraction, model ID, validation
issues, and GL suggestion and changes the review to `ready`.

On an `other` classification, the service changes the review to `failed` and returns `422`. On a
provider, settings, or unexpected pipeline error, it changes the review to `failed`, stores a safe
`processing_error`, logs the underlying exception, and returns `502`. A later process call retries
the failed review.

One successful process run for a supported document makes:

- One Azure OpenAI classification request containing the source document.
- One Azure Document Intelligence analysis request containing the source document.
- One text-only Azure OpenAI GL suggestion request containing normalized fields.

## Endpoint details

### `GET /health`

Checks whether the local FastAPI application started successfully. It does not load Azure settings
or contact a provider.

Response: `200 OK`

```json
{
  "status": "ok"
}
```

### `POST /api/reviews`

Creates a review from a multipart upload. The multipart field name is `file`.

```bash
curl -F "file=@../samples/generated/01-en-happy-classic.pdf" \
  http://localhost:8000/api/reviews
```

Before writing anything, the service checks:

- A filename is present and is no longer than 255 characters.
- The extension is `.pdf`, `.png`, `.jpg`, or `.jpeg`.
- The document is not empty.
- The document is no larger than 4 MB.
- The actual byte signature matches the extension, preventing a renamed text file from being
  accepted as a PDF or image.

The original filename is retained as metadata. The file is stored privately under a generated UUID
filename so user-controlled paths never determine its storage location.

Response: `201 Created`, with a `ReviewResponse` whose status is `uploaded`. No Azure call occurs.

### `GET /api/reviews`

Returns local review history ordered newest first. Each item is intentionally compact:

```json
[
  {
    "id": "f67be59d-df9b-48e8-b0ab-5f00885e3fe7",
    "original_filename": "01-en-happy-classic.pdf",
    "content_type": "application/pdf",
    "size_bytes": 58231,
    "status": "ready",
    "document_type": "invoice",
    "vendor_name": "Éclat Propreté SAS",
    "invoice_number": "EN-2026-1001",
    "invoice_total": "1210.00",
    "currency": "EUR",
    "issue_count": 0,
    "error_count": 0,
    "created_at": "2026-08-01T10:00:00Z",
    "updated_at": "2026-08-01T10:01:12Z"
  }
]
```

### `GET /api/reviews/{id}`

Returns the complete current review, including extraction evidence, policy issues, GL suggestion,
reviewer selection, status, action blockers, and the document preview URL.

Use this endpoint when loading or refreshing the review screen.

### `GET /api/reviews/{id}/document`

Streams the original upload with its canonical media type and an inline content disposition. The
frontend can use the `document_url` returned by `ReviewResponse` as an image source or PDF preview
URL.

The source file is available in every lifecycle state unless the review has been deleted.

### `POST /api/reviews/{id}/process`

Runs the four-step synchronous pipeline described above. It has no request body.

```bash
curl -X POST http://localhost:8000/api/reviews/REVIEW_ID/process
```

The normal transition is `uploaded -> processing -> ready`. Failed reviews may be retried. Calling
the endpoint again after a successful run returns the stored result without invoking Azure again.

Response: `200 OK` with the complete `ReviewResponse`, or `422`/`502` after storing a retryable
`failed` state.

### `PATCH /api/reviews/{id}`

Updates a `ready` review. One request can correct extracted fields, select a GL account, or do both.
An empty request is rejected.

```bash
curl -X PATCH http://localhost:8000/api/reviews/REVIEW_ID \
  -H "Content-Type: application/json" \
  -d '{
    "fields": {
      "purchase_order": "PO-REVIEWED-1042",
      "invoice_total": "1210.00"
    },
    "selected_gl_account_code": "6100"
  }'
```

Omitted fields retain their current values. An explicit `null` clears a field. Setting
`selected_gl_account_code` to `null` clears the GL selection. When supplied, `line_items` replaces
the complete existing line-item list rather than partially merging individual rows.

Editable common fields:

| Field | JSON value |
| --- | --- |
| `vendor_name`, `vendor_vat_id` | String or `null` |
| `customer_name`, `customer_vat_id` | String or `null` |
| `invoice_number`, `purchase_order` | String or `null` |
| `invoice_date`, `due_date` | ISO date such as `2026-07-31`, or `null` |
| `currency` | Three uppercase letters such as `EUR`, or `null` |
| `subtotal`, `total_tax`, `invoice_total` | JSON number/string accepted as a decimal, or `null` |
| `line_items` | Array of editable line items, an empty array, or `null` to clear |

Editable receipt-only fields:

| Field | JSON value |
| --- | --- |
| `merchant_address`, `merchant_phone_number` | String or `null` |
| `transaction_time` | ISO time such as `14:32:00`, or `null` |
| `receipt_type`, `country_region` | String or `null` |
| `tip` | JSON number/string accepted as a decimal, or `null` |

An editable line item accepts `description`, `quantity`, `unit`, `unit_price`, `total_price`,
`product_code`, `item_date`, and `tax`.

Each changed top-level field is returned with `source: "reviewer"` and `confidence: null`. Its
original provider `content` is retained as evidence of what appeared in the source document.
Replacement line items are entirely reviewer-supplied, so they do not carry the replaced items'
provider content. Deterministic validation runs again immediately, so resolved issues disappear
and new issues appear in the same response. Corrections never re-run Azure automatically.

Receipt-only fields are rejected on an invoice review. Corrections and GL changes are rejected
after a review has been approved or rejected.

### `POST /api/reviews/{id}/approve`

Approves a `ready` review. It has no request body.

Approval succeeds only when:

- No validation issue has severity `error`.
- The reviewer explicitly selected a valid code from `/api/gl-accounts`.

Warnings do not block approval. `approval_blockers` exposes the exact messages the frontend can
show before enabling the action. Attempting approval with blockers returns `409 Conflict`.

Successful response: `200 OK` with status `approved`. The review becomes read-only.

### `POST /api/reviews/{id}/reject`

Rejects a `ready` review with a reviewer-supplied explanation.

```bash
curl -X POST http://localhost:8000/api/reviews/REVIEW_ID/reject \
  -H "Content-Type: application/json" \
  -d '{"reason":"Supplier VAT number must be corrected."}'
```

The reason must contain 1 to 500 characters and cannot contain only whitespace. Rejection does not
require validation errors; Maya may reject any ready document. Successful response: `200 OK` with
status `rejected` and the stored `rejection_reason`.

### `POST /api/reviews/{id}/correction-email`

Generates one correction-email draft for a `ready` review that has at least one backend-owned,
supplier-fixable issue. The request has no body.

```bash
curl -X POST http://localhost:8000/api/reviews/REVIEW_ID/correction-email
```

Eligibility is derived from an explicit backend allowlist. Supplier or merchant identity, VAT,
customer identity, required document values, date order, totals, receipt VAT reconciliation, and
missing purchase-order findings are eligible. Internal-only findings such as low extraction
confidence and duplicate detection are never sent to the drafting provider.

The provider receives normalized field values plus eligible issue code, field, severity, and
message. It never receives the PDF, PNG, JPEG, document URL, raw Azure response, extraction source
content, or unrelated validation findings. The strict response is:

```json
{
  "recipient_name": "Éclat Propreté SAS",
  "subject": "Correction requested for invoice EN-2026-1001",
  "body": "Dear Éclat Propreté SAS,\n\n..."
}
```

The draft is returned only to the caller. It is not stored and the application never sends it.
Ineligible lifecycle states or reviews without supplier-fixable findings return `409 Conflict`.
Provider or configuration failures return `502 Bad Gateway` without changing the review lifecycle.

### `DELETE /api/reviews/{id}`

Deletes both the SQLite review row and its locally stored source document.

```bash
curl -X DELETE http://localhost:8000/api/reviews/REVIEW_ID
```

Successful response: `204 No Content`. A review cannot be deleted while its status is `processing`.
Deletion is explicit so the fictional corpus can be demonstrated again without stale history.

### `GET /api/gl-accounts`

Returns the ten fixed Northstar accounts the reviewer may select. This catalog is application
policy, not model output.

```json
[
  {
    "code": "6100",
    "name": "Cleaning services",
    "description": "Janitorial, window-cleaning, laundry, and waste-disposal services."
  }
]
```

Use the chosen `code` as `selected_gl_account_code` in the review PATCH request.

## Complete review response

Most mutating endpoints return the same `ReviewResponse`, allowing the frontend to replace its
current review state directly with each successful response.

| Property | Meaning |
| --- | --- |
| `id` | Stable review UUID. |
| `original_filename` | User-visible source filename. |
| `content_type`, `size_bytes` | Validated upload metadata. |
| `status` | Current lifecycle state. |
| `document_url` | Relative API path for inline source preview. |
| `classification` | Strict `invoice`, `receipt`, or absent before successful processing. |
| `extraction` | Normalized invoice or receipt fields with evidence and provenance. |
| `model_id` | Document Intelligence model used for extraction. |
| `validation_issues` | All deterministic errors and warnings. |
| `gl_suggestion` | Model-suggested catalog account, confidence, and reasoning. |
| `selected_gl_account` | Reviewer-selected full catalog account, or `null`. |
| `rejection_reason` | Reviewer explanation when status is `rejected`. |
| `processing_error` | Safe retry guidance when status is `failed`. |
| `approval_blockers` | Human-readable reasons approval is currently unavailable. |
| `supplier_action_required` | Whether this ready review has a backend-approved issue eligible for correction-email drafting. |
| `created_at`, `updated_at` | UTC timestamps. |

Money values use decimal serialization to avoid binary floating-point behavior. A normalized money
field has this shape:

```json
{
  "value": {
    "amount": "1210.00",
    "currency_code": "EUR"
  },
  "content": "€ 1.210,00",
  "confidence": 0.97,
  "source": "document_intelligence"
}
```

## Error responses

Service errors use a consistent response body:

```json
{
  "detail": "Human-readable explanation."
}
```

| Status | When it is returned |
| --- | --- |
| `400 Bad Request` | Missing filename, empty upload, or another malformed upload. |
| `401 Unauthorized` | The application session is missing, expired, or revoked. |
| `403 Forbidden` | Mutation CSRF or exact-Origin validation failed. |
| `404 Not Found` | The review ID does not exist or belongs to a different user. |
| `409 Conflict` | The action is incompatible with the lifecycle state, approval is blocked, correction-email drafting is ineligible, processing is already running, or deletion is attempted during processing. |
| `413 Content Too Large` | The upload exceeds 4 MB. |
| `415 Unsupported Media Type` | The extension is unsupported or the byte signature does not match it. |
| `422 Unprocessable Content` | FastAPI request validation fails, a receipt-only correction is sent for an invoice, the rejection reason is whitespace, or classification returns `other`. |
| `502 Bad Gateway` | A configured provider fails. Process failures store the review as `failed`; correction-email failures leave the ready review unchanged. |

FastAPI's request-validation `422` response contains its standard structured `detail` array rather
than the single-string service-error shape.

## Persistence and operational boundaries

- SQLAlchemy and SQLite access exist only in the repository.
- The source file is addressed internally by its generated UUID filename, never by a path supplied
  by the client.
- Database rows store provider-independent Pydantic JSON, not Azure SDK objects.
- Uploaded documents and SQLite data live under ignored `backend/data/` and must never be committed.
- Microsoft access/refresh tokens and OAuth flow state are encrypted in SQLite; browser session and
  CSRF credentials are stored only as hashes.
- Any personal Microsoft account may create an application session; issuer/subject claims remain the
  stable user key and all review/file access remains owner-scoped.
- There are no queues, workers, caches, batch endpoints, accounting integrations, or live VIES
  requests.
- The API does not ingest or send email. The correction-email endpoint returns an ephemeral draft
  for the frontend to copy and never stores the draft.

## Run and inspect the API

```bash
cd backend
uv run --locked --no-sync uvicorn app.main:app --reload
```

First complete Microsoft login through `http://localhost:5173`. The React application is the
recommended walkthrough because it keeps the `HttpOnly` cookies and in-memory CSRF value together.
For manual API diagnostics, copy one authenticated browser request as cURL from developer tools;
every mutation must retain its cookies, exact `Origin`, and `X-CSRF-Token`. Never paste those values
into source control or logs. The resulting sequence remains:

```bash
# Replace these placeholders only in a temporary local shell.
AUTHENTICATED_BROWSER_HEADERS=(
  --cookie 'invoice_review_session=<session>; invoice_review_csrf=<csrf>'
  --header 'Origin: http://localhost:5173'
  --header 'X-CSRF-Token: <csrf>'
)

# 1. Upload and copy the returned id.
curl "${AUTHENTICATED_BROWSER_HEADERS[@]}" \
  -F "file=@../samples/generated/01-en-happy-classic.pdf" \
  http://localhost:8000/api/reviews

# 2. Run the provider-backed pipeline.
curl "${AUTHENTICATED_BROWSER_HEADERS[@]}" \
  -X POST http://localhost:8000/api/reviews/REVIEW_ID/process

# 3. Inspect available GL accounts.
curl "${AUTHENTICATED_BROWSER_HEADERS[@]}" http://localhost:8000/api/gl-accounts

# 4. Correct fields and make an explicit GL selection.
curl "${AUTHENTICATED_BROWSER_HEADERS[@]}" \
  -X PATCH http://localhost:8000/api/reviews/REVIEW_ID \
  -H "Content-Type: application/json" \
  -d '{"fields":{"purchase_order":"PO-REVIEWED"},"selected_gl_account_code":"6100"}'

# 5a. Approve the eligible review.
curl "${AUTHENTICATED_BROWSER_HEADERS[@]}" \
  -X POST http://localhost:8000/api/reviews/REVIEW_ID/approve

# 5b. Or reject a different ready review.
curl "${AUTHENTICATED_BROWSER_HEADERS[@]}" \
  -X POST http://localhost:8000/api/reviews/REVIEW_ID/reject \
  -H "Content-Type: application/json" \
  -d '{"reason":"Supplier correction required."}'

# 5c. Or generate an eligible correction-email draft without sending it.
curl "${AUTHENTICATED_BROWSER_HEADERS[@]}" \
  -X POST http://localhost:8000/api/reviews/REVIEW_ID/correction-email

# 6. Delete local history and the source file when finished.
curl "${AUTHENTICATED_BROWSER_HEADERS[@]}" \
  -X DELETE http://localhost:8000/api/reviews/REVIEW_ID
```
