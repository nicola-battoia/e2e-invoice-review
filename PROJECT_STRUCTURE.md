# Invoice Review: Project and Structure

## What this project does

Invoice Review is a small full-stack teaching application for reviewing one supplier invoice or
expense receipt at a time. It is built for the fictional company Northstar Facilities B.V.

A finance reviewer can upload a PDF or image, run an Azure-backed analysis, inspect and correct the
extracted values, choose a general-ledger (GL) account, and approve or reject the review. Reviews and
source files are kept locally until the reviewer deletes them. When a supplier-fixable problem is
found, the application can generate a correction-email draft for the reviewer to copy. It never
sends the email.

The main stack is:

- React, TypeScript, Vite, and Tailwind CSS for the browser interface.
- FastAPI, Pydantic, SQLAlchemy, and SQLite for the backend.
- Azure OpenAI Responses for document classification, GL suggestions, and correction-email drafts.
- Azure AI Document Intelligence for invoice and receipt field extraction.
- Pure Python rules for VAT structure/checksum checks, totals, duplicates, and approval policy.

## Main application flow

1. The React frontend validates and previews one PDF, PNG, or JPEG in the browser.
2. `POST /api/reviews` stores the file and creates an `uploaded` review. No Azure call happens yet.
3. `POST /api/reviews/{id}/process` runs a synchronous four-step backend pipeline:
   classification, Document Intelligence extraction, deterministic validation, and GL suggestion.
4. The backend stores a provider-independent `ready` review in SQLite and returns it to React.
5. The reviewer compares the normalized values with the source document, edits fields, and selects
   a GL account. The backend stores reviewer provenance and runs the deterministic rules again.
6. A clean review with a selected GL account can be approved. Any ready review can instead be
   rejected with a reason.
7. History can reopen every review state. Deletion removes both the database row and source file.

The review lifecycle is:

```text
uploaded -> processing -> ready -> approved
                |           |
                v           v
              failed      rejected
```

A failed review can be processed again. Reprocessing a ready, approved, or rejected review returns
the stored result and does not repeat paid provider calls.

## Repository map

```text
e2e-invoice-review/
├── backend/       FastAPI application, business rules, Azure adapters, and SQLite access
├── frontend/      React single-page review interface and typed API client
├── docs/          Product brief, architecture, API, tutorial, and pricing documentation
├── playground/    Explicit live Azure checks and fictional-corpus evaluators
├── samples/       Fictional multilingual invoices, receipt, and expected-result manifest
├── services/      Container entrypoint, Docker image, and Azure Container Apps deployment
├── dev.sh         Starts the local backend and frontend together
└── project files  Agent rules, editor workspaces, ignore rules, and static-analysis config
```

### `backend/`

This folder owns all server-side behavior. `pyproject.toml` and `uv.lock` define the exact Python
environment. Runtime data is written to ignored `backend/data/`: the SQLite database lives at
`backend/data/invoice-review.sqlite3`, and uploads live under `backend/data/uploads/`.

The backend application is split by responsibility:

| Path | Scope |
| --- | --- |
| `app/main.py` | Creates FastAPI, wires the repository and services, initializes local storage, enables localhost CORS, registers routes, and exposes `/health`. Azure construction stays lazy. |
| `app/config.py` | The only backend configuration boundary. It contains fixed Northstar policy values, local data paths, Azure settings, and Microsoft login/session settings. |
| `app/auth/` | Owns confidential Microsoft login, the exact allowlist, users, encrypted MSAL connections, application sessions, and CSRF dependencies. |
| `app/database.py` | Shares the SQLAlchemy engine/base and enforces an explicit SQLite schema version without guessing legacy ownership. |
| `app/invoices/` | The main review feature. `routes.py` owns HTTP, `service.py` owns workflow and lifecycle changes, `repository.py` owns SQLite, `schemas.py` owns request/response models, and `validation.py` contains pure finance rules. |
| `app/pipeline/` | Runs classification, extraction, validation, and GL categorization in a fixed order using a provider-independent context. `factory.py` builds the concrete services and providers. |
| `app/providers/` | Isolates Azure, PydanticAI, MSAL, and Microsoft Graph details. Other backend folders receive provider-independent values. |
| `app/services/` | Prepares provider-independent inputs for classification, Document Intelligence model selection, and GL categorization. `prompts/` keeps reusable AI instructions separate from orchestration. |
| `app/schemas/` | Shared provider-independent models for document classification, raw Document Intelligence data, normalized invoice/receipt fields, evidence, confidence, and provenance. |
| `app/accounting/` | Owns the fixed ten-account Northstar GL catalog, validates model-selected codes, and exposes the catalog through `/api/gl-accounts`. The model cannot invent accounting policy. |
| `app/correction_email/` | Filters issues through a supplier-safe allowlist, builds a limited normalized payload, and requests a strict draft. It never reads the source file, stores a draft, or sends email. |

The most important backend dependency direction is:

```text
React -> Microsoft session gate -> FastAPI CurrentUser / CSRF dependencies
FastAPI routes -> ReviewService -> pipeline / pure validation / owner-scoped repository / correction email
pipeline steps -> application services -> provider interfaces -> Azure adapters
repository -> SQLite
```

HTTP status handling stays in routes, lifecycle decisions stay in the review service, persistence
stays in the repository, and financial rules stay in pure validation code.

### `frontend/`

This folder is a Vite-built React single-page application. `package.json`, `pnpm-lock.yaml`, and
`pnpm-workspace.yaml` define the exact Node environment and dependency cooldown policy.

| Path | Scope |
| --- | --- |
| `src/main.tsx` | Browser entry point. It mounts the React application and loads global styles. |
| `src/App.tsx` | Loads the Microsoft application session before mounting the welcome, processing, review, and history workflow. User and CSRF state remain in memory. |
| `src/components/` | Focused UI pieces for upload/drop, local and server document preview, estimated processing, editable review fields, issues, GL selection, decisions, history, deletion, rejection, and correction-email dialogs. |
| `src/lib/api.ts` | The only HTTP client. It includes cookies, attaches CSRF to mutations, handles expiry, validates untrusted responses, and converts API shapes. |
| `src/lib/types.ts` | Application-facing TypeScript types for reviews, extractions, issues, GL accounts, and email drafts. |
| `src/lib/reviewForm.ts` | Pure form helpers that create editable state, detect changes, build minimal PATCH payloads, and check required fields before submission. |
| `src/lib/files.ts` | Browser-side file type, size, format, and preview helpers. The backend repeats the security-critical checks. |
| `src/lib/env.ts` | The only frontend environment boundary. It validates `VITE_API_BASE_URL` at startup. |
| `src/index.css` | Tailwind import, design tokens, global layout, and shared control styles. |

The frontend keeps edits in memory until the reviewer selects **Accept**. It then PATCHes only
changed fields and the explicit GL selection. The backend response replaces the local review, so
server validation and lifecycle state remain authoritative.

### `docs/`

This folder explains the product and its teaching path:

- `client-brief.md` defines the fictional company, user story, policy, and intended scope.
- `architecture.md` gives the original target boundaries and high-level flow.
- `api-layer.md` is the detailed current API and review-lifecycle reference.
- `build-along.md` records implementation checkpoints, commands, expected results, and deployment.
- `pricing.md` explains Azure provider and hosting cost assumptions.

Some documents preserve starter or target-state wording. The current source code is the authority
for implemented behavior; see **Current implementation note** below.

### `playground/`

These are manual, live evaluators rather than an automated test suite. They import the backend
package and use the locked backend environment to check the Azure OpenAI connection, classify sample
documents, inspect Document Intelligence output, or run selected files through the complete current
pipeline. They can make billable cloud calls and do not write result files.

### `samples/`

`samples/generated/` contains 12 fictional multilingual invoices and one Dutch fuel receipt in PDF
or PNG form. `manifest.json` records the expected document type, normalized values, scenario, and
policy issue codes. Demos and playground scripts use this safe corpus for live evaluation. Real or
private financial documents do not belong in the repository.

### `services/`

This folder adds an optional Azure-hosted test deployment without changing the local application:

- `Dockerfile` builds the React assets and Python environment in separate stages, then runs both
  through one unprivileged FastAPI container.
- `web.py` serves the public Microsoft-login shell and adds deployment security headers. FastAPI
  routes enforce allowlisted application sessions, per-user ownership, CSRF, and exact Origin.
- `azure/foundation.bicep` creates ACR, Azure Files, Log Analytics, a Container Apps environment,
  Key Vault, a managed identity, and required role assignments.
- `azure/application.bicep` deploys one IP-allowlisted Container App, injects Key Vault secrets,
  mounts persistent data, and fixes the service at one worker and one replica.
- `azure/deploy.sh` validates inputs and a clean Git state, stores secrets, builds or reuses an
  immutable image, deploys a new revision, and waits for it to become healthy.

The hosted setup is intentionally a low-concurrency teaching deployment. SQLite is mounted on Azure
Files and must not be scaled beyond its single-worker, single-replica design.

## Local and cloud boundaries

- Local development uses `dev.sh`: Uvicorn runs on port 8000 and Vite on port 5173.
- Upload, preview, history, correction, approval, rejection, and deletion are local operations.
- Processing sends the source document once to Azure OpenAI for classification and once to Document
  Intelligence for extraction. GL categorization sends normalized financial fields only.
- Correction-email generation is an optional extra Azure OpenAI call using normalized values and
  allowed issue details only.
- VAT checks are offline structure/checksum checks. The app does not claim live VIES registration.
- There are no queues, workers, batch processing, email ingestion or sending, or accounting-system
  integrations.
- Local and hosted FastAPI use the same backend-owned Microsoft login. The hosted IP restriction
  remains an additional network boundary rather than user identity.

## Current implementation note

The client brief and some teaching/pricing text describe a target design with an independent Azure
OpenAI field extraction and a deterministic merge that fills gaps left by Document Intelligence.
That reviewer/merge step is not present in the current source tree. In the code as it stands,
normalized financial fields come only from Document Intelligence; Azure OpenAI is used for document
classification, GL suggestion, and optional correction-email drafting.

The root README retains starter-branch teaching wording, but this checkout contains the completed
backend, frontend, deployment, and Microsoft-login implementation.

## Verification approach

This teaching project deliberately has no committed automated test suite. Normal verification is:

- Ruff for `backend/app`, `playground`, and `services` Python code.
- TypeScript checking, ESLint, and a production Vite build for the frontend.
- Explicit playground evaluators when live Azure usage is intended.
- A manual browser walkthrough of upload, processing, correction, GL selection, approval or
  rejection, correction-email drafting, history, and deletion.
