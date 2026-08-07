# Azure Container Apps deployment

This deployment serves the compiled React login shell and protected FastAPI API from one Container
App. Azure ingress is publicly reachable over HTTPS, and backend-owned Microsoft login accepts any
personal Microsoft account while keeping reviews and files owner-scoped.

**Status (2026-08-07):** The public portfolio revision
`invoice-review--r20260807141256` is healthy at 100% traffic on image digest
`sha256:e1053b404b6b17cfbf796cfb89239866601207797072b471c0776a33cf767ada`.
Microsoft login has replaced the shared-password runtime, any personal Microsoft account may sign
in, and there is no Container App IP restriction or application email allowlist. Outlook sending is
not implemented.

## Runtime shape

- One Linux/AMD64 image built by ACR and deployed by immutable digest.
- One Uvicorn worker and exactly one Container App replica.
- Azure Files mounted at `/app/backend/data` for SQLite, encrypted Microsoft connection state, and
  owner-scoped uploads.
- Key Vault references for Azure provider keys, the Microsoft confidential-client secret, and the
  MSAL/token encryption key.
- Public `/health` and React assets; protected review, document, GL, session, and logout API routes.
- Production `/docs`, `/redoc`, and `/openapi.json` disabled.

The managed identity reads Key Vault and pulls the image. It does not replace the user's delegated
Microsoft authorization.

## Prerequisites

Install Azure CLI, sign in, select the intended subscription, and install the Container Apps
extension:

```bash
az login
export SUBSCRIPTION_ID="replace-with-subscription-id"
az account set --subscription "$SUBSCRIPTION_ID"
az extension add --name containerapp --upgrade
```

The existing resource group must be `rg-invoice-review`; the scripts deliberately do not create or
delete it.

## Register Microsoft login

Use a separate app registration from the Outlook CLI reference. The checked-in permissions file
contains delegated `User.Read` and `Mail.Send` only.

```bash
export PRODUCTION_BASE_URL="https://replace-with-container-app-origin"
export AUTH_APP_NAME="invoice-review-outlook-web"
./services/azure/provision-microsoft-auth.sh
```

The script creates or updates a `PersonalMicrosoftAccount` confidential web registration with:

- authority `https://login.microsoftonline.com/consumers`;
- public-client flow disabled;
- callbacks at `http://localhost:8000/api/auth/microsoft/callback` and the exact production origin;
- no `Mail.Read` or `Mail.ReadWrite` permission.

Copy its Application client ID. Create the one-year backend credential using the command printed by
the script. For local development, copy the Client ID, secret, and the other Microsoft values from
`backend/.env.example` into `backend/.env`. Keep the returned secret only in the current shell until
deployment writes it to Key Vault; never put it in source control or command output captured by CI.

## Legacy review checkpoint

The first owned-review schema cannot infer which Microsoft user owns old rows. Before the first
authenticated deployment, use the existing application to delete fictional reviews or take a
recoverable backup of the Azure Files database/uploads and then clear them explicitly. Startup fails
with guidance if it finds any legacy review row without `owner_user_id`; it never assigns one
automatically.

For local data, stop the backend and make the reset recoverable by moving both artifacts under the
already ignored data directory:

```bash
LEGACY_BACKUP_DIRECTORY="backend/data/legacy-before-microsoft-login-$(date -u +%Y%m%d%H%M%S)"
mkdir -p "$LEGACY_BACKUP_DIRECTORY"
mv backend/data/invoice-review.sqlite3 "$LEGACY_BACKUP_DIRECTORY/"
if [[ -d backend/data/uploads ]]; then
  mv backend/data/uploads "$LEGACY_BACKUP_DIRECTORY/"
fi
printf 'Legacy demo data moved to %s\n' "$LEGACY_BACKUP_DIRECTORY"
```

For the deployed Azure Files share, take a share snapshot before deleting the fictional reviews.
The current local Homebrew Azure CLI has a broken Azure Storage XML/`pyexpat` path, so run these
data-plane commands in Azure Cloud Shell. Close every application browser tab first and do not make
any review changes until the snapshot is visible:

```bash
RESOURCE_GROUP=rg-invoice-review
FOUNDATION_DEPLOYMENT=invoice-review-foundation
STORAGE_ACCOUNT_NAME="$(az deployment group show \
  --name "$FOUNDATION_DEPLOYMENT" \
  --resource-group "$RESOURCE_GROUP" \
  --query properties.outputs.storageAccountName.value \
  --output tsv)"
DATA_SHARE_NAME="$(az deployment group show \
  --name "$FOUNDATION_DEPLOYMENT" \
  --resource-group "$RESOURCE_GROUP" \
  --query properties.outputs.dataShareName.value \
  --output tsv)"

SNAPSHOT_TIME="$(az storage share snapshot \
  --account-name "$STORAGE_ACCOUNT_NAME" \
  --name "$DATA_SHARE_NAME" \
  --query snapshot \
  --output tsv)"
az storage share list \
  --account-name "$STORAGE_ACCOUNT_NAME" \
  --include-snapshots \
  --query "[?name=='$DATA_SHARE_NAME'].{name:name,snapshot:snapshot}" \
  --output table
printf 'Migration snapshot: %s\n' "$SNAPSHOT_TIME"
```

Record the snapshot timestamp and verify that its database and uploads are browsable. Then use the
old shared-password UI to delete every fictional review so its normal service removes both the rows
and source files. Confirm zero rows/files before deployment and export
`LEGACY_DATA_RESET_CONFIRMED=true`. The deployment script never deletes or relabels old rows.

The production migration used snapshot `2026-08-07T00:00:50.0000000Z`. It contains the pre-migration
SQLite database and all five legacy uploads. All five fictional reviews were then deleted through
the old UI; container-side inspection returned `integrity=ok`, zero review rows, and zero upload
files before the owned-schema revision started.

## Deploy

Set the application inputs, load the existing Azure provider values, and provide the Microsoft
registration values:

```bash
export LOCATION=northeurope
export RESOURCE_GROUP=rg-invoice-review
export APP_NAME=invoice-review

set -a
source backend/.env
set +a

export MICROSOFT_CLIENT_ID="replace-with-application-client-id"
export MICROSOFT_CLIENT_SECRET_EXPIRES_AT="replace-with-credential-expiry-in-UTC"
export LEGACY_DATA_RESET_CONFIRMED=true
read -r -s "MICROSOFT_CLIENT_SECRET?Microsoft client secret: "
export MICROSOFT_CLIENT_SECRET
echo

./services/azure/deploy.sh
unset MICROSOFT_CLIENT_SECRET
```

Quote `.env` values that contain spaces, including
`MICROSOFT_LOGIN_SCOPES="User.Read Mail.Send"`, before sourcing the file from a shell.

The deploy script:

1. validates the subscription, fixed resource group, app name, exact Entra audience, callbacks,
   permissions, active credential metadata, and clean Git worktree;
2. deploys/reuses ACR, Azure Files, Log Analytics, the Container Apps environment, managed identity,
   and Key Vault;
3. refuses an auth-boundary upgrade until the legacy-data reset is explicitly confirmed;
4. writes secrets with owner-only temporary files, applies the Entra credential expiry to the Key
   Vault secret version, and removes temporary files before the image build;
5. generates a Fernet-compatible Microsoft token-encryption key only when one does not exist;
6. builds an immutable Git-SHA image remotely, deploys it by digest, waits for the exact new
   revision to become healthy, and confirms the IP-restriction and email-allowlist settings are
   absent.

On the first upgrade from the password runtime, the deployment automatically keeps the two legacy
Container App secret definitions available to the still-active old revision. The new revision does
not receive either password environment variable. Once a Microsoft-login revision is active, the
next deployment stops preserving those obsolete Container App references; their Key Vault values
remain untouched for deliberate later retirement.

The production redirect and frontend base URL are derived from the Container App origin and passed
as ordinary runtime configuration.

## Verify before deployment

```bash
cd backend
uv sync --locked
uv run --locked --no-sync ruff check app ../playground ../services

cd ../frontend
pnpm install --frozen-lockfile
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

After deployment, test from two independent public networks and with two personal Microsoft
accounts:

- `/health` succeeds without login, and `/` shows Microsoft login.
- An unauthenticated `/api/reviews` call returns `401` JSON.
- Each account can sign in and sees only its own reviews and source documents.
- A newly introduced personal Microsoft account receives an isolated empty workspace.
- Logout revokes the session; a restart retains valid sessions and encrypted token caches.
- Consent lists `User.Read` and `Mail.Send` only, and the application exposes no send action.

## Recorded public production result — 2026-08-07

- Commit `c983349` passed the locked backend/frontend installs, Ruff, TypeScript, ESLint, production
  frontend build, both Bicep builds, both shell syntax checks, and `git diff --check`.
- Revision `invoice-review--r20260807141256` is healthy at 100% traffic on immutable image digest
  `sha256:e1053b404b6b17cfbf796cfb89239866601207797072b471c0776a33cf767ada`, with one
  Uvicorn worker and one Container App replica.
- The live template reports an empty `ipSecurityRestrictions` array and contains no
  `MICROSOFT_ALLOWED_EMAILS` environment variable. All review/file authorization remains
  owner-scoped after login.
- `/health` and the login shell return `200`, while `/api/session` returns `401` without an
  application session. A separate ACR task (`cg6`) reached `/health` successfully from outside the
  former operator network.
- The hosted personal-account flow completed through Microsoft, opened the authenticated workspace,
  and logout revoked the application session and returned the browser to the signed-out gate.
- The Entra registration remains `PersonalMicrosoftAccount`, so the open admission policy covers
  personal Microsoft accounts rather than organization-managed work or school accounts. Delegated
  consent remains limited to `User.Read` and `Mail.Send`.

## Recorded restricted production result — 2026-08-07

- Commit `3658342` passed the locked backend/frontend installs, Ruff, TypeScript, ESLint, production
  frontend build, both Bicep builds, both shell syntax checks, and `git diff --check`.
- Entra preflight confirmed personal accounts only, public-client flow disabled, the exact localhost
  and production callbacks, and delegated `User.Read` plus `Mail.Send` only. The backend credential
  and matching Key Vault secret version expire at `2027-08-04T19:07:53Z`.
- The first Microsoft revision, `invoice-review--r20260807000504`, activated the owned schema after
  the recorded snapshot/reset. The cleanup revision, `invoice-review--r20260807101030`, reused the
  same immutable digest and removed the transitional password secret references.
- The final Container App has one active healthy revision, one worker/replica, the exact existing
  network restriction, Microsoft-only auth environment variables, and four current secret
  references. The obsolete password values remain untouched in Key Vault for manual retirement.
- `/health` and the React login shell return `200`; unauthenticated session/review APIs return `401`;
  `/docs` and `/openapi.json` return `404`. Correct-origin CORS succeeds and a different origin is
  rejected. Missing and modified callbacks return a fixed safe auth marker.
- The production database reports schema version 1 and `integrity=ok`. Hosted sign-in created two
  stable users with two Fernet-encrypted Microsoft caches; application/CSRF identifiers remain
  64-character hashes, and those records survived the cleanup revision.
- Hosted Microsoft sign-in was confirmed by the operator. Cross-account review/file isolation with
  created hosted reviews, the unlisted-account denial, logout/CSRF behavior, browser-session survival
  across restart, and live allowlist removal/restoration are still explicit pending drills.

## Rotation and rollback

Create a replacement Entra credential before the old one expires, export the replacement as
`MICROSOFT_CLIENT_SECRET`, and redeploy. After the new revision passes login, remove the old Entra
credential.

The generated Fernet key is stable. Rotating it invalidates stored MSAL caches and in-flight login
transactions, so users must reconnect:

```bash
export ROTATE_TOKEN_ENCRYPTION_KEY=true
./services/azure/deploy.sh
unset ROTATE_TOKEN_ENCRYPTION_KEY
```

Rollback between Microsoft-login-compatible revisions reuses a known ACR tag while still refreshing
the current Key Vault/configuration values:

```bash
export IMAGE_TAG_OVERRIDE="replace-with-known-good-git-sha-tag"
./services/azure/deploy.sh
unset IMAGE_TAG_OVERRIDE
```

Do not use `IMAGE_TAG_OVERRIDE` to put the pre-ownership shared-password image on the owned schema.
Before the new revision becomes ready, single-revision mode keeps the old runtime serving traffic.
After the ownership migration, either fix forward with another Microsoft-compatible image or stop
writes, restore the recorded Azure Files snapshot, and restore the old image plus its legacy
configuration. Snapshot restoration discards data created after that checkpoint and therefore
requires an explicit recovery decision.

The obsolete `invoice-review-password` and `invoice-review-session-secret` Key Vault values are not
referenced by the application and are intentionally not deleted by automation. Retire them manually
only after the Microsoft-login deployment has been verified.

## Boundaries and cleanup

- Keep one replica while SQLite is on Azure Files; never scale this shape out.
- Public access can create Azure provider usage and stored demo data. Monitor costs/log volume and
  retain the 4 MB upload limit, authentication, CSRF, owner scoping, and explicit deletion controls.
- Do not commit `.env`, Microsoft/Azure secrets, databases, uploads, tokens, or real mailbox data.
- Do not delete the shared resource group as application cleanup. Resolve and remove only explicitly
  reviewed application-hosting resources; Key Vault soft delete retains names for seven days.
