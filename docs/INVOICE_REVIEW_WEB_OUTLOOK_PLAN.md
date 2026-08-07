# Invoice Review: Microsoft login and Outlook sending plan

This is the implementation checklist for adding Microsoft login and Outlook
email sending to the Invoice Review project described in `PROJECT_STRUCTURE.md`.

The intended first release is:

- the frontend shows Microsoft login before any application screen;
- more than one user can use the app;
- only explicitly allowed Microsoft email addresses can enter;
- each user sees only their own reviews and files;
- each user sends email from their own Microsoft account;
- Microsoft tokens and secrets never reach React;
- email is sent only after an explicit reviewer action.

This replaces the hosted shared-password login as the real application identity.
The shared password may remain only while the change is being developed; remove
it before this first release so Microsoft login is the first user-facing gate.

Complete the work in this order:

- [x] Copy the safe reference files listed in section 2 into the target project.
- [x] Create the separate confidential Entra web app in section 4.
- [x] Add local configuration from section 5; Key Vault secrets on deploy remain for production.
- [x] Add the user, connection, session, ownership, and schema-version migrations. Send-audit
  tables remain for the Outlook send slice.
- [x] Implement the backend auth modules from sections 3 and 7-8. Outlook send modules in sections
  9-10 remain pending.
- [x] Remove the shared-password identity boundary described in section 8.
- [x] Add the frontend login gate from section 11. The explicit send action remains pending.
- [x] Deploy the Microsoft-login and owned-review slice to the existing Container App. The hosted
  login was confirmed on 2026-08-07, and the transitional password runtime/secret references were
  removed after the recovery snapshot and owned-schema migration.
- [ ] Complete the remaining hosted auth drills from sections 12 and 13: cross-account review/file
  isolation with created reviews, an unlisted account, logout/CSRF, browser-session survival across
  restart, and live allowlist removal/restoration. Local coverage for these cases passed on
  2026-08-04.
- [ ] Implement the explicit Outlook send slice from sections 9-13. `Mail.Send` consent and encrypted
  per-user MSAL caches are prepared, but no send route or control exists yet.
- [ ] Leave inbox reading and automatic ingestion for the later phase in section
  14.

## 1. Keep this dependency direction

```text
React
  -> FastAPI auth/outlook routes
  -> application services
  -> provider interfaces
  -> MSAL and Microsoft Graph adapters

application services
  -> repositories
  -> SQLite
```

React starts login, shows connection state, and requests a send. FastAPI owns
the OAuth flow, application session, allowlist, token cache, Graph calls, review
ownership checks, and send audit.

Do not put Outlook code in `app/pipeline/`. Processing and reprocessing must
never send email as a side effect.

Keep the existing correction-email boundary:

```text
app/correction_email/  -> creates a supplier-safe draft
app/outlook/           -> sends a reviewer-approved message
```

## 2. Bring these examples from this repository

Copy these files into a non-runtime reference folder such as
`docs/reference/outlook-cli/`. Do not import them directly from the production
backend; they are examples to port and adapt.

| Source file | Why to bring it |
|---|---|
| [`SETUP_FROM_SCRATCH.md`](SETUP_FROM_SCRATCH.md) | Records the correct personal-account audience, scopes, consent flow, and mistakes already encountered. |
| [`outlook_inbox/graph.py`](outlook_inbox/graph.py) | Shows the tested Graph endpoints, error mapping, attachment download, send payload, and no-retry rule for sending. |
| [`outlook_inbox/cli.py`](outlook_inbox/cli.py) | Shows recipient validation, text/HTML message construction, Base64 attachments, dry-run behavior, and safe send wording. |
| [`outlook_inbox/auth.py`](outlook_inbox/auth.py) | Shows token-cache and authentication-record lessons. Do not copy its device-code flow into the web app. |
| [`outlook_inbox/config.py`](outlook_inbox/config.py) | Shows centralized configuration loading and validation. |
| [`outlook_inbox/files.py`](outlook_inbox/files.py) | Useful later when inbox attachments are downloaded to backend storage. |
| [`outlook_inbox/state.py`](outlook_inbox/state.py) | Useful later when inbox delta cursors become per-user database state. |
| [`scripts/graph-delegated-permissions.json`](scripts/graph-delegated-permissions.json) | Provides the tested delegated permission IDs. The web app initially needs only `User.Read` and `Mail.Send`. |
| [`tests/test_graph.py`](tests/test_graph.py) | Shows how to test Graph requests, errors, throttling, binary responses, and non-retried sends without live email. |
| [`tests/test_cli.py`](tests/test_cli.py) | Shows message-building and validation tests to port into the new mail service tests. |
| [`tests/test_auth.py`](tests/test_auth.py) | Shows authentication-state permission and persistence tests. Adapt these to web sessions and encrypted MSAL caches. |

You may also bring `scripts/provision-app.sh` as a reference, but do not run it
unchanged. It creates a public device-code client. Invoice Review needs a
confidential web application with web redirect URIs and a backend credential.

Never copy `config.dev.cfg`, `.state/`, `downloads/`, access tokens, refresh
tokens, client secrets, or real mailbox data.

## 3. Add the backend modules

Create:

```text
backend/app/
├── auth/
│   ├── routes.py
│   ├── service.py
│   ├── repository.py
│   ├── schemas.py
│   └── dependencies.py
├── outlook/
│   ├── routes.py
│   ├── service.py
│   ├── repository.py
│   ├── schemas.py
│   └── ports.py
└── providers/
    ├── microsoft_identity.py
    └── microsoft_graph_mail.py
```

Responsibilities:

- `auth/routes.py`: login start, callback, session status, and logout HTTP.
- `auth/service.py`: completes Microsoft login, checks the allowlist, creates or
  updates the user, and creates the application session.
- `auth/repository.py`: users, login transactions, sessions, and encrypted MSAL
  token caches.
- `auth/dependencies.py`: one `CurrentUser` FastAPI dependency used by every
  protected route.
- `providers/microsoft_identity.py`: the only code that imports and uses MSAL.
- `outlook/routes.py`: connection status, disconnect, and send HTTP endpoints.
- `outlook/service.py`: validates ownership and message input, acquires a token
  silently, sends once, and records the outcome.
- `outlook/ports.py`: provider-independent identity and mail interfaces.
- `providers/microsoft_graph_mail.py`: async Graph HTTP implementation.
- `outlook/repository.py`: send idempotency and audit records.

Wire these dependencies in `backend/app/main.py`, following the current lazy
provider construction pattern. Add all new settings only through
`backend/app/config.py`.

Add direct, locked backend dependencies rather than relying on transitive ones:

```bash
cd backend
uv add msal httpx cryptography
uv lock
```

React does not need an MSAL package because the backend owns the complete OAuth
flow.

## 4. Create a separate Entra web app registration

Do not reuse the CLI app for production. Create a separate registration:

```text
Display name: invoice-review-outlook-web
Supported accounts: PersonalMicrosoftAccount
Authority: https://login.microsoftonline.com/consumers
Application type: confidential web application
Public client flow: disabled
```

Register exact web redirect URIs:

```text
http://localhost:8000/api/auth/microsoft/callback
https://<production-host>/api/auth/microsoft/callback
```

Create a target-project permission file containing only the initial Graph
delegated permissions:

```json
[
  {
    "resourceAppId": "00000003-0000-0000-c000-000000000000",
    "resourceAccess": [
      {
        "id": "e1fe6dd8-ba31-4d61-89e7-88639da4683d",
        "type": "Scope"
      },
      {
        "id": "e383f46e-2787-4529-855e-0e479a3ffac0",
        "type": "Scope"
      }
    ]
  }
]
```

These are `User.Read` and `Mail.Send`. Do not request `Mail.Read` or
`Mail.ReadWrite` until inbox access is implemented.

Example Azure CLI setup:

```bash
az login

az ad app create \
  --display-name invoice-review-outlook-web \
  --sign-in-audience PersonalMicrosoftAccount \
  --is-fallback-public-client false \
  --web-redirect-uris \
    http://localhost:8000/api/auth/microsoft/callback \
    https://<production-host>/api/auth/microsoft/callback \
  --required-resource-accesses @microsoft-graph-permissions.json
```

Copy the returned Application client ID. Create one backend credential for the
web app. A client secret is the simplest first implementation; store it in Key
Vault immediately and give it an expiry and rotation procedure. A certificate
can replace it later.

For example:

```bash
az ad app credential reset \
  --id <APPLICATION_CLIENT_ID> \
  --append \
  --display-name invoice-review-backend \
  --years 1
```

The secret value is returned only when it is created. Put it directly into the
existing Key Vault deployment flow and do not save it in a project file.

Do not put the secret in Git, a `VITE_*` variable, frontend JavaScript, browser
storage, or an API response.

Pass these Microsoft Graph resource scopes to MSAL at login:

```text
User.Read Mail.Send
```

MSAL adds the reserved OpenID scopes needed for the ID token and refresh-token
behavior. Do not add `openid`, `profile`, or `offline_access` to the MSAL Python
`scopes` argument; passing reserved scopes explicitly can fail validation.

Use MSAL Python's authorization-code helpers. Do not build OAuth URLs or token
requests manually.

References:

- [Microsoft authorization-code flow](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow)
- [MSAL Python token acquisition](https://learn.microsoft.com/en-us/entra/msal/python/getting-started/acquiring-tokens)
- [Microsoft identity scopes and OpenID Connect](https://learn.microsoft.com/en-us/entra/identity-platform/scopes-oidc)
- [Microsoft Graph permissions](https://learn.microsoft.com/en-us/graph/permissions-reference)

## 5. Add configuration and secret injection

Add validated backend settings:

```text
MICROSOFT_CLIENT_ID
MICROSOFT_CLIENT_SECRET
MICROSOFT_AUTHORITY=https://login.microsoftonline.com/consumers
MICROSOFT_REDIRECT_URI
MICROSOFT_LOGIN_SCOPES=User.Read Mail.Send
MICROSOFT_ALLOWED_EMAILS=user1@example.com,user2@example.com
MICROSOFT_TOKEN_ENCRYPTION_KEY
FRONTEND_BASE_URL
SESSION_COOKIE_SECURE
SESSION_TTL_SECONDS
```

Rules:

- `MICROSOFT_ALLOWED_EMAILS` is an exact, case-insensitive email list. Do not
  support domain wildcards in the first version.
- Fail startup in production if the allowlist is empty.
- Store the client secret and token-encryption key in Key Vault.
- Keep the client ID, authority, redirect URI, and allowlist as ordinary
  deployment configuration.
- Set the local redirect URI to the backend callback on port 8000.
- Set the production redirect URI to the exact HTTPS callback registered in
  Entra.

Update `services/azure/foundation.bicep`, `application.bicep`, and `deploy.sh` to
create/inject the new secrets through the existing Key Vault and managed
identity path. The managed identity may read Key Vault; it does not replace the
user's delegated Microsoft Graph authorization.

## 6. Add the database ownership and authentication records

Add migrations for:

```text
users
- id
- microsoft_issuer
- microsoft_subject
- email
- display_name
- created_at
- updated_at

microsoft_connections
- user_id
- home_account_id
- encrypted_token_cache
- granted_scopes
- connected_at
- updated_at
- requires_reconnect

oauth_login_transactions
- id_hash
- encrypted_auth_flow
- expires_at
- used_at

application_sessions
- id_hash
- user_id
- csrf_hash
- created_at
- expires_at
- revoked_at

email_sends
- id
- user_id
- review_id
- idempotency_key
- recipient
- subject
- status
- accepted_at
- created_at
```

Use `(microsoft_issuer, microsoft_subject)` as the stable Microsoft identity.
Do not use email as the user primary key. Email is used for allowlist admission
and display only.

Add `owner_user_id` to every review. Then update all repository methods so that
read, history, update, approval, rejection, preview, deletion, and source-file
access require both `review_id` and the current `user_id`.

For existing development rows, either assign them once to a known bootstrap user
or clear the development database. Do not leave rows with no owner in a
multi-user deployment.

Use a real migration or explicit schema-version step. Do not silently delete or
rebuild a production database at startup.

## 7. Implement Microsoft login as the application login

Add these routes:

```http
GET  /api/auth/microsoft/start
GET  /api/auth/microsoft/callback
GET  /api/session
POST /api/logout
```

### Login start

- Generate a random, one-time login transaction ID.
- Call MSAL `initiate_auth_code_flow()` with the configured scopes and redirect
  URI.
- Store the returned auth-flow object server-side, encrypted, with a ten-minute
  expiry.
- Store only the random transaction ID in an `HttpOnly`, `SameSite=Lax` cookie.
- Redirect the browser to MSAL's `auth_uri`.

### Callback

- Load and consume the one-time login transaction.
- Call MSAL `acquire_token_by_auth_code_flow()` with the stored flow and callback
  parameters. This verifies the flow state.
- Reject expired, missing, reused, or mismatched flows.
- Call Graph `/me` with the acquired `User.Read` token.
- Normalize `mail` or `userPrincipalName` to lowercase.
- Compare it with `MICROSOFT_ALLOWED_EMAILS`.
- If it is not allowed, discard the token cache, create no user or session, and
  return a clear access-denied page or frontend redirect.
- If allowed, upsert the user using the ID token's issuer and subject, persist
  the encrypted serialized MSAL cache, create an application session, and
  redirect to `FRONTEND_BASE_URL`.

### Session

- Put an opaque random session token in the browser cookie.
- Store only its cryptographic hash in SQLite.
- Use `HttpOnly`, `Secure` in production, `SameSite=Lax`, and a narrow path.
- Use a bounded lifetime, for example eight hours.
- Rotate the session after login.
- Revoke it on logout.
- Recheck that the user's email is still in the configured allowlist whenever a
  session is loaded. Removing an email from configuration must block new API
  access without waiting for token expiry.

Add CSRF protection for state-changing cookie-authenticated requests. Return a
session-bound CSRF value from `/api/session`, send it as `X-CSRF-Token`, and
verify it together with the request `Origin`.

Never log authorization codes, client secrets, access tokens, refresh tokens,
serialized token caches, session tokens, or CSRF tokens.

## 8. Replace the shared-password boundary

Update `services/web.py` so that:

- the compiled frontend and static assets are public enough to show the
  Microsoft login screen;
- `/health`, login start, callback, session status, and logout are reachable as
  required by their flow;
- protected API routes use the FastAPI `CurrentUser` dependency;
- the old shared-password cookie is no longer treated as user identity;
- unauthenticated API requests return `401`, not the frontend HTML page.

During migration, if the shared password still exists, every API operation must
still require a Microsoft application session and use its user ID. Remove the
shared-password screen and cookie before the first release described here.

Review the existing Container App IP allowlist. It may remain as an extra network
restriction, but every intended user must be able to reach it. It cannot replace
Microsoft login or the email allowlist.

## 9. Implement the Graph providers asynchronously

Use `httpx.AsyncClient` or the async Microsoft Graph SDK. Do not call the CLI's
blocking `requests` implementation directly from async FastAPI routes.

`MicrosoftIdentityProvider` must:

- create the MSAL confidential client;
- deserialize the current user's token cache;
- select the stored account;
- call `acquire_token_silent()` for the required scopes;
- persist the cache again whenever MSAL changes it;
- set `requires_reconnect` when interaction is required.

`MicrosoftGraphMailProvider` must initially support:

```http
GET  /v1.0/me
POST /v1.0/me/sendMail
```

Return provider-independent Pydantic results. Do not expose raw Graph SDK or JSON
objects outside the adapter.

Use structured Graph errors and request IDs in server logs, but never include
tokens or full private message bodies.

Do not automatically retry `POST /me/sendMail` after a timeout, connection
failure, `503`, or `504`. The message may already have been accepted. Mark that
attempt `unknown` and tell the user to check Sent Items before trying again.

## 10. Add the send-email application flow

Prefer a product-specific endpoint:

```http
GET    /api/outlook/status
DELETE /api/outlook/connection
POST   /api/reviews/{review_id}/correction-email/send
```

Suggested send request:

```json
{
  "to": "supplier@example.com",
  "subject": "Correction needed for invoice INV-2026-104",
  "body": "Please correct the VAT amount and send a new invoice.",
  "idempotencyKey": "6ab6c1c1-8026-4419-9ef8-bfdef331466b"
}
```

The route and service must:

- require `CurrentUser` and a valid CSRF token;
- load the review using both review ID and current user ID;
- accept sending only from a valid lifecycle state chosen by product policy;
- validate one recipient, subject length, body length, and control characters;
- never accept a client-supplied `from` address;
- use Graph `/me/sendMail`, so Microsoft chooses the signed-in user's mailbox;
- require an idempotency key and store one result per user/key;
- disable the send button while the request is running;
- return `accepted`, `unknown`, or a structured failure;
- record recipient, subject, review ID, user ID, time, and outcome;
- avoid storing the full body unless audit policy requires it.

Sending remains an explicit reviewer action. Generating, opening, processing,
approving, rejecting, or reprocessing a review must not send email.

## 11. Add the frontend login gate

Update:

```text
frontend/src/App.tsx
frontend/src/lib/api.ts
frontend/src/lib/types.ts
frontend/src/components/CorrectionEmailDialog...
```

Add focused components if useful:

```text
frontend/src/components/MicrosoftLogin.tsx
frontend/src/components/UserMenu.tsx
frontend/src/components/OutlookStatus.tsx
```

On initial load:

1. Call `GET /api/session` with `credentials: "include"`.
2. While it is pending, show a neutral loading screen, not invoice data.
3. On `401`, show only the Microsoft login screen.
4. The login button performs top-level navigation to
   `/api/auth/microsoft/start`.
5. On success, store only ordinary user/status data in React memory.
6. Never store Graph or session tokens in local storage or session storage.

For authenticated API calls:

- use `credentials: "include"`;
- add the session CSRF value to `X-CSRF-Token` for state changes;
- configure backend CORS with explicit localhost/production origins and
  credentials enabled; never use `*` with credentials.

In the correction-email dialog:

- keep the current draft-generation step;
- allow the reviewer to inspect and, if product policy permits, edit the draft;
- show the connected Microsoft email address;
- add one `Send with Outlook` button;
- generate one idempotency key per intended send;
- show `Accepted by Outlook`, not `Delivered`;
- on an `unknown` result, tell the user to check Sent Items before retrying.

## 12. Add verification before deployment

Backend automated tests must cover:

- login start creates a one-time state and correct redirect;
- callback rejects missing, expired, reused, and mismatched state;
- an allowed Microsoft email creates a user and session;
- an unlisted email creates neither;
- allowlist matching is exact and case-insensitive;
- session cookies and CSRF checks are enforced;
- logout revokes the session;
- token cache is encrypted at rest and can refresh silently;
- a removed allowlist entry loses API access;
- every review/file operation is owner-scoped;
- one user's review cannot be read, edited, previewed, deleted, or emailed by
  another user;
- send payload is correct;
- duplicate idempotency keys do not submit twice;
- ambiguous sends are not retried;
- tokens and message bodies are absent from logs.

Frontend verification must cover:

- unauthenticated users see only login;
- authenticated users enter the existing app flow;
- API calls include credentials and CSRF headers;
- the send button cannot double-submit;
- accepted, reconnect-required, denied, expired-session, and unknown-send states
  are understandable;
- TypeScript, ESLint, and production Vite build pass.

Live verification must use two allowed test accounts and one unlisted account:

1. Each allowed account logs in independently.
2. Each sees only its own reviews.
3. Each sends one uniquely titled email to an address it controls.
4. Each email appears exactly once in that account's Sent Items.
5. The unlisted account completes Microsoft authentication but is denied by the
   application and receives no session.
6. Restart the backend and confirm existing sessions/token caches still work.
7. Remove one address from the allowlist and confirm its API access stops.

## 13. Production deployment checklist

- HTTPS is mandatory in production.
- Entra production redirect URI exactly matches the deployed callback.
- Client secret and token-encryption key come from Key Vault.
- Secret expiry and rotation are documented and monitored.
- Allowed emails are explicit deployment configuration.
- Cookies are `HttpOnly`, `Secure`, and `SameSite=Lax`.
- CORS and Origin checks use exact origins.
- Session and OAuth transaction cleanup runs regularly.
- Database backups include auth/review data and are access-controlled.
- Logs exclude tokens, secrets, source documents, and full email bodies.
- Rate-limit login start, callback failures, and email submission per user.
- Keep the deployment at one worker/replica while using SQLite on Azure Files.
- Health checks do not require login and do not expose configuration.

## 14. Later inbox phase

Do not include this in the first send milestone.

For user-requested inbox checks:

- add delegated `Mail.Read` through incremental consent;
- add `GET /api/outlook/inbox`;
- add `GET /me/mailFolders/inbox/messages` to the Graph provider;
- store any delta cursor per user in SQLite, not in a global file;
- reuse attachment safety ideas from `files.py`.

For automatic received-email processing, add Graph change notifications, a
public HTTPS webhook, subscription renewal, reconciliation with delta queries,
and queued background work. The current IP-allowlisted ingress and lack of a
worker/scheduler conflict with webhooks; a separate public Azure Function plus a
queue is a cleaner later design.

Reference: [Microsoft Graph webhook delivery](https://learn.microsoft.com/en-us/graph/change-notifications-delivery-webhooks).

## Definition of done for the first release

- The first visible application screen is Microsoft login.
- Only exact allowlisted personal Microsoft accounts receive sessions.
- Multiple users have isolated reviews, files, tokens, and send history.
- Tokens and client credentials remain backend-only and encrypted at rest.
- The correction-email dialog sends from the current user's Outlook account only
  after explicit confirmation.
- One intended send cannot be submitted twice by a double click or normal retry.
- All automated and live multi-user isolation tests pass.
- Inbox reading and automatic email ingestion remain out of scope until the next
  phase.
