import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import teaching_receipt as lab


def fixture():
    answers = {case[0]: case[2] for case in lab.CASES}
    return [
        {
            "case": case,
            "condition": condition,
            "actual": answers[case] if condition == "candidate" else "DESCONOCIDO",
        }
        for case, condition in lab.schedule()
    ]


class ReceiptTests(unittest.TestCase):
    def test_reopen_in_new_process(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "receipt.json"
            sha = lab.persist(path, lab.build_receipt(7, fixture()))
            result = subprocess.check_output(
                [
                    sys.executable,
                    "-c",
                    (
                        "import sys, pathlib, teaching_receipt as t; "
                        "print(t.verify(pathlib.Path(sys.argv[1]), "
                        "expected_sha=sys.argv[2],candidate_id=7)['decision'])"
                    ),
                    str(path),
                    sha,
                ],
                text=True,
            )
            self.assertEqual(result.strip(), "improved")
            self.assertFalse(
                lab.verify(path, expected_sha=sha, candidate_id=7)[
                    "production_activated"
                ]
            )
            with self.assertRaises(FileExistsError):
                lab.persist(path, lab.build_receipt(7, fixture()))

    def test_changed_identity_and_tamper(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "receipt.json"
            sha = lab.persist(path, lab.build_receipt(7, fixture()))
            with self.assertRaises(ValueError):
                lab.verify(path, expected_sha=sha, candidate_id=8)
            receipt = json.loads(path.read_text())
            receipt["candidate_correct"] = 999
            raw = lab.canonical(receipt)
            path.write_bytes(raw)
            with self.assertRaises(ValueError):
                lab.verify(path, expected_sha=sha, candidate_id=7)
            with self.assertRaises(ValueError):
                lab.verify(
                    path, expected_sha=hashlib.sha256(raw).hexdigest(), candidate_id=7
                )

    def test_missing_and_reordered(self):
        with self.assertRaises(ValueError):
            lab.build_receipt(7, fixture()[:-1])
        with self.assertRaises(ValueError):
            lab.build_receipt(7, list(reversed(fixture())))

    def test_negative_control_regression(self):
        rows = fixture()
        for row in rows:
            if row["case"] == "n2" and row["condition"] == "candidate":
                row["actual"] = "NORI"
        receipt = lab.build_receipt(7, rows)
        self.assertEqual(receipt["decision"], "regressed")
        self.assertFalse(receipt["controls_pass"])
        self.assertFalse(receipt["competence_certified"])

    def test_missing_file(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            self.assertRaises(FileNotFoundError),
        ):
            lab.verify(
                Path(folder) / "missing.json", expected_sha="0" * 64, candidate_id=7
            )


if __name__ == "__main__":
    unittest.main()
