"""Exercise cooperating receipt writers in independent host processes."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import teaching_receipt as lab

WRITER = """
import sys
from pathlib import Path
import teaching_receipt as lab
root = Path(sys.argv[1])
answers = {case[0]: case[2] for case in lab.CASES}
rows = [
    {"case": case, "condition": condition, "actual": answers[case]}
    for case, condition in lab.schedule()
]
try:
    sha = lab.persist(root / "receipt.json", lab.build_receipt(7, rows))
except FileExistsError:
    print("denied")
else:
    print("written:" + sha)
"""


class ReservationTests(unittest.TestCase):
    def test_two_independent_writers(self):
        with tempfile.TemporaryDirectory() as folder:
            command = [sys.executable, "-c", WRITER, folder]
            with (
                subprocess.Popen(
                    command, stdout=subprocess.PIPE, text=True
                ) as first,
                subprocess.Popen(
                    command, stdout=subprocess.PIPE, text=True
                ) as second,
            ):
                outputs = []
                for process in (first, second):
                    output, _ = process.communicate(timeout=10)
                    self.assertEqual(process.returncode, 0)
                    outputs.append(output.strip())
            self.assertEqual(outputs.count("denied"), 1)
            written = [x for x in outputs if x.startswith("written:")]
            self.assertEqual(len(written), 1)
            root = Path(folder)
            sha = written[0].split(":", 1)[1]
            receipt = lab.verify(
                root / "receipt.json", expected_sha=sha, candidate_id=7
            )
            self.assertFalse(receipt["production_activated"])
            self.assertEqual(
                {p.name for p in root.iterdir()},
                {"receipt.json", "receipt.json.reserved"},
            )

    def test_interrupted_reservation_stays_denied(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "receipt.json.reserved").touch(mode=0o600)
            result = subprocess.check_output(
                [sys.executable, "-c", WRITER, folder], text=True, timeout=10
            )
            self.assertEqual(result.strip(), "denied")
            self.assertFalse((root / "receipt.json").exists())

    def test_existing_receipt_without_reservation_is_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "receipt.json"
            path.write_bytes(b"previous evidence")
            result = subprocess.check_output(
                [sys.executable, "-c", WRITER, folder], text=True, timeout=10
            )
            self.assertEqual(result.strip(), "denied")
            self.assertEqual(path.read_bytes(), b"previous evidence")


if __name__ == "__main__":
    unittest.main()
