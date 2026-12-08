"""Repeated full maintenance observations in the packaged mobile runtime."""

import gc
import json
import os
import resource
import tempfile
import time
import unittest
from pathlib import Path

import resident_life
import resident_qualia
from metabolic_continuity import tick
from pv26_central_maintenance import supervisor_step_json
from test_pv26_resident_maintenance import Sensors, resources

from triade.db import connection_metrics, sqlite3


class Host(Sensors):
    allowed_now = True
    publications = 0

    def allowed(self):
        return self.allowed_now

    def foregroundPending(self):
        return False

    def readResources(self):
        return json.dumps(resources())

    def publishObservation(self, staged, target):
        if not self.allowed():
            return False
        os.replace(staged, target)
        self.publications += 1
        return True


def fd_count():
    return len(list(Path("/proc/self/fd").iterdir()))


class ResidentStabilityTests(unittest.TestCase):
    def run_cycle(self, root, host):
        cycle = tick(root, host)
        self.assertEqual(cycle["status"], "PASS", cycle)
        ident = cycle["cycle_id"]
        mission = json.loads(supervisor_step_json(root, ident, host))
        self.assertTrue(mission["mission_verified"], mission)
        self.assertTrue(mission["central_reviewed"])
        self.assertFalse(mission["runner_connected"])
        mission["cycle_id"] = ident
        args = (root, json.dumps(mission), host.readResources(), host)
        qualia = json.loads(resident_qualia.process_json(*args))
        life = json.loads(resident_life.process_json(*args))
        self.assertEqual(qualia["status"], "PASS", qualia)
        self.assertEqual(life["status"], "PASS", life)
        self.assertFalse(life["continuous_runner"])
        host.allowed_now = False
        denied = json.loads(resident_life.process_json(*args))
        self.assertEqual(denied["status"], "PAUSED")
        host.allowed_now = True
        replay = json.loads(supervisor_step_json(root, ident, host))
        self.assertEqual(replay["task_id"], mission["task_id"])
        self.assertTrue(replay["reused"])
        self.assertTrue(json.loads(resident_life.process_json(*args))["reused"])
        return mission["task_id"]

    def test_repeated_resident_pipeline(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            host = Host()
            tasks = {self.run_cycle(root, host)}
            gc.collect()
            initial = connection_metrics()
            initial_fd = fd_count()
            durations = []
            for _ in range(8):
                start = time.monotonic()
                task = self.run_cycle(root, host)
                durations.append(time.monotonic() - start)
                self.assertNotIn(task, tasks)
                tasks.add(task)
                self.assertEqual(
                    connection_metrics()["open_connections"],
                    initial["open_connections"],
                )
                self.assertLessEqual(fd_count(), initial_fd)
            gc.collect()
            final = connection_metrics()
            self.assertEqual(
                final["opened_total"] - initial["opened_total"],
                final["closed_total"] - initial["closed_total"],
            )
            self.assertEqual(host.publications, 18)
            self.assertFalse(list(root.rglob("staging-*")))
            with sqlite3.connect(root / "metabolic.sqlite3") as con:
                self.assertEqual(con.execute("PRAGMA quick_check").fetchone()[0], "ok")
            print(
                json.dumps(
                    {
                        "scope": "linux_packaged_mobile_fixture",
                        "measured_cycles": len(durations),
                        "warmup_cycles": 1,
                        "publications": host.publications,
                        "open_connections_delta": (
                            final["open_connections"] - initial["open_connections"]
                        ),
                        "fd_delta": fd_count() - initial_fd,
                        "max_cycle_ms": round(max(durations) * 1000, 2),
                        "peak_rss_kib": resource.getrusage(
                            resource.RUSAGE_SELF
                        ).ru_maxrss,
                        "production": False,
                        "native_authority_tested": False,
                    },
                    sort_keys=True,
                )
            )
