# Architecture

Invoice Review is a small full-stack application with explicit provider, policy, persistence, and
identity boundaries. Local development runs separate Vite and FastAPI processes; the deployed form
serves the compiled React assets and API from one Azure Container App.

## Application boundaries

- Provider adapters normalize Azure, OpenAI, MSAL, and Graph responses before data reaches the
  application services.
- Azure OpenAI classifies the uploaded document and suggests a GL account from normalized fields.
- Azure AI Document Intelligence extracts invoice or receipt fields and retains source evidence.
- Deterministic invoice and receipt policies remain separate from AI behavior.
- Routes own HTTP concerns, services own orchestration, and repositories own SQLite access.
- Microsoft credentials and delegated tokens remain in the backend; React receives only ordinary
  user/session status and a session-bound CSRF value.
- Every review lookup, duplicate check, and source-file access is scoped by the stable Microsoft user.
- A person approves, rejects, or requests a correction after reviewing evidence and uncertainty.

## System flow

```mermaid
flowchart LR
    user[Finance administrator] --> identity[Microsoft personal-account login]
    identity --> allowlist[Exact configured email allowlist]
    allowlist --> ui[React review UI]
    ui -->|HttpOnly session and CSRF| api[FastAPI]
    api --> auth[(Users, sessions, encrypted MSAL cache)]
    api --> classification[Azure OpenAI classification]
    api --> extraction[Document Intelligence extraction]
    extraction --> normalized[Normalized financial data]
    normalized --> rules[Deterministic finance rules]
    normalized --> gl[Catalog-backed GL suggestion]
    rules --> db[(SQLite)]
    gl --> db
    db -->|Owner-scoped reviews and files| ui
```

## Runtime profiles

### Local

- Vite runs at `http://localhost:5173` and proxies API requests to FastAPI at port 8000.
- SQLite and uploads live under ignored `backend/data/`.
- The Microsoft callback returns to localhost and cookies are non-secure for local HTTP only.

### Azure

- One Linux/AMD64 image contains the compiled frontend and FastAPI runtime.
- Azure Container Apps remains at one worker and one replica while SQLite uses Azure Files.
- A managed identity pulls from ACR and resolves Key Vault secret references.
- The Microsoft callback and frontend origin use the exact Container App HTTPS origin.
- The operator-network ingress allowlist remains an additional restriction, not application identity.
- Production API documentation is disabled while `/health` and the React login shell remain public
  inside the allowed network.

## Current scope

Document Intelligence is the sole financial-field extractor. Azure OpenAI is used for document
classification, GL suggestion, and correction-email drafting; it does not independently extract and
merge a second field set. Correction-email output is read-only text for copy/paste. Outlook sending,
mailbox reading, background processing, and accounting integrations remain roadmap items.
