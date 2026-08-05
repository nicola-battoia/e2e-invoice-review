"""Command-line interface for the Outlook inbox sample."""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence

from azure.core.exceptions import ClientAuthenticationError

from .auth import AuthenticationRecordStore, build_credential
from .config import Settings, load_settings
from .files import save_private_file
from .graph import GraphAPIError, GraphClient, MOVABLE_FOLDERS
from .state import DeltaStateStore


MAX_DIRECT_ATTACHMENT_BYTES = 3 * 1024 * 1024


def _sender(message: dict[str, Any]) -> str:
    email = (message.get("from") or {}).get("emailAddress") or {}
    name = email.get("name") or "Unknown sender"
    address = email.get("address")
    return f"{name} <{address}>" if address else name


def _print_summary(message: dict[str, Any]) -> None:
    status = "read" if message.get("isRead") else "UNREAD"
    attachment = " +attachment" if message.get("hasAttachments") else ""
    print(f"[{status}{attachment}] {message.get('subject') or '(no subject)'}")
    print(f"  From: {_sender(message)}")
    print(f"  Received: {message.get('receivedDateTime') or 'unknown'}")
    print(f"  ID: {message.get('id') or 'unknown'}")


def _attachment_kind(attachment: dict[str, Any]) -> str:
    graph_type = str(attachment.get("@odata.type") or "")
    return graph_type.rsplit(".", 1)[-1] or "unknown"


def _print_attachment(attachment: dict[str, Any]) -> None:
    kind = _attachment_kind(attachment)
    name = attachment.get("name") or "(unnamed)"
    size = attachment.get("size")
    size_label = f"{size} bytes" if isinstance(size, int) else "unknown size"
    content_type = attachment.get("contentType") or "unknown content type"
    inline = "; inline" if attachment.get("isInline") else ""
    print(f"{name} ({kind}; {content_type}; {size_label}{inline})")
    print(f"  ID: {attachment.get('id') or 'unknown'}")


def _recipient(address: str) -> dict[str, dict[str, str]]:
    normalized = address.strip()
    if not normalized or any(character in normalized for character in "\r\n\x00"):
        raise ValueError(f"Invalid recipient address: {address!r}")
    return {"emailAddress": {"address": normalized}}


def _read_message_body(args: argparse.Namespace) -> str:
    if args.body is not None:
        return args.body
    if args.body_file == Path("-"):
        return sys.stdin.read()
    try:
        return args.body_file.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise RuntimeError(f"Cannot read UTF-8 body file {args.body_file}: {error}") from error


def _outgoing_attachment(path: Path) -> tuple[dict[str, Any], int]:
    try:
        if not path.is_file():
            raise ValueError(f"Attachment is not a regular file: {path}")
        size = path.stat().st_size
        if size >= MAX_DIRECT_ATTACHMENT_BYTES:
            raise ValueError(
                f"Attachment {path} is {size} bytes; this command currently supports "
                "less than 3 MiB per file"
            )
        content = path.read_bytes()
    except OSError as error:
        raise RuntimeError(f"Cannot read attachment {path}: {error}") from error

    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return (
        {
            "@odata.type": "#microsoft.graph.fileAttachment",
            "name": path.name,
            "contentType": content_type,
            "contentBytes": base64.b64encode(content).decode("ascii"),
        },
        len(content),
    )


def _build_outgoing_message(args: argparse.Namespace) -> dict[str, Any]:
    attachments_with_sizes = [
        _outgoing_attachment(path) for path in args.attachments
    ]
    total_attachment_bytes = sum(size for _, size in attachments_with_sizes)
    if total_attachment_bytes >= MAX_DIRECT_ATTACHMENT_BYTES:
        raise ValueError(
            "Combined attachments must be less than 3 MiB for direct sending"
        )

    message: dict[str, Any] = {
        "subject": args.subject,
        "body": {
            "contentType": "HTML" if args.html else "Text",
            "content": _read_message_body(args),
        },
        "toRecipients": [_recipient(address) for address in args.to],
    }
    if args.cc:
        message["ccRecipients"] = [_recipient(address) for address in args.cc]
    if args.bcc:
        message["bccRecipients"] = [_recipient(address) for address in args.bcc]
    if attachments_with_sizes:
        message["attachments"] = [
            attachment for attachment, _ in attachments_with_sizes
        ]
    return message


def _parse_graph_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.astimezone(timezone.utc)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m outlook_inbox",
        description="Read and manage an Outlook inbox through Microsoft Graph.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("profile", help="Sign in and show the mailbox user")
    subparsers.add_parser(
        "login",
        help="Sign in explicitly and persist the selected account for later commands",
    )

    inbox = subparsers.add_parser("inbox", help="List recent inbox messages")
    inbox.add_argument("--limit", type=int, default=10)
    inbox.add_argument("--unread-only", action="store_true")
    inbox.add_argument("--json", action="store_true", dest="as_json")

    show = subparsers.add_parser("show", help="Read one message, including its text body")
    show.add_argument("message_id")
    show.add_argument("--json", action="store_true", dest="as_json")

    attachments = subparsers.add_parser(
        "attachments", help="List the attachments on one message"
    )
    attachments.add_argument("message_id")
    attachments.add_argument("--include-inline", action="store_true")
    attachments.add_argument("--json", action="store_true", dest="as_json")

    download_attachments = subparsers.add_parser(
        "download-attachments", help="Download every supported attachment on a message"
    )
    download_attachments.add_argument("message_id")
    download_attachments.add_argument(
        "--output",
        type=Path,
        default=Path("downloads"),
        help="destination directory (default: ./downloads)",
    )
    download_attachments.add_argument("--include-inline", action="store_true")

    send = subparsers.add_parser(
        "send", help="Send a new message as the signed-in mailbox user"
    )
    send.add_argument("--to", action="append", required=True, metavar="ADDRESS")
    send.add_argument("--cc", action="append", default=[], metavar="ADDRESS")
    send.add_argument("--bcc", action="append", default=[], metavar="ADDRESS")
    send.add_argument("--subject", required=True)
    body = send.add_mutually_exclusive_group(required=True)
    body.add_argument("--body", help="plain text or HTML body")
    body.add_argument(
        "--body-file",
        type=Path,
        help="read a UTF-8 body from this file, or use '-' for standard input",
    )
    send.add_argument("--html", action="store_true", help="treat the body as HTML")
    send.add_argument(
        "--attach",
        action="append",
        type=Path,
        default=[],
        dest="attachments",
        metavar="PATH",
        help="attach a file smaller than 3 MiB; repeat for multiple files",
    )
    send.add_argument(
        "--dry-run",
        action="store_true",
        help="validate and summarize the message without submitting it",
    )

    mark_read = subparsers.add_parser("mark-read", help="Mark a message as read")
    mark_read.add_argument("message_id")

    mark_unread = subparsers.add_parser("mark-unread", help="Mark a message as unread")
    mark_unread.add_argument("message_id")

    move = subparsers.add_parser("move", help="Move a message to a well-known folder")
    move.add_argument("message_id")
    move.add_argument("destination", choices=sorted(MOVABLE_FOLDERS))

    watch = subparsers.add_parser(
        "watch", help="Poll a saved delta link and print newly created inbox messages"
    )
    watch.add_argument("--interval", type=float, default=30.0)
    watch.add_argument("--once", action="store_true")
    watch.add_argument("--reset", action="store_true")
    watch.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Write one JSON object per created message to stdout",
    )

    subparsers.add_parser("doctor", help="Validate local configuration without signing in")
    return parser


def _emit_created_messages(
    messages: list[dict[str, Any]], *, as_json: bool
) -> None:
    for message in messages:
        if as_json:
            print(json.dumps({"changeType": "created", "message": message}))
        else:
            _print_summary(message)
            print()


def _selected_attachments(
    client: GraphClient, message_id: str, *, include_inline: bool
) -> list[dict[str, Any]]:
    attachments = client.list_attachments(message_id)
    if include_inline:
        return attachments
    return [attachment for attachment in attachments if not attachment.get("isInline")]


def _download_attachments(client: GraphClient, args: argparse.Namespace) -> None:
    attachments = _selected_attachments(
        client, args.message_id, include_inline=args.include_inline
    )
    downloaded = 0
    skipped = 0
    for index, attachment in enumerate(attachments, start=1):
        kind = _attachment_kind(attachment)
        name = str(attachment.get("name") or f"attachment-{index}")
        if kind == "referenceAttachment":
            print(f"Skipped reference attachment '{name}': Graph has no raw download.")
            skipped += 1
            continue
        if kind not in {"fileAttachment", "itemAttachment"}:
            print(f"Skipped unsupported attachment '{name}' ({kind}).")
            skipped += 1
            continue

        attachment_id = attachment.get("id")
        if not attachment_id:
            print(f"Skipped attachment '{name}': it has no Graph ID.")
            skipped += 1
            continue
        content, response_content_type = client.download_attachment(
            args.message_id, str(attachment_id)
        )
        fallback_suffix = ".eml" if kind == "itemAttachment" else ""
        destination = save_private_file(
            args.output,
            name,
            content,
            fallback=f"attachment-{index}{fallback_suffix}",
        )
        mime_type = (
            response_content_type
            or attachment.get("contentType")
            or "unknown type"
        )
        print(f"Downloaded {destination.resolve()} ({len(content)} bytes; {mime_type})")
        downloaded += 1

    if downloaded == 0:
        detail = " No supported attachments were available." if attachments else ""
        print(f"Downloaded 0 attachments.{detail}")
    else:
        summary = f"Downloaded {downloaded} attachment{'s' if downloaded != 1 else ''}."
        if skipped:
            summary += f" Skipped {skipped}."
        print(summary)


def _run_watch(client: GraphClient, args: argparse.Namespace) -> None:
    if args.interval < 1:
        raise ValueError("interval must be at least 1 second")

    store = DeltaStateStore()
    if args.reset:
        store.reset()

    state = store.load()
    if state is None:
        started_at = datetime.now(timezone.utc)
        # A short overlap avoids a clock-boundary race; pre-existing results are
        # filtered locally while the opaque delta token becomes the durable cursor.
        filter_time = (started_at - timedelta(minutes=2)).isoformat().replace(
            "+00:00", "Z"
        )
        baseline_messages, delta_link = client.sync_created_messages(
            received_after=filter_time
        )
        store.save(delta_link)
        new_during_baseline = [
            message
            for message in baseline_messages
            if (_parse_graph_time(message.get("receivedDateTime")) or started_at)
            >= started_at
        ]
        print(
            "Delta baseline established; existing messages were not emitted.",
            file=sys.stderr if args.as_json else sys.stdout,
        )
        _emit_created_messages(new_during_baseline, as_json=args.as_json)
        if args.once:
            return
        state = store.load()

    assert state is not None
    while True:
        messages, delta_link = client.sync_created_messages(state.delta_link)
        store.save(delta_link)
        state = store.load()
        _emit_created_messages(messages, as_json=args.as_json)
        if args.once:
            if not messages:
                print(
                    "No new inbox messages.",
                    file=sys.stderr if args.as_json else sys.stdout,
                )
            return
        time.sleep(args.interval)


def _dispatch(client: GraphClient, args: argparse.Namespace) -> None:
    if args.command == "profile":
        profile = client.profile()
        email = profile.get("mail") or profile.get("userPrincipalName")
        display_name = str(profile.get("displayName") or "").strip()
        display_name = display_name or "Microsoft account"
        print(f"Signed in as {display_name} <{email}>")
    elif args.command == "inbox":
        messages = client.list_inbox(args.limit, unread_only=args.unread_only)
        if args.as_json:
            print(json.dumps(messages, indent=2))
        elif not messages:
            print("No matching inbox messages.")
        else:
            for index, message in enumerate(messages):
                if index:
                    print()
                _print_summary(message)
    elif args.command == "show":
        message = client.get_message(args.message_id)
        if args.as_json:
            print(json.dumps(message, indent=2))
        else:
            _print_summary(message)
            print("\nBody:\n")
            print((message.get("body") or {}).get("content") or "(empty body)")
    elif args.command == "attachments":
        attachments = _selected_attachments(
            client, args.message_id, include_inline=args.include_inline
        )
        if args.as_json:
            print(json.dumps(attachments, indent=2))
        elif not attachments:
            print("No matching attachments.")
        else:
            for index, attachment in enumerate(attachments):
                if index:
                    print()
                _print_attachment(attachment)
    elif args.command == "download-attachments":
        _download_attachments(client, args)
    elif args.command == "send":
        message = _build_outgoing_message(args)
        recipient_count = sum(
            len(message.get(field, []))
            for field in ("toRecipients", "ccRecipients", "bccRecipients")
        )
        attachment_count = len(message.get("attachments", []))
        if args.dry_run:
            print(
                f"Dry run valid: {recipient_count} recipient(s), "
                f"{attachment_count} attachment(s), subject {args.subject!r}."
            )
        else:
            client.send_mail(message)
            print(
                f"Microsoft Graph accepted the message for {recipient_count} "
                f"recipient(s); a copy will be saved in Sent Items."
            )
    elif args.command in {"mark-read", "mark-unread"}:
        is_read = args.command == "mark-read"
        message = client.set_read_status(args.message_id, is_read=is_read)
        status = "read" if is_read else "unread"
        print(f"Marked '{message.get('subject') or args.message_id}' as {status}.")
    elif args.command == "move":
        message = client.move_message(args.message_id, args.destination)
        print(
            f"Moved '{message.get('subject') or args.message_id}' to {args.destination}. "
            f"New message ID: {message.get('id', 'unknown')}"
        )
    elif args.command == "watch":
        _run_watch(client, args)


def _print_doctor(settings: Settings) -> None:
    print("Configuration is valid.")
    print(f"  Tenant: {settings.tenant_id}")
    print(f"  Client ID: {settings.client_id}")
    print(f"  Scopes: {' '.join(settings.scopes)}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        settings = load_settings()
        if args.command == "doctor":
            _print_doctor(settings)
            return 0

        if (
            args.command == "send"
            and not args.dry_run
            and "Mail.Send" not in settings.scopes
        ):
            raise RuntimeError(
                "The send command requires Mail.Send. Update the app registration and "
                "graphUserScopes, then run login again."
            )

        auth_store = AuthenticationRecordStore()
        authentication_record = None
        if args.command != "login":
            authentication_record = auth_store.load()
            if (
                authentication_record
                and authentication_record.client_id != settings.client_id
            ):
                authentication_record = None

        credential = build_credential(settings, authentication_record)
        if args.command == "login" or authentication_record is None:
            try:
                authentication_record = credential.authenticate(scopes=settings.scopes)
                auth_store.save(authentication_record)
            except Exception:
                credential.close()
                raise
            if args.command == "login":
                print(f"Signed in and cached account {authentication_record.username}.")
                credential.close()
                return 0

        client = GraphClient(credential, settings.scopes)
        try:
            _dispatch(client, args)
        finally:
            client.close()
            credential.close()
        return 0
    except (ClientAuthenticationError, GraphAPIError, RuntimeError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        if isinstance(error, GraphAPIError) and error.status_code == 403:
            required_scope = "Mail.Send" if args.command == "send" else "Mail.ReadWrite"
            print(
                f"Check that the signed-in user consented to {required_scope} and has "
                "an Exchange Online or Outlook.com mailbox.",
                file=sys.stderr,
            )
        if isinstance(error, GraphAPIError) and args.command == "send":
            print(
                "The submission result may be uncertain. Check Sent Items before "
                "trying the same message again.",
                file=sys.stderr,
            )
        return 1
    except KeyboardInterrupt:
        print("\nStopped.")
        return 130
