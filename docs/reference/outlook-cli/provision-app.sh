#!/usr/bin/env bash

set -euo pipefail

APP_NAME="${APP_NAME:-msgraph-outlook-inbox-python}"
SIGN_IN_AUDIENCE="${SIGN_IN_AUDIENCE:-AzureADMyOrg}"

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
PERMISSIONS_FILE="${SCRIPT_DIR}/graph-delegated-permissions.json"
CONFIG_FILE="${PROJECT_DIR}/config.dev.cfg"

if ! command -v az >/dev/null 2>&1; then
  echo "Azure CLI (az) is required." >&2
  exit 1
fi

az account show --only-show-errors --output none

TENANT_ID="$(az account show --query tenantId --output tsv --only-show-errors)"
MATCH_COUNT="$(az ad app list --display-name "${APP_NAME}" --query 'length(@)' --output tsv --only-show-errors)"

if [[ "${MATCH_COUNT}" -gt 1 ]]; then
  echo "More than one app registration is named '${APP_NAME}'. Rename duplicates or set APP_NAME." >&2
  exit 1
fi

if [[ "${MATCH_COUNT}" -eq 0 ]]; then
  echo "Creating Microsoft Entra app registration '${APP_NAME}'..."
  APP_ID="$(az ad app create \
    --display-name "${APP_NAME}" \
    --sign-in-audience "${SIGN_IN_AUDIENCE}" \
    --is-fallback-public-client true \
    --required-resource-accesses "@${PERMISSIONS_FILE}" \
    --query appId \
    --output tsv \
    --only-show-errors)"
else
  APP_ID="$(az ad app list \
    --display-name "${APP_NAME}" \
    --query '[0].appId' \
    --output tsv \
    --only-show-errors)"
  echo "Updating existing app registration '${APP_NAME}' (${APP_ID})..."
  az ad app update \
    --id "${APP_ID}" \
    --sign-in-audience "${SIGN_IN_AUDIENCE}" \
    --is-fallback-public-client true \
    --required-resource-accesses "@${PERMISSIONS_FILE}" \
    --only-show-errors \
    --output none
fi

# Creating a service principal makes an organizational application visible in
# Enterprise Applications. Microsoft Entra doesn't allow a service principal
# for an application that supports only personal Microsoft accounts.
# User consent still occurs during the first device-code login; this script
# deliberately does not grant tenant-wide admin consent.
if [[ "${SIGN_IN_AUDIENCE}" != "PersonalMicrosoftAccount" ]]; then
  if ! az ad sp show --id "${APP_ID}" --only-show-errors --output none 2>/dev/null; then
    az ad sp create --id "${APP_ID}" --only-show-errors --output none
  fi
else
  echo "Skipping service principal for personal-account-only registration."
fi

AUTH_TENANT="${TENANT_ID}"
if [[ "${SIGN_IN_AUDIENCE}" == "AzureADMultipleOrgs" ]]; then
  AUTH_TENANT="organizations"
elif [[ "${SIGN_IN_AUDIENCE}" == "AzureADandPersonalMicrosoftAccount" ]]; then
  AUTH_TENANT="common"
elif [[ "${SIGN_IN_AUDIENCE}" == "PersonalMicrosoftAccount" ]]; then
  AUTH_TENANT="consumers"
fi

if [[ -e "${CONFIG_FILE}" && "${OVERWRITE_CONFIG:-false}" != "true" ]]; then
  echo "Keeping existing ${CONFIG_FILE}. Set OVERWRITE_CONFIG=true to replace it."
else
  umask 077
  {
    printf '[azure]\n'
    printf 'clientId = %s\n' "${APP_ID}"
    printf 'tenantId = %s\n' "${AUTH_TENANT}"
    printf 'graphUserScopes = User.Read Mail.ReadWrite Mail.Send\n'
    printf 'tokenCacheName = msgraph-outlook-inbox\n'
    printf 'allowUnencryptedTokenCache = false\n'
  } >"${CONFIG_FILE}"
  echo "Wrote local configuration to ${CONFIG_FILE}"
fi

echo
echo "Provisioning complete"
echo "  App name:  ${APP_NAME}"
echo "  Client ID: ${APP_ID}"
echo "  Tenant:    ${AUTH_TENANT}"
echo "  Scopes:    User.Read Mail.ReadWrite Mail.Send"
echo
echo "No client secret was created. Run 'python -m outlook_inbox login' to consent and sign in."
