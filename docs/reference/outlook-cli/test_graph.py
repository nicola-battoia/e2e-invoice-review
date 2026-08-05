import unittest
from dataclasses import dataclass
from unittest.mock import Mock

from outlook_inbox.graph import GraphAPIError, GraphClient


@dataclass
class FakeToken:
    token: str = "test-token"


class FakeCredential:
    def get_token(self, *_scopes):
        return FakeToken()


def response(status=200, payload=None, headers=None):
    result = Mock()
    result.status_code = status
    result.headers = headers or {}
    result.reason = "reason"
    result.text = ""
    result.content = b"" if payload is None else b"json"
    result.json.return_value = payload
    return result


def binary_response(content, content_type):
    result = response(headers={"Content-Type": content_type})
    result.content = content
    return result


class GraphClientTests(unittest.TestCase):
    def setUp(self):
        self.session = Mock()
        self.client = GraphClient(
            FakeCredential(),
            ("User.Read", "Mail.ReadWrite", "Mail.Send"),
            session=self.session,
            sleep=Mock(),
        )

    def test_lists_inbox_with_expected_query(self):
        self.session.request.return_value = response(
            payload={"value": [{"id": "message-one"}]}
        )

        messages = self.client.list_inbox(10, unread_only=True)

        self.assertEqual([{"id": "message-one"}], messages)
        _, url = self.session.request.call_args.args
        kwargs = self.session.request.call_args.kwargs
        self.assertEqual(
            "https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages", url
        )
        self.assertEqual("isRead eq false", kwargs["params"]["$filter"])
        self.assertEqual("Bearer test-token", kwargs["headers"]["Authorization"])

    def test_marks_message_read_and_url_encodes_id(self):
        self.session.request.return_value = response(
            payload={"id": "id/with+symbols", "isRead": True}
        )

        self.client.set_read_status("id/with+symbols", is_read=True)

        method, url = self.session.request.call_args.args
        kwargs = self.session.request.call_args.kwargs
        self.assertEqual("PATCH", method)
        self.assertTrue(url.endswith("/me/messages/id%2Fwith%2Bsymbols"))
        self.assertEqual({"isRead": True}, kwargs["json"])

    def test_lists_attachments_and_follows_next_link(self):
        next_link = (
            "https://graph.microsoft.com/v1.0/me/messages/message/attachments"
            "?$skiptoken=next"
        )
        self.session.request.side_effect = [
            response(
                payload={
                    "value": [
                        {
                            "id": "one",
                            "@odata.type": "#microsoft.graph.fileAttachment",
                        }
                    ],
                    "@odata.nextLink": next_link,
                }
            ),
            response(
                payload={
                    "value": [
                        {
                            "id": "two",
                            "@odata.type": "#microsoft.graph.itemAttachment",
                        }
                    ]
                }
            ),
        ]

        attachments = self.client.list_attachments("message/with+symbols")

        self.assertEqual(["one", "two"], [item["id"] for item in attachments])
        first_url = self.session.request.call_args_list[0].args[1]
        second_url = self.session.request.call_args_list[1].args[1]
        self.assertTrue(
            first_url.endswith("/me/messages/message%2Fwith%2Bsymbols/attachments")
        )
        self.assertEqual(next_link, second_url)
        self.assertIsNone(self.session.request.call_args_list[1].kwargs["params"])

    def test_downloads_exact_attachment_bytes_and_encodes_ids(self):
        contents = b"\x00\xff%PDF attachment bytes"
        self.session.request.return_value = binary_response(contents, "application/pdf")

        downloaded, content_type = self.client.download_attachment(
            "message/one", "attachment+two"
        )

        self.assertEqual(contents, downloaded)
        self.assertEqual("application/pdf", content_type)
        method, url = self.session.request.call_args.args
        kwargs = self.session.request.call_args.kwargs
        self.assertEqual("GET", method)
        self.assertTrue(
            url.endswith(
                "/me/messages/message%2Fone/attachments/attachment%2Btwo/$value"
            )
        )
        self.assertEqual("application/octet-stream", kwargs["headers"]["Accept"])

    def test_sends_message_with_expected_payload(self):
        self.session.request.return_value = response(status=202)
        message = {
            "subject": "Test",
            "body": {"contentType": "Text", "content": "Hello"},
            "toRecipients": [
                {"emailAddress": {"address": "recipient@example.com"}}
            ],
        }

        self.client.send_mail(message)

        method, url = self.session.request.call_args.args
        kwargs = self.session.request.call_args.kwargs
        self.assertEqual("POST", method)
        self.assertTrue(url.endswith("/me/sendMail"))
        self.assertEqual({"message": message}, kwargs["json"])

    def test_does_not_retry_ambiguous_send_failure(self):
        self.session.request.side_effect = [
            response(
                status=503,
                payload={"error": {"code": "ServiceUnavailable", "message": "Wait"}},
            ),
            response(status=202),
        ]

        with self.assertRaises(GraphAPIError):
            self.client.send_mail(
                {
                    "subject": "Do not duplicate",
                    "body": {"contentType": "Text", "content": "Hello"},
                    "toRecipients": [],
                }
            )

        self.assertEqual(1, self.session.request.call_count)
        self.client.sleep.assert_not_called()

    def test_retries_throttled_request(self):
        throttled = response(status=429, payload={"error": {}}, headers={"Retry-After": "0"})
        successful = response(payload={"id": "me"})
        self.session.request.side_effect = [throttled, successful]

        self.assertEqual({"id": "me"}, self.client.profile())
        self.assertEqual(2, self.session.request.call_count)
        self.client.sleep.assert_called_once_with(0.0)

    def test_raises_structured_graph_error(self):
        self.session.request.return_value = response(
            status=403,
            payload={"error": {"code": "ErrorAccessDenied", "message": "Denied"}},
            headers={"request-id": "request-one"},
        )

        with self.assertRaises(GraphAPIError) as context:
            self.client.profile()

        self.assertEqual(403, context.exception.status_code)
        self.assertEqual("ErrorAccessDenied", context.exception.code)
        self.assertEqual("request-one", context.exception.request_id)

    def test_delta_follows_next_link_and_returns_delta_link(self):
        next_link = (
            "https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages/"
            "delta?$skiptoken=one"
        )
        delta_link = (
            "https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages/"
            "delta?$deltatoken=two"
        )
        self.session.request.side_effect = [
            response(payload={"value": [{"id": "one"}], "@odata.nextLink": next_link}),
            response(payload={"value": [{"id": "two"}], "@odata.deltaLink": delta_link}),
        ]

        messages, returned_link = self.client.sync_created_messages(
            received_after="2026-08-02T12:00:00Z"
        )

        self.assertEqual([{"id": "one"}, {"id": "two"}], messages)
        self.assertEqual(delta_link, returned_link)

    def test_refuses_untrusted_absolute_url(self):
        with self.assertRaisesRegex(ValueError, "untrusted URL"):
            self.client.request("GET", "https://example.com/v1.0/me")
        self.session.request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
