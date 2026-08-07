# Backend agent instructions

Read [../AGENTS.md](../AGENTS.md) first. This file adds backend-specific conventions.

## Stack and layout

- Python 3.12+, uv, FastAPI, uvicorn, Pydantic v2, SQLAlchemy 2, and SQLite.
- Azure AI Document Intelligence and Azure OpenAI remain behind provider adapters.
- MSAL and Microsoft Graph profile handling remain behind the Microsoft identity adapter.
- Ruff owns backend import/style verification.

```text
backend/app/
├── main.py              FastAPI construction and dependency wiring
├── config.py            The only backend settings boundary
├── database.py          Shared engine/base and explicit schema version
├── auth/                Users, OAuth transactions, sessions, CSRF, and identity ports
├── invoices/            Review HTTP, orchestration, persistence, schemas, and policy
├── accounting/          Fixed GL catalog and validated selections
├── pipeline/            Classification, extraction, validation, and GL steps
├── correction_email/    Eligibility and provider-independent draft generation
├── providers/           Azure, OpenAI, MSAL, and Graph adapters
├── services/            Provider-independent application services and prompts
└── schemas/             Shared normalized/evidence models
```

## Boundaries and code style

- Routes own HTTP parsing, response models, status codes, and cookie handling.
- Services orchestrate workflows through explicit interfaces.
- Repositories own SQLAlchemy and SQLite access.
- Provider adapters are the only modules allowed to expose third-party SDK types.
- Deterministic validation remains separate from AI extraction/generation.
- Document Intelligence owns financial-field extraction; do not invent an undocumented merge layer.
- Every invoice repository operation must include the current owner user ID.
- Resolve source paths only after an owner-scoped database lookup.
- Keep public functions typed and modules focused. Prefer standard-library capabilities over helper
  packages when the implementation remains clear.
- The current Azure and SQLite clients are synchronous. Use normal FastAPI `def` handlers for those
  request paths rather than blocking an async event loop.

## Configuration and security

- `app/config.py` is the only backend configuration boundary.
- Do not call `os.getenv`, read `os.environ`, or load dotenv values in application modules.
- Fail clearly when required configuration is absent.
- Preserve the personal-account audience, issuer/subject identity, encrypted caches, hashed opaque
  credentials, owner scoping, CSRF, exact Origin, callback state, and log redaction.
- Never commit `.env`, provider keys, client secrets, token-encryption keys, databases, uploads, or
  documents outside the fictional corpus.

## Dependencies

- Never add a dependency without explicit repository-owner approval.
- Use exact direct versions and commit `uv.lock` with an approved dependency change.
- Keep `add-bounds = "exact"` and `exclude-newer = "7 days"` under `[tool.uv]`.
- Install with `uv sync --locked`.
- Existing-environment commands use `uv run --locked --no-sync`.

## Verification

```bash
uv sync --locked
uv run --locked --no-sync ruff check app ../playground ../services
```

Provider/corpus evaluators may consume Azure capacity and should be run only when the change needs
live evidence. Complete verification also includes startup readiness and the relevant manual
authentication/review workflow. Focused automated tests may be added with explicit framework and
dependency approval.
