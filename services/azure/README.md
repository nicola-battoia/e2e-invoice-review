# Azure Container Apps deployment

This deployment serves the compiled React login shell and protected FastAPI API from one Container
App. Azure ingress remains restricted to one IPv4 CIDR, and backend-owned Microsoft login admits
only exact configured personal-account email addresses.

**Status (2026-08-04):** local Microsoft login, owner-scoped reviews, and the confidential Entra
registration workflow are verified. The next operator step is redeploying the Microsoft-login
revision to the existing Container App and repeating the hosted verification checklist below.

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

For the deployed Azure Files share, take a share snapshot in Azure before deleting the fictional
reviews through the old UI or moving its database/uploads. Record the snapshot time and verify it is
visible before deploying this schema. Do not let the deployment script delete or relabel old rows.

## Deploy

Set the application/network inputs, load the existing Azure provider values, and provide the
Microsoft registration values:

```bash
export LOCATION=northeurope
export RESOURCE_GROUP=rg-invoice-review
export APP_NAME=invoice-review
export ALLOWED_IPV4_CIDR="replace-with-your-public-ip/32"

set -a
source backend/.env
set +a

export MICROSOFT_CLIENT_ID="replace-with-application-client-id"
export MICROSOFT_ALLOWED_EMAILS="reviewer1@example.com,reviewer2@example.com"
read -r -s "MICROSOFT_CLIENT_SECRET?Microsoft client secret: "
export MICROSOFT_CLIENT_SECRET
echo

./services/azure/deploy.sh
unset MICROSOFT_CLIENT_SECRET
```

The deploy script:

1. validates the subscription, fixed resource group, app name, IPv4 CIDR, Microsoft ID, allowlist,
   provider values, and clean Git worktree;
2. deploys/reuses ACR, Azure Files, Log Analytics, the Container Apps environment, managed identity,
   and Key Vault;
3. writes secrets with owner-only temporary files and removes those files before the image build;
4. generates a Fernet-compatible Microsoft token-encryption key only when one does not exist;
5. builds an immutable Git-SHA image remotely, deploys it by digest, and waits for the exact new
   revision to become healthy.

The production redirect and frontend base URL are derived from the Container App origin and passed
as ordinary runtime configuration. The allowlist is configuration rather than a secret and remains
visible to authorized Azure operators.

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

After deployment, test from the allowed network with two listed accounts and one unlisted account:

- `/health` succeeds without login, and `/` shows Microsoft login.
- An unauthenticated `/api/reviews` call returns `401` JSON.
- Each allowed account sees only its own reviews and source documents.
- The unlisted account is denied after Microsoft authentication and receives no application
  session.
- Logout revokes the session; a restart retains valid sessions and encrypted token caches.
- Removing one address from `MICROSOFT_ALLOWED_EMAILS` and deploying a new revision blocks that
  account's existing API access.
- Consent lists `User.Read` and `Mail.Send` only, and the application exposes no send action.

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

Rollback reuses a known ACR tag while still refreshing the current Key Vault/configuration values:

```bash
export IMAGE_TAG_OVERRIDE="replace-with-known-good-git-sha-tag"
./services/azure/deploy.sh
unset IMAGE_TAG_OVERRIDE
```

The obsolete `invoice-review-password` and `invoice-review-session-secret` Key Vault values are not
referenced by the application and are intentionally not deleted by automation. Retire them manually
only after the Microsoft-login deployment has been verified.

## Boundaries and cleanup

- Keep one replica while SQLite is on Azure Files; never scale this shape out.
- Keep the current IP restriction as defense in depth, not as identity.
- Do not commit `.env`, Microsoft/Azure secrets, databases, uploads, tokens, or real mailbox data.
- Do not delete the shared resource group as application cleanup. Resolve and remove only explicitly
  reviewed application-hosting resources; Key Vault soft delete retains names for seven days.
