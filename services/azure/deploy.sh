#!/usr/bin/env bash

set -euo pipefail
set +x

SCRIPT_DIRECTORY="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPOSITORY_ROOT="$(cd "$SCRIPT_DIRECTORY/../.." && pwd)"
FOUNDATION_DEPLOYMENT="invoice-review-foundation"
APPLICATION_DEPLOYMENT="invoice-review-application"
IMAGE_REPOSITORY="invoice-review"
RESOURCE_GROUP="${RESOURCE_GROUP:-rg-invoice-review}"
LOCATION="${LOCATION:-northeurope}"
ROTATE_TOKEN_ENCRYPTION_KEY="${ROTATE_TOKEN_ENCRYPTION_KEY:-false}"
IMAGE_TAG_OVERRIDE="${IMAGE_TAG_OVERRIDE:-}"

fail() {
  printf 'Deployment error: %s\n' "$1" >&2
  exit 1
}

require_command() {
  command -v "$1" >/dev/null 2>&1 || fail "Required command '$1' is not installed."
}

require_variable() {
  local variable_name="$1"
  [[ -n "${!variable_name:-}" ]] || fail "Set $variable_name before running this script."
}

require_command az
require_command git
require_command openssl
require_command python3

require_variable APP_NAME
require_variable ALLOWED_IPV4_CIDR
require_variable AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT
require_variable AZURE_DOCUMENT_INTELLIGENCE_KEY
require_variable AZURE_OPENAI_ENDPOINT
require_variable AZURE_OPENAI_DEPLOYMENT
require_variable AZURE_OPENAI_API_KEY
require_variable MICROSOFT_CLIENT_ID
require_variable MICROSOFT_CLIENT_SECRET
require_variable MICROSOFT_ALLOWED_EMAILS

if [[ "$RESOURCE_GROUP" != "rg-invoice-review" ]]; then
  fail "This project deploys only into the existing rg-invoice-review resource group."
fi

if (( ${#APP_NAME} < 2 || ${#APP_NAME} > 31 )) \
  || [[ ! "$APP_NAME" =~ ^[a-z][a-z0-9-]*[a-z0-9]$ ]] \
  || [[ "$APP_NAME" == *--* ]]; then
  fail "APP_NAME must be 2-31 lowercase letters, numbers, or single hyphens and start with a letter."
fi

if [[ "$ROTATE_TOKEN_ENCRYPTION_KEY" != "true" \
  && "$ROTATE_TOKEN_ENCRYPTION_KEY" != "false" ]]; then
  fail "ROTATE_TOKEN_ENCRYPTION_KEY must be either 'true' or 'false'."
fi

if [[ ! "$MICROSOFT_CLIENT_ID" =~ ^[0-9a-fA-F-]{36}$ ]]; then
  fail "MICROSOFT_CLIENT_ID must be the Entra Application client UUID."
fi

if [[ "$MICROSOFT_ALLOWED_EMAILS" == *"*"* ]] \
  || [[ "$MICROSOFT_ALLOWED_EMAILS" != *"@"* ]]; then
  fail "MICROSOFT_ALLOWED_EMAILS must contain exact comma-separated email addresses."
fi

if [[ -n "$IMAGE_TAG_OVERRIDE" && ! "$IMAGE_TAG_OVERRIDE" =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$ ]]; then
  fail "IMAGE_TAG_OVERRIDE is not a valid container image tag."
fi

NORMALIZED_IPV4_CIDR="$(python3 - "$ALLOWED_IPV4_CIDR" 2>/dev/null <<'PY'
import ipaddress
import sys

network = ipaddress.ip_network(sys.argv[1], strict=False)
if network.version != 4:
    raise ValueError("Only IPv4 CIDRs are supported by this deployment.")
print(network.with_prefixlen)
PY
)" || fail "ALLOWED_IPV4_CIDR must be a valid IPv4 CIDR."
ALLOWED_IPV4_CIDR="$NORMALIZED_IPV4_CIDR"

az account show --output none >/dev/null 2>&1 || fail "Sign in with 'az login' first."

CURRENT_SUBSCRIPTION_ID="$(az account show --query id --output tsv)"
if [[ -n "${SUBSCRIPTION_ID:-}" && "$SUBSCRIPTION_ID" != "$CURRENT_SUBSCRIPTION_ID" ]]; then
  fail "The active Azure subscription does not match SUBSCRIPTION_ID. Run 'az account set' first."
fi

if [[ "$(az group exists --name "$RESOURCE_GROUP")" != "true" ]]; then
  fail "The existing resource group $RESOURCE_GROUP was not found; the script will not create it."
fi

if [[ -z "${DEPLOYER_OBJECT_ID:-}" ]]; then
  DEPLOYER_OBJECT_ID="$(az ad signed-in-user show --query id --output tsv 2>/dev/null || true)"
fi
[[ -n "$DEPLOYER_OBJECT_ID" ]] || fail \
  "Set DEPLOYER_OBJECT_ID when deploying as a service principal or non-user identity."

if [[ -n "$(git -C "$REPOSITORY_ROOT" status --porcelain)" ]]; then
  fail "Commit or remove repository changes before deployment so the image tag is reproducible."
fi

GIT_SHA="$(git -C "$REPOSITORY_ROOT" rev-parse --short=12 HEAD)"
REVISION_SUFFIX="r$(date -u +%Y%m%d%H%M%S)"

if ! az bicep version >/dev/null 2>&1; then
  printf 'Installing the Azure CLI Bicep component...\n'
  az bicep install --only-show-errors
fi

for provider_namespace in \
  Microsoft.App \
  Microsoft.ContainerRegistry \
  Microsoft.KeyVault \
  Microsoft.ManagedIdentity \
  Microsoft.OperationalInsights \
  Microsoft.Storage; do
  printf 'Registering %s...\n' "$provider_namespace"
  az provider register \
    --namespace "$provider_namespace" \
    --wait \
    --only-show-errors \
    --output none
done

printf 'Using existing resource group %s.\n' "$RESOURCE_GROUP"
printf 'Deploying application foundation resources...\n'
az deployment group create \
  --name "$FOUNDATION_DEPLOYMENT" \
  --resource-group "$RESOURCE_GROUP" \
  --template-file "$SCRIPT_DIRECTORY/foundation.bicep" \
  --parameters \
    appName="$APP_NAME" \
    deployerPrincipalId="$DEPLOYER_OBJECT_ID" \
    location="$LOCATION" \
  --only-show-errors \
  --output none

deployment_output() {
  az deployment group show \
    --name "$FOUNDATION_DEPLOYMENT" \
    --resource-group "$RESOURCE_GROUP" \
    --query "properties.outputs.$1.value" \
    --output tsv
}

REGISTRY_NAME="$(deployment_output registryName)"
REGISTRY_LOGIN_SERVER="$(deployment_output registryLoginServer)"
ENVIRONMENT_NAME="$(deployment_output environmentName)"
ENVIRONMENT_DEFAULT_DOMAIN="$(deployment_output environmentDefaultDomain)"
ENVIRONMENT_STORAGE_NAME="$(deployment_output environmentStorageName)"
IDENTITY_NAME="$(deployment_output identityName)"
KEY_VAULT_NAME="$(deployment_output keyVaultName)"
KEY_VAULT_URI="$(deployment_output keyVaultUri)"
APP_URL="https://${APP_NAME}.${ENVIRONMENT_DEFAULT_DOMAIN}"

printf 'Waiting for Key Vault role assignment propagation...\n'
key_vault_ready=false
for attempt in $(seq 1 12); do
  if az keyvault secret list \
    --vault-name "$KEY_VAULT_NAME" \
    --maxresults 1 \
    --only-show-errors \
    --output none >/dev/null 2>&1; then
    key_vault_ready=true
    break
  fi
  sleep 5
done
[[ "$key_vault_ready" == "true" ]] || fail \
  "Key Vault access did not propagate. Wait a few minutes and rerun the deployment."

umask 077
SECRET_DIRECTORY="$(mktemp -d "${TMPDIR:-/tmp}/invoice-review-deploy.XXXXXX")"
cleanup() {
  rm -rf -- "$SECRET_DIRECTORY"
}
trap cleanup EXIT

set_key_vault_secret() {
  local secret_name="$1"
  local secret_value="$2"
  local secret_file="$SECRET_DIRECTORY/$secret_name"
  printf '%s' "$secret_value" >"$secret_file"
  az keyvault secret set \
    --vault-name "$KEY_VAULT_NAME" \
    --name "$secret_name" \
    --file "$secret_file" \
    --content-type text/plain \
    --only-show-errors \
    --output none
}

printf 'Writing application secrets to Key Vault...\n'
set_key_vault_secret document-intelligence-key "$AZURE_DOCUMENT_INTELLIGENCE_KEY"
set_key_vault_secret azure-openai-api-key "$AZURE_OPENAI_API_KEY"
set_key_vault_secret microsoft-client-secret "$MICROSOFT_CLIENT_SECRET"

if [[ "$ROTATE_TOKEN_ENCRYPTION_KEY" == "true" ]] \
  || ! az keyvault secret show \
    --vault-name "$KEY_VAULT_NAME" \
    --name microsoft-token-encryption-key \
    --only-show-errors \
    --output none >/dev/null 2>&1; then
  TOKEN_ENCRYPTION_KEY="$(openssl rand -base64 32 | tr '+/' '-_')"
  set_key_vault_secret microsoft-token-encryption-key "$TOKEN_ENCRYPTION_KEY"
  unset TOKEN_ENCRYPTION_KEY
fi

cleanup
trap - EXIT
unset AZURE_DOCUMENT_INTELLIGENCE_KEY AZURE_OPENAI_API_KEY MICROSOFT_CLIENT_SECRET

IMAGE_TAG="${IMAGE_TAG_OVERRIDE:-$GIT_SHA}"
IMAGE_NAME="$IMAGE_REPOSITORY:$IMAGE_TAG"

if az acr repository show \
  --name "$REGISTRY_NAME" \
  --image "$IMAGE_NAME" \
  --query digest \
  --output tsv >/dev/null 2>&1; then
  printf 'Reusing existing image %s.\n' "$IMAGE_NAME"
elif [[ -n "$IMAGE_TAG_OVERRIDE" ]]; then
  fail "Rollback image $IMAGE_NAME does not exist in $REGISTRY_NAME."
else
  printf 'Building %s remotely in Azure Container Registry...\n' "$IMAGE_NAME"
  az acr build \
    --registry "$REGISTRY_NAME" \
    --image "$IMAGE_NAME" \
    --file services/Dockerfile \
    --platform linux/amd64 \
    --build-arg "VITE_API_BASE_URL=$APP_URL" \
    "$REPOSITORY_ROOT"
fi

IMAGE_DIGEST="$(az acr repository show \
  --name "$REGISTRY_NAME" \
  --image "$IMAGE_NAME" \
  --query digest \
  --output tsv)"
IMAGE_REFERENCE="$REGISTRY_LOGIN_SERVER/$IMAGE_REPOSITORY@$IMAGE_DIGEST"

printf 'Deploying protected Container App revision %s...\n' "$REVISION_SUFFIX"
az deployment group create \
  --name "$APPLICATION_DEPLOYMENT" \
  --resource-group "$RESOURCE_GROUP" \
  --template-file "$SCRIPT_DIRECTORY/application.bicep" \
  --parameters \
    allowedIPv4Cidr="$ALLOWED_IPV4_CIDR" \
    appName="$APP_NAME" \
    azureOpenAIDeployment="$AZURE_OPENAI_DEPLOYMENT" \
    azureOpenAIEndpoint="$AZURE_OPENAI_ENDPOINT" \
    documentIntelligenceEndpoint="$AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT" \
    environmentName="$ENVIRONMENT_NAME" \
    environmentStorageName="$ENVIRONMENT_STORAGE_NAME" \
    identityName="$IDENTITY_NAME" \
    imageReference="$IMAGE_REFERENCE" \
    keyVaultUri="$KEY_VAULT_URI" \
    location="$LOCATION" \
    microsoftAllowedEmails="$MICROSOFT_ALLOWED_EMAILS" \
    microsoftAuthority="https://login.microsoftonline.com/consumers" \
    microsoftClientId="$MICROSOFT_CLIENT_ID" \
    microsoftRedirectUri="$APP_URL/api/auth/microsoft/callback" \
    frontendBaseUrl="$APP_URL" \
    registryName="$REGISTRY_NAME" \
    revisionSuffix="$REVISION_SUFFIX" \
  --only-show-errors \
  --output none

application_deployment_output() {
  az deployment group show \
    --name "$APPLICATION_DEPLOYMENT" \
    --resource-group "$RESOURCE_GROUP" \
    --query "properties.outputs.$1.value" \
    --output tsv
}

DEPLOYED_FQDN="$(application_deployment_output fqdn)"
ACTIVE_REVISION="$(application_deployment_output latestRevisionName)"

printf 'Waiting for revision %s to become healthy...\n' "$ACTIVE_REVISION"
revision_ready=false
for attempt in $(seq 1 60); do
  RUNNING_STATE="$(az containerapp revision show \
    --name "$APP_NAME" \
    --resource-group "$RESOURCE_GROUP" \
    --revision "$ACTIVE_REVISION" \
    --query properties.runningState \
    --output tsv)"
  HEALTH_STATE="$(az containerapp revision show \
    --name "$APP_NAME" \
    --resource-group "$RESOURCE_GROUP" \
    --revision "$ACTIVE_REVISION" \
    --query properties.healthState \
    --output tsv)"

  if [[ "$RUNNING_STATE" == "RunningAtMaxScale" && "$HEALTH_STATE" == "Healthy" ]]; then
    revision_ready=true
    break
  fi
  if (( attempt % 6 == 0 )); then
    printf 'Revision is still starting (running=%s, health=%s)...\n' \
      "$RUNNING_STATE" "$HEALTH_STATE"
  fi
  sleep 5
done
[[ "$revision_ready" == "true" ]] || fail \
  "Revision $ACTIVE_REVISION did not become healthy within five minutes. Inspect its console logs."

printf '\nDeployment complete.\n'
printf 'URL:      https://%s\n' "$DEPLOYED_FQDN"
printf 'Revision: %s\n' "$ACTIVE_REVISION"
printf 'Image:    %s\n' "$IMAGE_REFERENCE"
printf 'Allowed:  %s\n' "$ALLOWED_IPV4_CIDR"
printf '\nStream logs with:\n'
printf 'az containerapp logs show --name %q --resource-group %q --type console --follow\n' \
  "$APP_NAME" "$RESOURCE_GROUP"
