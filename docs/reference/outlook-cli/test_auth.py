import stat
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path

from azure.identity import AuthenticationRecord

from outlook_inbox.auth import AuthenticationRecordStore, device_code_prompt


class AuthenticationRecordStoreTests(unittest.TestCase):
    def test_round_trip_uses_private_file_permissions(self):
        record = AuthenticationRecord(
            tenant_id="tenant-one",
            client_id="11111111-1111-1111-1111-111111111111",
            authority="login.microsoftonline.com",
            home_account_id="home-account-one",
            username="person@example.com",
        )

        with tempfile.TemporaryDirectory() as temporary_dir:
            path = Path(temporary_dir) / "state" / "authentication-record.json"
            store = AuthenticationRecordStore(path)
            store.save(record)

            loaded = store.load()

            self.assertIsNotNone(loaded)
            self.assertEqual(record.client_id, loaded.client_id)
            self.assertEqual(record.home_account_id, loaded.home_account_id)
            self.assertEqual(record.username, loaded.username)
            self.assertEqual(0o600, stat.S_IMODE(path.stat().st_mode))

    def test_invalid_record_has_recovery_instruction(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            path = Path(temporary_dir) / "authentication-record.json"
            path.write_text("not-json", encoding="utf-8")

            with self.assertRaisesRegex(RuntimeError, "Run login"):
                AuthenticationRecordStore(path).load()


class DeviceCodePromptTests(unittest.TestCase):
    def test_uses_verification_uri_returned_for_the_flow(self):
        output = StringIO()
        with redirect_stdout(output):
            device_code_prompt(
                "https://example.microsoft.test/device",
                "ABCD1234",
                datetime(2026, 8, 4, 9, 0, tzinfo=timezone.utc),
            )

        self.assertIn("https://example.microsoft.test/device", output.getvalue())
        self.assertIn("ABCD1234", output.getvalue())


if __name__ == "__main__":
    unittest.main()
