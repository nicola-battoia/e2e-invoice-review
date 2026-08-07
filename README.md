# Invoice Review

> **Live application:** [Open Invoice Review](https://invoice-review.calmcoast-381aa647.northeurope.azurecontainerapps.io/)
>
> The portfolio demo is publicly reachable. Any personal Microsoft account can sign in, and each
> account receives an isolated review/file workspace. Use only fictional or non-sensitive documents;
> processing invokes live Azure services.

Invoice Review is a human-in-the-loop web application for processing multilingual supplier invoices
and expense receipts. It combines Azure document extraction, deterministic finance controls,
catalog-backed GL suggestions, and an evidence-first React review workspace.

The application is built around the fictional company Northstar Facilities B.V. All committed
documents and screenshots use generated demonstration data.

## Product walkthrough

### Microsoft identity gate

![Signed-out Microsoft login gate for Invoice Review](docs/assets/microsoft-login.png)

### Evidence-first validation review

The review workspace keeps deterministic findings, normalized fields, source evidence, and the
catalog-backed GL suggestion together. This fictional invoice deliberately contains a total
mismatch.

![Invoice review with a deterministic total mismatch, extracted source evidence, and a GL suggestion](docs/assets/validation-review.png)

### AI-assisted supplier correction

When a deterministic finding requires supplier action, the reviewer can ask Azure OpenAI to turn
the normalized invoice fields and eligible issue into a correction-email draft. The source document
is not sent to the drafting step, and the reviewer remains in control of the GL choice and final
decision.

![Reviewer decision panel with an available Generate correction email action](docs/assets/correction-email-action.png)

The generated result is read-only and ready to copy. It names the fictional supplier, explains the
EUR 4.00 total discrepancy, and requests a reconciled replacement invoice. The application neither
stores nor sends the draft.

![AI-generated read-only supplier correction email for a fictional invoice total mismatch](docs/assets/correction-email-draft.png)

### Review history

![Review history with one rejected and one approved fictional invoice](docs/assets/review-history.png)

## What it does

- Accepts one PDF, PNG, JPG, or JPEG up to 4 MB.
- Classifies invoices and receipts with Azure OpenAI structured output.
- Extracts financial fields with Azure AI Document Intelligence.
- Applies deterministic invoice and receipt policies for VAT structure, totals, required fields,
  duplicates, and approval readiness.
- Suggests a validated Northstar GL account while leaving the final choice to the reviewer.
- Preserves source evidence, confidence, issues, and reviewer corrections in an editable workspace.
- Supports approval, rejection, history, deletion, and supplier correction-email drafting.
- Uses backend-owned personal Microsoft login with per-user review/file isolation.

Correction emails are drafts only. The current application never sends email or reads a mailbox.

## Review workflow

1. Sign in with a personal Microsoft account.
2. Select and preview a fictional invoice or receipt.
3. Upload the document, then explicitly start analysis.
4. Review extracted fields beside the source document and inspect deterministic policy findings.
5. Correct fields when needed and confirm a catalog-backed GL account.
6. Approve, reject, or generate a supplier-safe correction draft.
7. Reopen or delete the owner-scoped review from history.

```text
uploaded -> processing -> ready -> approved
                |           |
                v           v
              failed      rejected
```

## Architecture

```mermaid
flowchart LR
    user[Finance reviewer] --> login[Microsoft personal-account login]
    login --> react[React review workspace]
    react -->|Session cookie and CSRF| api[FastAPI]
    api --> identity[(Users, sessions, encrypted MSAL caches)]
    api --> openai[Azure OpenAI]
    api --> document[Azure Document Intelligence]
    api --> rules[Deterministic finance rules]
    rules --> storage[(SQLite and owner-scoped files)]
    storage --> react
```

Azure SDK response types stop at provider adapters. Routes own HTTP behavior, services own workflow
orchestration, repositories own SQLite access, and finance policy remains pure Python. See
[the architecture reference](docs/architecture.md) for the complete boundary map.

## Identity and security

- Microsoft authorization-code flow runs entirely in FastAPI through a confidential Entra app.
- Users are identified by validated issuer and subject claims; email is profile/display data.
- Session, CSRF, and OAuth transaction identifiers are random values stored only as SHA-256 hashes.
- MSAL flows and per-user token caches are encrypted at rest with Fernet authenticated encryption.
- Every review and document lookup is scoped by both user ID and review ID; cross-user IDs return
  `404`.
- Mutations require the session-bound CSRF value and an exact configured `Origin`.
- Production cookies are `Secure`, `HttpOnly`, `SameSite=Lax`, and scoped to `/api`.
- The Container App is publicly reachable over HTTPS; application data still requires Microsoft
  authentication and owner-scoped authorization.

## Technology

| Area | Stack |
| --- | --- |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS |
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 |
| Storage | SQLite and owner-scoped local/Azure Files uploads |
| Extraction | Azure AI Document Intelligence |
| AI services | Azure OpenAI Responses API with strict structured output |
| Identity | MSAL, Microsoft Graph `/me`, encrypted backend token caches |
| Hosting | Azure Container Apps, ACR, Key Vault, managed identity, Azure Files |

## Local development

Requirements:

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/)
- Node.js 22 or newer
- pnpm 11
- An Azure Document Intelligence resource
- An Azure OpenAI deployment
- A confidential personal-account Entra application

Install the locked environments:

```bash
cd backend
uv sync --locked

cd ../frontend
pnpm install --frozen-lockfile
```

Copy the ignored environment templates and add your own Azure/Microsoft configuration:

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

Start both development servers from the repository root:

```bash
./dev.sh
```

The frontend runs at `http://localhost:5173` and the API at `http://localhost:8000`.

## Verification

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
bash -n services/azure/provision-microsoft-auth.sh
git diff --check
```

Live Azure evaluators under `playground/` use the fictional corpus and can make billable provider
calls. The complete application flow is also verified manually in the browser.

## Deployment

The deployed demonstration runs as one immutable container image in Azure Container Apps. It uses
one worker and one replica because SQLite is persisted on Azure Files. Key Vault supplies provider
and Microsoft secrets through managed-identity references.

The hosted origin is public, while every application workspace remains protected by personal
Microsoft authentication, CSRF, and per-user ownership. The
[Azure deployment runbook](services/azure/README.md) records provisioning, migration, verification,
rotation, and rollback.

## Documentation

- [Client and finance policy](docs/client-brief.md)
- [Architecture](docs/architecture.md)
- [API and lifecycle reference](docs/api-layer.md)
- [Implementation journal](docs/implementation-journal.md)
- [Azure pricing assumptions](docs/pricing.md)
- [Outlook integration roadmap](docs/outlook-roadmap.md)
- [Repository structure](PROJECT_STRUCTURE.md)

## Project status

Microsoft login, per-user ownership, document processing, validation, GL suggestion, review decisions,
history, correction drafting, and the Azure deployment are implemented. The next product slice is an
explicit, idempotent Outlook send action using the current user's delegated `Mail.Send` permission.
Inbox reading, automatic ingestion, queues, and accounting-system integrations remain outside the
current application.
