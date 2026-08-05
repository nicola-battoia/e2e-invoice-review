"""MSAL and Microsoft Graph adapter for confidential web login."""

import json

import httpx
import msal

from app.auth.ports import (
    LoginChallenge,
    MicrosoftIdentity,
    MicrosoftIdentityError,
    MicrosoftLoginCancelled,
)
from app.config import AuthSettings

_GRAPH_PROFILE_URL = (
    "https://graph.microsoft.com/v1.0/me"
    "?$select=id,displayName,mail,userPrincipalName"
)


class MsalMicrosoftIdentityProvider:
    """Keep all MSAL objects, tokens, and Graph JSON inside one adapter."""

    def __init__(self, settings: AuthSettings) -> None:
        self._settings = settings

    def initiate_login(self, state: str) -> LoginChallenge:
        """Create a serializable authorization-code flow for server-side storage."""

        try:
            flow = self._build_client(msal.SerializableTokenCache()).initiate_auth_code_flow(
                scopes=list(self._settings.microsoft_login_scopes),
                redirect_uri=self._settings.microsoft_redirect_uri,
                state=state,
            )
        except (ValueError, RuntimeError) as error:
            raise MicrosoftIdentityError("Microsoft login could not be started.") from error
        authorization_uri = flow.get("auth_uri")
        if not isinstance(authorization_uri, str) or not authorization_uri:
            raise MicrosoftIdentityError("Microsoft did not return a login destination.")
        return LoginChallenge(
            authorization_uri=authorization_uri,
            serialized_flow=json.dumps(flow, separators=(",", ":")),
        )

    def complete_login(
        self,
        serialized_flow: str,
        callback_parameters: dict[str, str],
    ) -> MicrosoftIdentity:
        """Validate the callback, fetch `/me`, and normalize the signed-in account."""

        if callback_parameters.get("error") == "access_denied":
            raise MicrosoftLoginCancelled("Microsoft login was cancelled.")
        try:
            flow = json.loads(serialized_flow)
        except (json.JSONDecodeError, TypeError) as error:
            raise MicrosoftIdentityError("The stored Microsoft login flow is invalid.") from error
        if not isinstance(flow, dict):
            raise MicrosoftIdentityError("The stored Microsoft login flow is invalid.")

        cache = msal.SerializableTokenCache()
        client = self._build_client(cache)
        try:
            result = client.acquire_token_by_auth_code_flow(flow, callback_parameters)
        except ValueError as error:
            raise MicrosoftIdentityError("Microsoft rejected the login state.") from error
        access_token = result.get("access_token")
        claims = result.get("id_token_claims")
        if not isinstance(access_token, str) or not isinstance(claims, dict):
            raise MicrosoftIdentityError("Microsoft login did not return a usable identity.")

        profile = self._get_profile(access_token)
        issuer = claims.get("iss")
        subject = claims.get("sub")
        if not isinstance(issuer, str) or not issuer or not isinstance(subject, str) or not subject:
            raise MicrosoftIdentityError("Microsoft login did not return stable identity claims.")

        candidates = tuple(
            dict.fromkeys(
                value
                for key in ("mail", "userPrincipalName")
                if isinstance((value := profile.get(key)), str) and value.strip()
            )
        )
        if not candidates:
            raise MicrosoftIdentityError("Microsoft did not return an email address.")
        display_name = profile.get("displayName")
        if not isinstance(display_name, str) or not display_name.strip():
            display_name = candidates[0]

        accounts = client.get_accounts()
        if not accounts:
            raise MicrosoftIdentityError("Microsoft did not return a reusable account selector.")
        account = next(
            (
                item
                for item in accounts
                if isinstance(item.get("username"), str)
                and item["username"].casefold() in {value.casefold() for value in candidates}
            ),
            accounts[0],
        )
        home_account_id = account.get("home_account_id")
        if not isinstance(home_account_id, str) or not home_account_id:
            raise MicrosoftIdentityError("Microsoft did not return a reusable account selector.")

        scope_value = result.get("scope")
        granted_scopes = (
            tuple(dict.fromkeys(scope_value.split()))
            if isinstance(scope_value, str)
            else self._settings.microsoft_login_scopes
        )
        return MicrosoftIdentity(
            issuer=issuer,
            subject=subject,
            email_candidates=candidates,
            display_name=display_name.strip(),
            home_account_id=home_account_id,
            serialized_token_cache=cache.serialize(),
            granted_scopes=granted_scopes,
        )

    def _build_client(
        self, cache: msal.SerializableTokenCache
    ) -> msal.ConfidentialClientApplication:
        return msal.ConfidentialClientApplication(
            client_id=self._settings.microsoft_client_id,
            client_credential=self._settings.microsoft_client_secret.get_secret_value(),
            authority=self._settings.microsoft_authority,
            token_cache=cache,
            enable_pii_log=False,
        )

    @staticmethod
    def _get_profile(access_token: str) -> dict[str, object]:
        try:
            response = httpx.get(
                _GRAPH_PROFILE_URL,
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=10.0,
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise MicrosoftIdentityError("Microsoft profile lookup failed.") from error
        if not isinstance(payload, dict):
            raise MicrosoftIdentityError("Microsoft returned an invalid profile.")
        return payload
