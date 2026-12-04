"""Identity binding tests use simulated trusted SDK claims, not live Google auth."""
import json
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch

from google_profiles import _db, enroll_verified, list_profiles, unlock
from local_profiles import dispatch


class GoogleProfileTests(unittest.TestCase):
    def test_identity_and_offline_access(self):
        with tempfile.TemporaryDirectory() as root:
            a = enroll_verified(root, "test-project", "firebase-a", "google-a",
                                "a@example.test", "local-secret-a")
            cid = json.loads(dispatch(root, a["token"], "localNew", "{}"))["id"]
            alice = list_profiles(root, "test-project")[0]["owner"]
            self.assertIn("error", unlock(root, "test-project", alice, "wrong-secret"))
            offline = unlock(root, "test-project", alice, "local-secret-a")
            self.assertEqual(offline["identity"], "google_registered_offline")
            self.assertEqual(json.loads(dispatch(root, offline["token"], "localList", "{}"))
                             ["conversations"][0]["id"], cid)
            # Same email must never merge different Google subjects.
            b = enroll_verified(root, "test-project", "firebase-b", "google-b",
                                "a@example.test", "local-secret-b")
            self.assertEqual(json.loads(dispatch(root, b["token"], "localList", "{}"))
                             ["conversations"], [])
            with self.assertRaises(PermissionError):
                dispatch(root, b["token"], "localHistory", json.dumps({"id": cid}))
            with self.assertRaises(PermissionError):
                enroll_verified(root, "test-project", "firebase-a", "google-b",
                                "a@example.test", "local-secret-c")
            # Email changes preserve account identity, not data loss.
            a2 = enroll_verified(root, "test-project", "firebase-a", "google-a",
                                 "changed@example.test", "local-secret-new")
            self.assertEqual(json.loads(dispatch(root, a2["token"], "localList", "{}"))
                             ["conversations"][0]["id"], cid)
            self.assertIn("error", unlock(root, "test-project", alice, "local-secret-a"))
            self.assertEqual(len(list_profiles(root, "other-project")), 0)

    def test_revalidation_and_rate_limit(self):
        with tempfile.TemporaryDirectory() as root:
            enroll_verified(root, "p", "u", "s", "a@example.test", "local-secret-a")
            a = list_profiles(root, "p")[0]
            with patch("google_profiles.time.time", return_value=a["validated_at"]+31*86400):
                self.assertIn("nuevamente", unlock(root, "p", a["owner"], "local-secret-a")["error"])
            for _ in range(5):
                self.assertIn("error", unlock(root, "p", a["owner"], "local-secret-b"))
            self.assertIn("Demasiados", unlock(root, "p", a["owner"], "local-secret-a")["error"])
            with closing(_db(root)) as con:
                row = con.execute("SELECT password_hash,salt FROM accounts").fetchone()
                self.assertEqual(len(row["password_hash"]), 32)
                self.assertNotEqual(row["password_hash"], b"local-secret-a")

if __name__ == "__main__":
    unittest.main()
