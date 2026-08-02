# Azure deployment runbook

This deployment runs the React frontend and FastAPI backend in one Azure Container Apps
container. Azure rejects every source IP outside one required IPv4 CIDR, and the application then
requires a shared password. Only `GET /health` bypasses the password so Container Apps can probe the
process; the Azure IP restriction still protects that endpoint from other networks.

This is a low-concurrency teaching deployment. It is not a production identity or data-storage
design. In particular, SQLite remains on an SMB Azure Files mount and the app must stay at one
Uvicorn worker and one configured replica.

## Existing project boundary

The deployment is intentionally scoped to the existing `rg-invoice-review` resource group. That
group already contains `di-invoice-review` and the Azure AI/OpenAI resource. The script verifies the
group exists and refuses to create a resource group or deploy into a differently named group.

Within `rg-invoice-review`, the Bicep files add only the application-hosting resources:

- Azure Container Registry Basic with its admin account disabled
- StorageV2 Standard LRS, a 5-GB SMB share, and seven-day share soft delete
- Log Analytics with 30-day retention and a Container Apps consumption environment
- Key Vault with Azure RBAC and seven-day soft delete
- A user-assigned identity with `AcrPull` and `Key Vault Secrets User`
- One externally addressed Container App with HTTPS-only ingress and one mandatory allow rule

The Container App has one container, one Uvicorn worker, `1 vCPU / 2 GiB`, one active revision,
`minReplicas=1`, `maxReplicas=1`, startup/readiness/liveness probes, and the file share mounted at
`/app/backend/data`. The SMB mount uses `nobrl` because this single-client SQLite test deployment
cannot rely on Azure Files byte-range locks; never scale it out. The generated hostname is public
DNS, but requests outside the configured CIDR are rejected at ingress before reaching the password
page.

The deployment reuses the Azure OpenAI and Document Intelligence endpoints and deployments already
configured in `backend/.env`. It does not create or modify either AI resource, create model
deployments, or consume either provider during infrastructure deployment.

## Prerequisites

- Azure CLI with an authenticated subscription
- Permission to create resources and role assignments inside the existing `rg-invoice-review`.
  `Owner`, or `Contributor` plus `User Access Administrator`, is sufficient.
- `git`, `openssl`, and Python 3 available locally
- A committed, clean working tree; image tags are based on the current Git commit
- A trusted public IPv4 CIDR. Use `/32` for exactly one public address, for example
  `203.0.113.4/32`. Obtain the real value from your network administrator or trusted network
  tooling; do not deploy the documentation example.
- Existing provider values in the ignored `backend/.env`

The script installs the Azure CLI Bicep component when it is missing. A local Docker daemon is not
needed because `az acr build` performs the Linux/AMD64 build in Azure.

## First deployment

Run these commands from the repository root. The password prompt shown is for zsh, the default
macOS shell. Choose at least 16 characters.

```bash
az login
export SUBSCRIPTION_ID="replace-with-subscription-id"
az account set --subscription "$SUBSCRIPTION_ID"
az extension add --name containerapp --upgrade

export LOCATION=northeurope
export RESOURCE_GROUP=rg-invoice-review
export APP_NAME=invoice-review
export ALLOWED_IPV4_CIDR="replace-with-your-public-ip/32"

set -a
source backend/.env
set +a

read -r -s "INVOICE_REVIEW_PASSWORD?Application password: "
export INVOICE_REVIEW_PASSWORD
echo

./services/azure/deploy.sh
unset INVOICE_REVIEW_PASSWORD
```

`backend/.env` is sourced only in your current trusted shell and is never sent as an image-build
input. The script writes the two provider keys and application password to temporary mode-`0700`
storage, sends them to Key Vault using file input, and removes the temporary directory before the
image build. It never prints a secret. The session-signing secret is generated once with OpenSSL.

The first deployment can take several minutes while Azure registers providers, provisions the
Container Apps environment, propagates role assignments, and remotely builds the image. The script
then waits up to five minutes for the exact new revision to report `RunningAtMaxScale` and `Healthy`.
Only then does it print the protected URL, active revision, immutable image digest, and log command.

If `az ad signed-in-user show` is unavailable because the caller is a service principal, export the
principal's object ID before running the script:

```bash
export DEPLOYER_OBJECT_ID="00000000-0000-0000-0000-000000000000"
```

## Verify the boundary

From the allowlisted network, first check process health and then open the printed HTTPS URL:

```bash
APP_FQDN="$(az containerapp show \
  --name "$APP_NAME" \
  --resource-group "$RESOURCE_GROUP" \
  --query properties.configuration.ingress.fqdn \
  --output tsv)"

curl --fail --show-error "https://$APP_FQDN/health"
curl --head "https://$APP_FQDN/"
```

The health request returns `{"status":"ok"}`. The root request redirects to `/login`. An API
request without a valid signed cookie returns `401`. Entering the shared password creates an
eight-hour `Secure`, `HttpOnly`, `SameSite=Strict` cookie. `POST /logout`, password rotation, session
secret rotation, and expiry invalidate access.

Repeat the health request from a connection outside the allowlist. Azure ingress must reject it;
the request must not reach `/health` or `/login`.

Inspect the deployed controls:

```bash
az containerapp show \
  --name "$APP_NAME" \
  --resource-group "$RESOURCE_GROUP" \
  --query '{containers:properties.template.containers[].name,min:properties.template.scale.minReplicas,max:properties.template.scale.maxReplicas,restrictions:properties.configuration.ingress.ipSecurityRestrictions,volumes:properties.template.volumes}'

az containerapp revision list \
  --name "$APP_NAME" \
  --resource-group "$RESOURCE_GROUP" \
  --query '[].{name:name,active:properties.active,replicas:properties.replicas,image:properties.template.containers[0].image}' \
  --output table
```

Use only files under `samples/generated/` for the browser walkthrough. Upload without processing,
restart the active revision, and verify the review and document remain in history before testing the
paid processing flow.

## Logs

Application and Uvicorn logs go to standard output and Log Analytics. Stream them with:

```bash
az containerapp logs show \
  --name "$APP_NAME" \
  --resource-group "$RESOURCE_GROUP" \
  --type console \
  --follow
```

The safe provider error stored by the application remains visible to the reviewer; the underlying
exception is available only in these container logs.

## Deploy an application change

Commit the verified change and rerun the first-deployment command sequence with the same existing
resource group, app name, CIDR, provider values, and password. Foundation deployment is incremental. If ACR
already contains the current Git-SHA tag, the script reuses it; otherwise it performs a new remote
build. Every run creates a fresh single active revision so current Key Vault values are loaded
immediately.

Changing `APP_NAME` creates a separate set of application-hosting resources in the same project
group. Changing `LOCATION` after the first successful foundation deployment is unsupported; the
script will never create a replacement resource group.

## Change the allowed network

Set the replacement CIDR and rerun the deployment. There is deliberately no public-open switch.

```bash
export ALLOWED_IPV4_CIDR="replace-with-new-public-ip/32"
read -r -s "INVOICE_REVIEW_PASSWORD?Application password: "
export INVOICE_REVIEW_PASSWORD
echo
./services/azure/deploy.sh
unset INVOICE_REVIEW_PASSWORD
```

Run this from the old network or another authorized Azure CLI environment. After the revision is
ready, only the new CIDR can reach the app.

## Rotate authentication

Supplying a different `INVOICE_REVIEW_PASSWORD` rotates the password. Existing cookies fail because
the cookie-signing key is derived from both the password and the stable session secret.

To invalidate every session independently of the password, rotate the generated session secret:

```bash
export ROTATE_SESSION_SECRET=true
./services/azure/deploy.sh
unset ROTATE_SESSION_SECRET
```

The command still requires the application password and provider environment values because the
deployment script validates and refreshes all application secrets together.

## Roll back

List immutable Git-SHA tags and choose a known-good one:

```bash
az acr repository show-tags \
  --name "$(az deployment group show \
    --name invoice-review-foundation \
    --resource-group "$RESOURCE_GROUP" \
    --query properties.outputs.registryName.value \
    --output tsv)" \
  --repository invoice-review \
  --orderby time_desc \
  --output table
```

Deploy the existing tag without rebuilding current source:

```bash
export IMAGE_TAG_OVERRIDE="replace-with-previous-git-sha"
./services/azure/deploy.sh
unset IMAGE_TAG_OVERRIDE
```

The script fails rather than building when the override tag does not exist.

## Cleanup

Never delete `rg-invoice-review` as an application cleanup step: it is shared with the existing
Document Intelligence and Azure AI/OpenAI resources. Application cleanup is intentionally not
automated because it destroys ACR images, logs, the SQLite database, and uploaded documents. Resolve
the exact resource IDs created by the two deployment records and delete only those resources after
reviewing the list. Key Vault soft delete retains its name for seven days.
