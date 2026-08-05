import base64
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from outlook_inbox.cli import (
    _build_outgoing_message,
    _build_parser,
    _dispatch,
    _emit_created_messages,
)


class WatchOutputTests(unittest.TestCase):
    def test_json_output_is_one_event_per_line(self):
        messages = [
            {"id": "one", "subject": "First"},
            {"id": "two", "subject": "Second"},
        ]
        output = io.StringIO()

        with redirect_stdout(output):
            _emit_created_messages(messages, as_json=True)

        events = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual("created", events[0]["changeType"])
        self.assertEqual("one", events[0]["message"]["id"])
        self.assertEqual("two", events[1]["message"]["id"])


class ProfileOutputTests(unittest.TestCase):
    def test_whitespace_display_name_uses_account_label(self):
        client = Mock()
        client.profile.return_value = {
            "displayName": "  ",
            "userPrincipalName": "person@example.com",
        }
        output = io.StringIO()

        with redirect_stdout(output):
            _dispatch(client, SimpleNamespace(command="profile"))

        self.assertEqual(
            "Signed in as Microsoft account <person@example.com>\n",
            output.getvalue(),
        )


class AttachmentCommandTests(unittest.TestCase):
    def test_downloads_files_and_skips_reference_attachments(self):
        client = Mock()
        client.list_attachments.return_value = [
            {
                "@odata.type": "#microsoft.graph.fileAttachment",
                "id": "file-one",
                "name": "invoice.pdf",
                "isInline": False,
            },
            {
                "@odata.type": "#microsoft.graph.referenceAttachment",
                "id": "reference-one",
                "name": "cloud-file.docx",
                "isInline": False,
            },
            {
                "@odata.type": "#microsoft.graph.fileAttachment",
                "id": "inline-one",
                "name": "signature.png",
                "isInline": True,
            },
        ]
        client.download_attachment.return_value = (b"%PDF bytes", "application/pdf")

        with tempfile.TemporaryDirectory() as temporary_dir:
            output_directory = Path(temporary_dir) / "downloads"
            args = SimpleNamespace(
                command="download-attachments",
                message_id="message-one",
                include_inline=False,
                output=output_directory,
            )
            output = io.StringIO()

            with redirect_stdout(output):
                _dispatch(client, args)

            self.assertEqual(
                b"%PDF bytes", (output_directory / "invoice.pdf").read_bytes()
            )

        client.download_attachment.assert_called_once_with("message-one", "file-one")
        self.assertIn("Skipped reference attachment", output.getvalue())
        self.assertIn("Downloaded 1 attachment. Skipped 1.", output.getvalue())


class SendCommandTests(unittest.TestCase):
    def test_builds_html_message_with_recipients_and_attachment(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            attachment_path = Path(temporary_dir) / "invoice.pdf"
            attachment_path.write_bytes(b"%PDF test")
            args = SimpleNamespace(
                to=["to@example.com"],
                cc=["cc@example.com"],
                bcc=["bcc@example.com"],
                subject="Invoice",
                body="<p>Attached</p>",
                body_file=None,
                html=True,
                attachments=[attachment_path],
            )

            message = _build_outgoing_message(args)

        self.assertEqual("HTML", message["body"]["contentType"])
        self.assertEqual(
            "to@example.com", message["toRecipients"][0]["emailAddress"]["address"]
        )
        self.assertEqual(
            b"%PDF test",
            base64.b64decode(message["attachments"][0]["contentBytes"]),
        )
        self.assertEqual("application/pdf", message["attachments"][0]["contentType"])

    def test_reads_body_from_utf8_file(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            body_path = Path(temporary_dir) / "message.txt"
            body_path.write_text("Hello from a file", encoding="utf-8")
            args = SimpleNamespace(
                to=["to@example.com"],
                cc=[],
                bcc=[],
                subject="File body",
                body=None,
                body_file=body_path,
                html=False,
                attachments=[],
            )

            message = _build_outgoing_message(args)

        self.assertEqual("Hello from a file", message["body"]["content"])

    def test_dry_run_does_not_submit_message(self):
        client = Mock()
        args = _build_parser().parse_args(
            [
                "send",
                "--to",
                "recipient@example.com",
                "--subject",
                "Dry run",
                "--body",
                "Hello",
                "--dry-run",
            ]
        )
        output = io.StringIO()

        with redirect_stdout(output):
            _dispatch(client, args)

        client.send_mail.assert_not_called()
        self.assertIn("Dry run valid", output.getvalue())

    def test_rejects_recipient_with_control_characters(self):
        args = SimpleNamespace(
            to=["victim@example.com\nBCC: other@example.com"],
            cc=[],
            bcc=[],
            subject="Unsafe",
            body="Hello",
            body_file=None,
            html=False,
            attachments=[],
        )

        with self.assertRaisesRegex(ValueError, "Invalid recipient"):
            _build_outgoing_message(args)


if __name__ == "__main__":
    unittest.main()
