"""Regression for the actual V130 observation_capacity failure."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import resident_life
import resident_qualia
from metabolic_continuity import tick
from resident_mission import execute


class Sensors:
    def metabolicSensors(self):
        return json.dumps({"ram_available_mb": 3072, "thermal": 0})


READING = {
    "ramMiB": 3072,
    "diskGiB": 10,
    "thermal": 0,
    "batteryPercent": 80,
    "charging": False,
    "cpuCount": 8,
    "lowMemory": False,
    "powerSave": False,
}


def mission(root):
    cycle = tick(root, Sensors())
    assert cycle["status"] == "PASS", cycle
    result = execute(root, cycle["cycle_id"])
    assert result["status"] == "PASS", result
    return {**result, "cycle_id": cycle["cycle_id"]}


def hashes(folder):
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in folder.iterdir()
        if p.is_file()
    }


class ResidentContinuityTests(unittest.TestCase):
    def test_legacy_saturation_and_life_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = mission(root)
            initial = resident_life.process(root, first, READING)
            self.assertEqual(initial["status"], "PASS", initial)
            task = first["task_id"]
            source = resident_qualia.observation_path(root, task, first["cycle_id"])
            legacy = root / "qualia-observations"
            # Reproduce V130's WAL-mode standalone evidence. The write
            # connection closes before relocation, just as in production.
            from triade.db import sqlite3

            with sqlite3.connect(source) as con:
                self.assertEqual(
                    con.execute("PRAGMA journal_mode=WAL").fetchone()[0], "wal"
                )
            source.rename(legacy / source.name)
            life_root = root / "life-observations"
            report = life_root / "segments-v2" / source.parent.name / (task + ".json")
            report.rename(life_root / report.name)
            # One authentic old record plus 127 inert capacity sentinels.
            for i in range(127):
                (legacy / f"capacity-fixture-{i}.sqlite3").write_bytes(b"untouched")
            before = hashes(legacy)
            old_life = hashes(life_root)
            self.assertEqual(len(before), 128)
            self.assertTrue(resident_life.process(root, first, READING)["reused"])
            self.assertEqual(hashes(legacy), before)
            second = mission(root)
            observed = resident_qualia.process(root, second, READING)
            self.assertEqual(observed["status"], "PASS", observed)
            self.assertFalse(observed["reused"])
            recovered = resident_life.process(root, second, READING)
            self.assertEqual(recovered["status"], "PASS", recovered)
            self.assertFalse(recovered["continuous_runner"])
            self.assertTrue(resident_life.process(root, second, READING)["reused"])
            self.assertEqual(hashes(legacy), before)
            self.assertEqual(hashes(life_root), old_life)
            # No new writes when capacity is denied by real filesystem reserve.
            third = mission(root)
            with patch.object(resident_qualia, "DISK_RESERVE", 2**63):
                blocked = resident_qualia.process(root, third, READING)
            self.assertEqual(blocked["reason"], "observation_disk_reserve")
            self.assertFalse(
                resident_qualia.observation_path(
                    root, third["task_id"], third["cycle_id"]
                ).exists()
            )
            self.assertEqual(hashes(legacy), before)
            self.assertEqual(
                resident_qualia.observation_path(root, task, 129),
                legacy / (task + ".sqlite3"),
            )
            self.assertEqual(
                resident_qualia.observation_path(
                    root, "task-" + "f" * 32, 129
                ).parent.name,
                "1",
            )

    def test_original_qualia_and_life_contracts(self):
        with tempfile.TemporaryDirectory() as tmp:
            for module in (resident_qualia, resident_life):
                self.assertEqual(
                    json.loads(module.certify(tmp, Sensors()))["status"], "PASS"
                )


if __name__ == "__main__":
    unittest.main()
