"""Identity binding tests use simulated trusted SDK claims, not live Google auth."""

import hashlib
import json
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch

from google_profiles import (
    _db,
    enroll_admin_json,
    enroll_verified,
    list_admin_json,
    list_profiles,
    remember_admin_json,
    resume_admin_json,
    revalidate_admin_json,
    revoke_admin_json,
    unlock,
    unlock_admin_json,
)
from local_profiles import _SESSIONS, dispatch


class GoogleProfileTests(unittest.TestCase):
    def test_identity_and_offline_access(self):
        with tempfile.TemporaryDirectory() as root:
            a = enroll_verified(
                root,
                "test-project",
                "firebase-a",
                "google-a",
                "a@example.test",
                "local-secret-a",
            )
            cid = json.loads(dispatch(root, a["token"], "localNew", "{}"))["id"]
            alice = list_profiles(root, "test-project")[0]["owner"]
            self.assertIn("error", unlock(root, "test-project", alice, "wrong-secret"))
            offline = unlock(root, "test-project", alice, "local-secret-a")
            self.assertEqual(offline["identity"], "google_registered_offline")
            self.assertEqual(
                json.loads(dispatch(root, offline["token"], "localList", "{}"))[
                    "conversations"
                ][0]["id"],
                cid,
            )
            # Same email must never merge different Google subjects.
            b = enroll_verified(
                root,
                "test-project",
                "firebase-b",
                "google-b",
                "a@example.test",
                "local-secret-b",
            )
            self.assertEqual(
                json.loads(dispatch(root, b["token"], "localList", "{}"))[
                    "conversations"
                ],
                [],
            )
            with self.assertRaises(PermissionError):
                dispatch(root, b["token"], "localHistory", json.dumps({"id": cid}))
            with self.assertRaises(PermissionError):
                enroll_verified(
                    root,
                    "test-project",
                    "firebase-a",
                    "google-b",
                    "a@example.test",
                    "local-secret-c",
                )
            # Email changes preserve account identity, not data loss.
            a2 = enroll_verified(
                root,
                "test-project",
                "firebase-a",
                "google-a",
                "changed@example.test",
                "local-secret-new",
            )
            self.assertEqual(
                json.loads(dispatch(root, a2["token"], "localList", "{}"))[
                    "conversations"
                ][0]["id"],
                cid,
            )
            self.assertIn(
                "error", unlock(root, "test-project", alice, "local-secret-a")
            )
            self.assertEqual(len(list_profiles(root, "other-project")), 0)

    def test_revalidation_and_rate_limit(self):
        with tempfile.TemporaryDirectory() as root:
            enroll_verified(root, "p", "u", "s", "a@example.test", "local-secret-a")
            a = list_profiles(root, "p")[0]
            with patch(
                "google_profiles.time.time", return_value=a["validated_at"] + 31 * 86400
            ):
                self.assertIn(
                    "nuevamente",
                    unlock(root, "p", a["owner"], "local-secret-a")["error"],
                )
            for _ in range(5):
                self.assertIn("error", unlock(root, "p", a["owner"], "local-secret-b"))
            self.assertIn(
                "Demasiados", unlock(root, "p", a["owner"], "local-secret-a")["error"]
            )
            with closing(_db(root)) as con:
                row = con.execute("SELECT password_hash,salt FROM accounts").fetchone()
                self.assertEqual(len(row["password_hash"]), 32)
                self.assertNotEqual(row["password_hash"], b"local-secret-a")

    def test_admin_allowlist(self):
        with tempfile.TemporaryDirectory() as root:
            allowed = hashlib.sha256(b"admin@example.test").hexdigest()
            with self.assertRaises(PermissionError):
                enroll_admin_json(
                    root,
                    "p",
                    "u",
                    "s",
                    "other@example.test",
                    "local-secret-123",
                    allowed,
                )
            with self.assertRaises(PermissionError):
                enroll_admin_json(
                    root, "p", "u", "s", "admin@example.test", "local-secret-123", ""
                )
            self.assertEqual(list_profiles(root, "p"), [])
            a = json.loads(
                enroll_admin_json(
                    root,
                    "p",
                    "u",
                    "s",
                    "Admin@example.test",
                    "local-secret-123",
                    allowed,
                )
            )
            self.assertEqual(a["identity"], "google_verified")
            owner = json.loads(list_admin_json(root, "p", allowed))["profiles"][0][
                "owner"
            ]
            with self.assertRaises(PermissionError):
                enroll_admin_json(
                    root,
                    "p",
                    "new-uid",
                    "new-sub",
                    "admin@example.test",
                    "local-secret-456",
                    allowed,
                )
            with self.assertRaises(PermissionError):
                unlock_admin_json(root, "p", owner, "local-secret-123", "")
            self.assertEqual(
                json.loads(
                    unlock_admin_json(root, "p", owner, "local-secret-123", allowed)
                )["identity"],
                "google_registered_offline",
            )
            self.assertEqual(json.loads(list_admin_json(root, "p", ""))["profiles"], [])

    def test_remembered_admin_across_process_and_logout(self):
        with tempfile.TemporaryDirectory() as root:
            allowed = hashlib.sha256(b"admin@example.test").hexdigest()
            args = (root, "p", "u", "s", "admin@example.test")
            self.assertFalse(
                json.loads(revalidate_admin_json(*args, allowed))["registered"]
            )
            auth = json.loads(enroll_admin_json(*args, "local-secret-123", allowed))
            cid = json.loads(dispatch(root, auth["token"], "localNew", "{}"))["id"]
            ticket = json.loads(remember_admin_json(root, auth["token"], "p", allowed))[
                "ticket"
            ]
            _SESSIONS.clear()
            restored = json.loads(resume_admin_json(root, ticket, "p", allowed))
            self.assertNotEqual(auth["token"], restored["token"])
            self.assertEqual(
                json.loads(dispatch(root, restored["token"], "localList", "{}"))[
                    "conversations"
                ][0]["id"],
                cid,
            )
            with self.assertRaises(PermissionError):
                resume_admin_json(root, ticket, "other-project", allowed)
            with self.assertRaises(PermissionError):
                resume_admin_json(root, ticket, "p", "")
            with self.assertRaises(PermissionError):
                resume_admin_json(root, "x" * 43, "p", allowed)
            profile = list_profiles(root, "p")[0]
            with (
                patch(
                    "google_profiles.time.time",
                    return_value=profile["validated_at"] + 31 * 86400,
                ),
                self.assertRaises(PermissionError),
            ):
                resume_admin_json(root, ticket, "p", allowed)
            revoke_admin_json(root, restored["token"])
            dispatch(root, restored["token"], "localLogout", "{}")
            with self.assertRaises(PermissionError):
                resume_admin_json(root, ticket, "p", allowed)
            existing = json.loads(revalidate_admin_json(*args, allowed))
            self.assertTrue(existing["registered"])
            self.assertEqual(
                json.loads(dispatch(root, existing["token"], "localList", "{}"))[
                    "conversations"
                ][0]["id"],
                cid,
            )


if __name__ == "__main__":
    unittest.main()
