import unittest

from main import _loopback_host, _loopback_origin
from runtime.openai_api import redact_sensitive
from runtime.secret_store import protect_secret, unprotect_secret


class SecurityTests(unittest.TestCase):
    def test_only_loopback_hosts_and_origins_are_allowed(self):
        self.assertTrue(_loopback_host("localhost"))
        self.assertTrue(_loopback_host("127.0.0.1"))
        self.assertFalse(_loopback_host("attacker.example"))
        self.assertTrue(_loopback_origin("http://127.0.0.1:17863"))
        self.assertFalse(_loopback_origin("https://attacker.example"))

    def test_dpapi_round_trip_uses_encrypted_storage(self):
        encrypted = protect_secret("sk-test-secret-value")
        self.assertTrue(encrypted.startswith("dpapi:"))
        self.assertNotIn("sk-test-secret-value", encrypted)
        self.assertEqual(unprotect_secret(encrypted), "sk-test-secret-value")

    def test_error_redaction_removes_keys_and_local_paths(self):
        message = redact_sensitive(r"Bearer abcdefghijklmnop at D:\\Users\\name\\secret.txt")
        self.assertNotIn("abcdefghijklmnop", message)
        self.assertNotIn("secret.txt", message)
