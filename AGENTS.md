# Invoice Review agent instructions

Read `docs/client-brief.md`, `docs/architecture.md`, and `docs/implementation-journal.md` before
changing the project.

## Stack

- Backend: Python 3.12+, uv, FastAPI, Pydantic v2, SQLAlchemy 2, SQLite.
- Extraction: Azure AI Document Intelligence `prebuilt-invoice` and `prebuilt-receipt`.
- AI behavior: Azure OpenAI Responses API for classification, GL suggestion, and correction-email
  drafting with strict structured output.
- Identity: confidential personal-Microsoft-account authorization-code flow, opaque application
  sessions, CSRF, encrypted MSAL caches, and per-user ownership.
- VAT checks: local EU structure/checksum validation with `python-stdnum`; no live VIES claim.
- Frontend: Vite, React, strict TypeScript, Tailwind CSS, pnpm.
- Hosting: publicly reachable one-worker/one-replica Azure Container App with Azure Files, Key Vault,
  ACR, and managed identity.

## Boundaries

- Azure SDK types stop in `backend/app/providers/azure_document_intelligence.py`.
- OpenAI SDK types stop in provider adapters under `backend/app/providers/`.
- MSAL and Graph-specific response handling stop in `backend/app/providers/microsoft_identity.py`.
- Azure OpenAI classifies documents and suggests GL accounts; Document Intelligence owns extracted
  financial fields.
- The GL catalog and selection validation live in `backend/app/accounting/`; model output never
  becomes business policy.
- Business rules live in `backend/app/invoices/validation.py` and remain pure.
- HTTP concerns live in `routes.py`; orchestration lives in `service.py`; SQLite access lives in
  `repository.py`.
- Settings are read only through `backend/app/config.py` and `frontend/src/lib/env.ts`.
- Every review/file operation remains owner-scoped and every mutation retains CSRF and exact-Origin
  enforcement.
- Outlook sending must be an explicit reviewer action and follow `docs/outlook-roadmap.md`. Inbox
  ingestion, background workers, and accounting integrations remain out of scope.

## Dependencies

- Never add a dependency without explicit repository-owner approval.
- Propose the exact pinned version and explain why it is preferable to a small local implementation.
- Pin direct dependencies exactly and commit `backend/uv.lock` or `frontend/pnpm-lock.yaml` with an
  approved dependency change.
- Keep `[tool.uv] add-bounds = "exact"` and `exclude-newer = "7 days"`.
- Keep `savePrefix: ""`, `minimumReleaseAge: 10080`, and `minimumReleaseAgeStrict: true`.
- Install with `uv sync --locked` and `pnpm install --frozen-lockfile`.
- Commands that must use the existing backend environment run with `uv run --locked --no-sync`.

## Documentation

Update `docs/implementation-journal.md` with meaningful working slices, including the outcome,
important decisions, verification, and operational changes. Keep the README focused on current
product behavior rather than chronological implementation detail.

## Verification

- Backend: Ruff over `backend/app`, `playground`, and `services`.
- Frontend: TypeScript, ESLint, and a production Vite build.
- Infrastructure: both Bicep builds and both deployment-script syntax checks.
- Provider behavior: explicit fictional-corpus evaluators only when live Azure usage is intended.
- Product behavior: a manual browser walkthrough for authentication, upload, processing, review,
  correction, decisions, history, ownership, and logout.
- The repository does not currently contain a committed automated test suite. New feature work may
  add focused tests when their framework/dependencies are explicitly approved.

## Secrets and data

Never commit `.env`, Azure keys, Microsoft credentials, uploaded invoices, private documents,
SQLite databases, tokens, browser state, or screenshots containing personal account information.
Generated samples and portfolio images must contain only fictional data.
