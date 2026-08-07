# Target architecture

Invoice Review will be built as a small local full-stack application. The learner starter intentionally contains only a FastAPI health endpoint and a React landing screen.

## Intended boundaries

- Provider adapters normalize Azure responses before data reaches the domain.
- Deterministic invoice and receipt rules remain separate from model extraction.
- Routes own HTTP concerns, a service owns orchestration, and a repository owns SQLite access.
- Environment values are read through one backend settings module and one frontend environment module.
- Microsoft credentials and delegated tokens remain in the backend; React receives only ordinary
  user/session status and a session-bound CSRF value.
- Every review lookup and source-file access is scoped by the current stable Microsoft user.
- A person approves, rejects, or requests a supplier correction after seeing evidence and uncertainty.

## Target flow

```mermaid
flowchart LR
    user[Finance administrator] --> identity[Microsoft personal-account login]
    identity --> allowlist[Exact configured email allowlist]
    allowlist --> ui[React review UI]
    ui -->|HttpOnly session plus CSRF| api[FastAPI]
    api --> auth[(Users, sessions, encrypted MSAL cache)]
    api --> providers[Azure provider adapters]
    providers --> normalized[Normalized document data]
    normalized --> rules[Deterministic finance rules]
    rules --> db[(SQLite)]
    db -->|Owner-scoped reviews and files| ui
```

## Starter checkpoint

The backend exposes `GET /health`, the frontend renders the starter screen, the fictional corpus is available under `samples/`, and no completed review workflow exists on `main`.

## Deployed checkpoint

As of 2026-08-07, the existing Azure Container App runs the backend-owned Microsoft-login and
owner-scoped review architecture above. The earlier shared-password runtime has been replaced;
Azure ingress remains restricted to the operator network as an additional boundary. Azure Files
persists schema-versioned SQLite data, encrypted per-user MSAL caches, opaque application sessions,
and owner-scoped uploads across revisions. Outlook sending remains a later explicit-action slice.
