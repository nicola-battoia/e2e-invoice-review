# Outlook integration roadmap

Invoice Review already owns the identity, session, consent, and encrypted token-cache foundations
needed for delegated Microsoft Graph actions. Outlook sending remains deliberately separate from
document processing: no upload, reprocessing, correction, approval, or rejection path may send
email as a side effect.

## Completed foundation

- A separate confidential Entra web application accepts personal Microsoft accounts only.
- Authorization uses the `consumers` authority and exact local/production callbacks.
- Delegated consent contains `User.Read` and `Mail.Send`; no mailbox-read permission is present.
- FastAPI completes the authorization-code flow and calls Graph `/me` before allowlist admission.
- Stable identity uses validated issuer/subject claims rather than email as a primary key.
- MSAL token caches are encrypted per user and remain backend-only.
- Application sessions are opaque, hashed, expiring, CSRF-bound, and rechecked against the current
  allowlist.
- Reviews, duplicate detection, and source documents are owner-scoped.
- The deployed Container App uses Key Vault references for the client secret and stable encryption
  key.

## Remaining identity verification

The local two-account walkthrough is complete and hosted Microsoft sign-in is working. The following
production exercises remain explicit operational checks:

- create one hosted review per allowed account and confirm disjoint history and files;
- confirm cross-account review/document identifiers return `404`;
- complete authentication with an unlisted account and confirm no user, connection, or session is
  created;
- verify authenticated logout plus missing/wrong CSRF and wrong-Origin rejection;
- restart the active revision and confirm the browser session and encrypted cache still work;
- remove one address from the deployed allowlist, confirm its existing API session is denied, then
  restore the original list.

## Next slice: explicit Outlook sending

Add a backend `app/outlook/` feature with routes, service, repository, provider port, and Microsoft
Graph adapter. The first interface should expose:

| Method | Endpoint | Behavior |
| --- | --- | --- |
| `GET` | `/api/outlook/connection` | Return ordinary connection/reconnect status for the current user. |
| `POST` | `/api/reviews/{review_id}/correction-email/send` | Submit one reviewer-confirmed correction message from the current user's mailbox. |

The send operation must:

- require the current application session, exact Origin, and CSRF token;
- load the review through the owner-scoped repository;
- accept the editable recipient, subject, and body that the reviewer explicitly confirmed;
- validate recipient syntax and reasonable subject/body limits in the backend;
- acquire `Mail.Send` silently from the user's encrypted MSAL cache;
- call Graph `/v1.0/me/sendMail` so Microsoft selects the signed-in user's mailbox;
- use an application idempotency key and persisted send-attempt record to stop normal double submits;
- never retry an ambiguous send automatically;
- report `accepted`, not `delivered`, after Graph returns success;
- return a reconnect-required state when delegated authorization cannot be refreshed;
- avoid logging recipients, message bodies, tokens, Graph authorization headers, or token caches.

The current correction-draft service remains the content boundary. It produces supplier-safe text;
the Outlook service sends only after a separate, visible confirmation action.

## Frontend slice

- Show the current Microsoft connection status beside the existing correction draft.
- Add one **Send with Outlook** action after the reviewer has reviewed recipient, subject, and body.
- Disable double submission while a send is in flight.
- Display accepted, reconnect-required, denied, expired-session, and unknown-result states without
  implying delivery.
- Keep all Microsoft credentials and tokens out of React and browser storage.

## Persistence and verification

Add owner-scoped send-attempt records containing the review, idempotency key, ordinary status,
timestamps, Graph request identifier when safe, and failure category. Do not store access tokens or
unnecessary message bodies.

Verification must cover:

- two allowed accounts each send a uniquely titled message to an address they control;
- each message appears exactly once in the correct account's Sent Items;
- cross-user reviews cannot be sent;
- repeated idempotency keys do not submit twice;
- ambiguous Graph failures are surfaced without an automatic retry;
- reconnect and expired-session states are understandable;
- logs and database inspection expose no tokens or unnecessary message content;
- consent still contains only `User.Read` and `Mail.Send`.

## Later mailbox phase

Inbox reading is not part of the send slice. A later user-requested mailbox feature would require
incremental `Mail.Read` consent, owner-scoped delta cursors, safe attachment storage, and explicit
reconciliation. Automatic ingestion additionally needs Graph change notifications, subscription
renewal, a public webhook, and queued background processing; that architecture does not fit the
current IP-restricted single-container deployment.
