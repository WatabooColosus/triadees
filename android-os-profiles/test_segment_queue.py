"""Exercise persistent segment progress using synthetic local profiles."""

import json
import tempfile
import unittest
from contextlib import closing

from local_profiles import _connect, dispatch
from segment_queue import clear, step
from semantic_memory import MODEL_SHA


class Permit:
    active = True

    def allowed(self):
        return self.active


class Transport:
    def metabolicSensors(self):
        return json.dumps({"ram_available_mb": 4096, "thermal": 0})

    def nomicVector(self, role, text):
        assert text.strip() and len(text.encode("utf-8")) <= 512
        return json.dumps(
            {
                "status": "PASS",
                "model_sha256": MODEL_SHA,
                "vector": [1.0] + [0.0] * 767,
            }
        )


class SegmentQueueTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        self.credentials = {"username": "segment-ci", "password": "test-only-pass"}
        self.token = self.op("", "localRegister", **self.credentials)["token"]
        cid = self.op(self.token, "localNew")["id"]
        self.turn = "long"
        self.source = "á" * 700
        with closing(_connect(self.root)) as con, con:
            con.execute(
                "INSERT INTO turns(id,conversation,question,status) "
                "VALUES (?,?,?,'completed')",
                (self.turn, cid, self.source),
            )
        self.permit = Permit()
        self.transport = Transport()

    def op(self, token, name, **values):
        return json.loads(dispatch(self.root, token, name, json.dumps(values)))

    def advance(self):
        return step(self.root, self.token, self.turn, self.transport, self.permit)

    def test_resume_and_no_duplicates(self):
        first = self.advance()
        self.assertEqual(first["persisted"], 1)
        self.assertFalse(first["complete"])
        self.op(self.token, "localLogout")
        self.token = self.op("", "localLogin", **self.credentials)["token"]
        self.assertEqual(self.advance()["persisted"], 2)
        last = self.advance()
        self.assertTrue(last["complete"])
        self.assertEqual(last["persisted"], 3)
        self.assertEqual(self.advance(), last)
        with closing(_connect(self.root)) as con:
            self.assertEqual(
                con.execute("SELECT question FROM turns WHERE id='long'").fetchone()[0],
                self.source,
            )
        self.assertEqual(clear(self.root, self.token), 3)

    def test_revoked_during_embedding(self):
        permit = self.permit

        class RevokingTransport(Transport):
            def nomicVector(self, role, text):
                permit.active = False
                return super().nomicVector(role, text)

        self.transport = RevokingTransport()
        self.assertEqual(self.advance()["status"], "PAUSED")
        with closing(_connect(self.root)) as con:
            self.assertEqual(
                con.execute("SELECT count(*) FROM segment_lab").fetchone()[0], 0
            )

    def test_excluded_and_changed_source(self):
        self.advance()
        with closing(_connect(self.root)) as con, con:
            con.execute("UPDATE turns SET question=? WHERE id='long'", ("b" * 900,))
        self.assertEqual(self.advance()["reason"], "segment_integrity")
        with closing(_connect(self.root)) as con, con:
            con.execute("INSERT INTO memory_excluded VALUES ('long')")
        self.assertEqual(self.advance()["status"], "PAUSED")
