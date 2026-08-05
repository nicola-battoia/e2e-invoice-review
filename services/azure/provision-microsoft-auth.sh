#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIRECTORY="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AUTH_APP_NAME="${AUTH_APP_NAME:-invoice-review-outlook-web}"
LOCAL_CALLBACK="http://localhost:8000/api/auth/microsoft/callback"
PERMISSIONS_FILE="$SCRIPT_DIRECTORY/microsoft-graph-delegated-permissions.json"

fail() {
  printf 'Microsoft auth provisioning error: %s\n' "$1" >&2
  exit 1
}

command -v az >/dev/null 2>&1 || fail "Azure CLI (az) is required."
[[ -n "${PRODUCTION_BASE_URL:-}" ]] || fail "Set PRODUCTION_BASE_URL to the deployed HTTPS origin."
[[ "$PRODUCTION_BASE_URL" =~ ^https://[^/]+$ ]] \
  || fail "PRODUCTION_BASE_URL must be an HTTPS origin without a path."
az account show --only-show-errors --output none >/dev/null 2>&1 \
  || fail "Sign in with 'az login' first."

PRODUCTION_CALLBACK="$PRODUCTION_BASE_URL/api/auth/microsoft/callback"
MATCH_COUNT="$(az ad app list \
  --display-name "$AUTH_APP_NAME" \
  --query 'length(@)' \
  --output tsv \
  --only-show-errors)"

if (( MATCH_COUNT > 1 )); then
  fail "More than one app registration is named '$AUTH_APP_NAME'."
fi

if (( MATCH_COUNT == 0 )); then
  CLIENT_ID="$(az ad app create \
    --display-name "$AUTH_APP_NAME" \
    --sign-in-audience PersonalMicrosoftAccount \
    --is-fallback-public-client false \
    --web-redirect-uris "$LOCAL_CALLBACK" "$PRODUCTION_CALLBACK" \
    --required-resource-accesses "@$PERMISSIONS_FILE" \
    --query appId \
    --output tsv \
    --only-show-errors)"
else
  CLIENT_ID="$(az ad app list \
    --display-name "$AUTH_APP_NAME" \
    --query '[0].appId' \
    --output tsv \
    --only-show-errors)"
  az ad app update \
    --id "$CLIENT_ID" \
    --sign-in-audience PersonalMicrosoftAccount \
    --is-fallback-public-client false \
    --web-redirect-uris "$LOCAL_CALLBACK" "$PRODUCTION_CALLBACK" \
    --required-resource-accesses "@$PERMISSIONS_FILE" \
    --only-show-errors \
    --output none
fi

printf 'Microsoft authentication registration is ready.\n'
printf '  Display name: %s\n' "$AUTH_APP_NAME"
printf '  Client ID:    %s\n' "$CLIENT_ID"
printf '  Authority:    https://login.microsoftonline.com/consumers\n'
printf '  Local URI:    %s\n' "$LOCAL_CALLBACK"
printf '  Production:   %s\n' "$PRODUCTION_CALLBACK"
printf '  Scopes:       User.Read Mail.Send\n'
printf '\nCreate a one-year backend credential without saving it to a project file:\n'
printf 'MICROSOFT_CLIENT_SECRET="$(az ad app credential reset --id %q --append ' "$CLIENT_ID"
printf '%s\n' '--display-name invoice-review-backend --years 1 --query password --output tsv --only-show-errors)"'
printf 'export MICROSOFT_CLIENT_SECRET\n'
