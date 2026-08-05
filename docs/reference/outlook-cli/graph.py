"""Small, testable Microsoft Graph REST client for Outlook mail."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from typing import Any, Protocol
from urllib.parse import quote, urlparse

import requests


GRAPH_BASE_URL = "https://graph.microsoft.com/v1.0"
MESSAGE_SUMMARY_FIELDS = (
    "id,subject,from,receivedDateTime,isRead,hasAttachments,importance,"
    "bodyPreview,internetMessageId"
)
MESSAGE_DETAIL_FIELDS = (
    "id,subject,from,toRecipients,ccRecipients,receivedDateTime,isRead,"
    "hasAttachments,importance,body,internetMessageId,webLink"
)
ATTACHMENT_FIELDS = "id,name,contentType,size,isInline,lastModifiedDateTime"
MOVABLE_FOLDERS = frozenset(
    {"archive", "deleteditems", "drafts", "inbox", "junkemail", "sentitems"}
)


class AccessToken(Protocol):
    token: str


class TokenCredential(Protocol):
    def get_token(self, *scopes: str) -> AccessToken:
        """Acquire an access token."""


class GraphAPIError(RuntimeError):
    """A structured Microsoft Graph API failure."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        request_id: str | None = None,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.request_id = request_id
        detail = f"Microsoft Graph returned {status_code} {code}: {message}"
        if request_id:
            detail += f" (request-id: {request_id})"
        super().__init__(detail)


class GraphClient:
    """Microsoft Graph mail operations using a delegated token credential."""

    def __init__(
        self,
        credential: TokenCredential,
        scopes: Iterable[str],
        *,
        session: requests.Session | None = None,
        sleep: Callable[[float], None] = time.sleep,
        max_retries: int = 3,
    ) -> None:
        self.credential = credential
        self.scopes = tuple(scopes)
        self.session = session or requests.Session()
        self.sleep = sleep
        self.max_retries = max_retries

    def close(self) -> None:
        self.session.close()

    @staticmethod
    def _url(path_or_url: str) -> str:
        if path_or_url.startswith("http://") or path_or_url.startswith("https://"):
            parsed = urlparse(path_or_url)
            if (
                parsed.scheme != "https"
                or parsed.hostname != "graph.microsoft.com"
                or not parsed.path.startswith("/v1.0/")
            ):
                raise ValueError("Refusing to send a Graph token to an untrusted URL")
            return path_or_url
        if not path_or_url.startswith("/"):
            raise ValueError("Microsoft Graph paths must start with '/'")
        return f"{GRAPH_BASE_URL}{path_or_url}"

    @staticmethod
    def _error_from_response(response: requests.Response) -> GraphAPIError:
        code = "GraphError"
        message = response.text or response.reason
        try:
            payload = response.json()
            graph_error = payload.get("error", {})
            code = graph_error.get("code", code)
            message = graph_error.get("message", message)
        except (ValueError, AttributeError):
            pass
        return GraphAPIError(
            response.status_code,
            code,
            message,
            response.headers.get("request-id")
            or response.headers.get("client-request-id"),
        )

    def _send(
        self,
        method: str,
        path_or_url: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        retry_transient: bool = True,
    ) -> requests.Response:
        """Send an authenticated request, honoring Graph throttling advice."""

        request_url = self._url(path_or_url)
        request_headers = {
            "Authorization": f"Bearer {self.credential.get_token(*self.scopes).token}",
            "Accept": "application/json",
        }
        if headers:
            request_headers.update(headers)

        response: requests.Response | None = None
        attempts = self.max_retries + 1 if retry_transient else 1
        for attempt in range(attempts):
            try:
                response = self.session.request(
                    method,
                    request_url,
                    params=params,
                    json=json_body,
                    headers=request_headers,
                    timeout=30,
                )
            except (requests.ConnectionError, requests.Timeout) as error:
                if attempt == attempts - 1:
                    raise GraphAPIError(0, "NetworkError", str(error)) from error
                self.sleep(float(2**attempt))
                continue
            if response.status_code not in {429, 503, 504} or attempt == attempts - 1:
                break
            retry_after = response.headers.get("Retry-After", "1")
            try:
                delay = max(float(retry_after), 0.0)
            except ValueError:
                delay = float(2**attempt)
            self.sleep(delay)

        assert response is not None
        if response.status_code >= 400:
            raise self._error_from_response(response)
        return response

    def request(
        self,
        method: str,
        path_or_url: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        retry_transient: bool = True,
    ) -> dict[str, Any]:
        """Send an authenticated request and decode its JSON response."""

        response = self._send(
            method,
            path_or_url,
            params=params,
            json_body=json_body,
            headers=headers,
            retry_transient=retry_transient,
        )
        if response.status_code == 204 or not response.content:
            return {}
        try:
            return response.json()
        except ValueError as error:
            raise GraphAPIError(
                response.status_code,
                "InvalidResponse",
                "Microsoft Graph returned a non-JSON response",
                response.headers.get("request-id"),
            ) from error

    def request_bytes(
        self,
        method: str,
        path_or_url: str,
        *,
        headers: dict[str, str] | None = None,
    ) -> tuple[bytes, str | None]:
        """Send an authenticated request and return its exact response bytes."""

        response = self._send(method, path_or_url, headers=headers)
        return response.content, response.headers.get("Content-Type")

    def profile(self) -> dict[str, Any]:
        return self.request(
            "GET",
            "/me",
            params={"$select": "id,displayName,mail,userPrincipalName"},
        )

    def list_inbox(
        self, limit: int = 10, *, unread_only: bool = False
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")

        params: dict[str, Any] | None = {
            "$select": MESSAGE_SUMMARY_FIELDS,
            "$top": min(limit, 50),
        }
        if unread_only:
            params["$filter"] = "isRead eq false"
        else:
            # Combining this order with an unrelated isRead filter causes
            # Graph's InefficientFilter error, so unread queries omit it.
            params["$orderby"] = "receivedDateTime desc"

        messages: list[dict[str, Any]] = []
        next_url: str | None = "/me/mailFolders/inbox/messages"
        while next_url and len(messages) < limit:
            payload = self.request("GET", next_url, params=params)
            params = None
            messages.extend(payload.get("value", []))
            next_url = payload.get("@odata.nextLink")
        return messages[:limit]

    def get_message(self, message_id: str) -> dict[str, Any]:
        encoded_id = quote(message_id, safe="")
        return self.request(
            "GET",
            f"/me/messages/{encoded_id}",
            params={"$select": MESSAGE_DETAIL_FIELDS},
            headers={"Prefer": 'outlook.body-content-type="text"'},
        )

    def list_attachments(self, message_id: str) -> list[dict[str, Any]]:
        encoded_message_id = quote(message_id, safe="")
        attachments: list[dict[str, Any]] = []
        next_url: str | None = f"/me/messages/{encoded_message_id}/attachments"
        params: dict[str, Any] | None = {"$select": ATTACHMENT_FIELDS}
        while next_url:
            payload = self.request("GET", next_url, params=params)
            params = None
            attachments.extend(payload.get("value", []))
            next_url = payload.get("@odata.nextLink")
        return attachments

    def download_attachment(
        self, message_id: str, attachment_id: str
    ) -> tuple[bytes, str | None]:
        encoded_message_id = quote(message_id, safe="")
        encoded_attachment_id = quote(attachment_id, safe="")
        return self.request_bytes(
            "GET",
            (
                f"/me/messages/{encoded_message_id}/attachments/"
                f"{encoded_attachment_id}/$value"
            ),
            headers={"Accept": "application/octet-stream"},
        )

    def send_mail(self, message: dict[str, Any]) -> None:
        """Submit one message without retrying an ambiguous send operation."""

        self.request(
            "POST",
            "/me/sendMail",
            json_body={"message": message},
            retry_transient=False,
        )

    def set_read_status(self, message_id: str, *, is_read: bool) -> dict[str, Any]:
        encoded_id = quote(message_id, safe="")
        return self.request(
            "PATCH",
            f"/me/messages/{encoded_id}",
            json_body={"isRead": is_read},
        )

    def move_message(self, message_id: str, destination: str) -> dict[str, Any]:
        destination = destination.lower()
        if destination not in MOVABLE_FOLDERS:
            choices = ", ".join(sorted(MOVABLE_FOLDERS))
            raise ValueError(f"destination must be one of: {choices}")
        encoded_id = quote(message_id, safe="")
        return self.request(
            "POST",
            f"/me/messages/{encoded_id}/move",
            json_body={"destinationId": destination},
        )

    def sync_created_messages(
        self,
        delta_link: str | None = None,
        *,
        received_after: str | None = None,
    ) -> tuple[list[dict[str, Any]], str]:
        """Complete one inbox delta round and return its new opaque delta link."""

        params: dict[str, Any] | None = None
        next_url = delta_link
        if next_url is None:
            next_url = "/me/mailFolders/inbox/messages/delta"
            params = {
                "changeType": "created",
                "$select": MESSAGE_SUMMARY_FIELDS,
                "$orderby": "receivedDateTime desc",
            }
            if received_after:
                params["$filter"] = f"receivedDateTime ge {received_after}"

        messages: list[dict[str, Any]] = []
        new_delta_link: str | None = None
        while next_url:
            payload = self.request("GET", next_url, params=params)
            params = None
            messages.extend(payload.get("value", []))
            next_url = payload.get("@odata.nextLink")
            new_delta_link = payload.get("@odata.deltaLink", new_delta_link)

        if not new_delta_link:
            raise GraphAPIError(
                502,
                "MissingDeltaLink",
                "Microsoft Graph ended a delta round without @odata.deltaLink",
            )
        return messages, new_delta_link
