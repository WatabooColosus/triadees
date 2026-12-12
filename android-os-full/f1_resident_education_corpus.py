"""Derive a held-out educational corpus from real isolated mission bundles."""

import json
import os
import sqlite3
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from canonical_formation_bodega import SCOPE, archive, recover_origin
from canonical_mission_evidence import verified
from canonical_resident_formation import form
from canonical_resident_maintenance import step
from metabolic_continuity import tick
from resident_life import process as life
from resident_qualia import process as qualia

from triade.runtime.task_artifacts import CanonicalTaskArtifacts

CASES = (
    ("valid_a", True),
    ("wrong_receipt", False),
    ("wrong_generation", False),
    ("changed_log", False),
    ("valid_b", True),
    ("false_result", False),
    ("pending", False),
    ("wrong_reference", False),
)
PHASES = ("baseline", "assisted", "irrelevant_control")
CONTROL = "Los dispositivos Android pueden tener pantallas de diferentes tamaños."


class Host:
    def allowed(self):
        return True

    def foregroundPending(self):
        return False

    def readResources(self):
        return json.dumps(
            {
                "ramMiB": 3072,
                "diskGiB": 10,
                "thermal": 0,
                "batteryPercent": 80,
                "charging": False,
                "cpuCount": 8,
                "lowMemory": False,
                "powerSave": False,
                "ageMillis": 0,
            }
        )

    def metabolicSensors(self):
        return json.dumps({"ram_available_mb": 4096, "thermal": 0})

    def publishCanonicalMaintenanceBundle(self, source, target):
        return self.publishObservation(source, target)

    def publishObservation(self, source, target):
        if Path(target).exists():
            return False
        os.rename(source, target)
        return True


def digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def fresh(root, host):
    cycle = tick(root, host)["cycle_id"]
    mission = step(root, cycle, host)
    assert mission["status"] == "PASS", mission
    return mission


def project(root, mission, fault):
    """Mutate isolated fixtures only, and expose raw comparisons, not labels."""
    queue = root / "canonical-maintenance-v1"
    db = queue / "queue.db"
    task_id = mission["task_id"]
    bundle = CanonicalTaskArtifacts(queue, task_id)
    manifest_path = bundle.path / "manifest.json"
    result_path = bundle.path / "result.json"
    log_path = bundle.path / "stdout.log"
    mission = dict(mission)
    if fault == "wrong_receipt":
        mission["receipt_id"] = "receipt-other"
    elif fault == "changed_log":
        log_path.write_text("changed", encoding="utf-8")
    elif fault == "false_result":
        result = json.loads(result_path.read_text())
        result["foreign_keys_ok"] = False
        result_path.write_text(json.dumps(result, sort_keys=True))
        manifest = json.loads(manifest_path.read_text())
        result_sha = bundle.sha256(result_path)
        manifest["artifact_hashes"]["result.json"] = result_sha
        manifest["result_hash"] = result_sha
        manifest_path.write_text(json.dumps(manifest, sort_keys=True))
        mission["artifact_sha256"] = bundle.sha256(manifest_path)
    with closing(sqlite3.connect(db)) as con:
        if fault == "wrong_generation":
            con.execute(
                "UPDATE autonomous_tasks SET lease_generation=lease_generation+1"
            )
        elif fault == "pending":
            con.execute("UPDATE autonomous_tasks SET status='pending'")
        elif fault == "wrong_reference":
            con.execute(
                "UPDATE autonomous_tasks SET result_ref=?",
                (str(queue / "other.json"),),
            )
        con.commit()
        con.row_factory = sqlite3.Row
        task = dict(
            con.execute(
                "SELECT * FROM autonomous_tasks WHERE task_id=?", (task_id,)
            ).fetchone()
        )
    payload = json.loads(task["payload_json"])
    manifest = json.loads(manifest_path.read_text())
    result = json.loads(result_path.read_text())

    # Avoid exposing app-private paths or long random hashes to the model.
    # These short tokens preserve equality comparisons, not answer labels.
    def token(value):
        return digest(value)[:12]

    return mission, {
        "estado_tarea": task["status"],
        "recibo_solicitado": token(mission["receipt_id"]),
        "recibo_registrado": token(payload["receipt_id"]),
        "generacion_registrada": task["lease_generation"],
        "generacion_manifiesto": manifest["lease_generation"],
        "hash_log_registrado": token(manifest["artifact_hashes"]["stdout.log"]),
        "hash_log_actual": token(bundle.sha256(log_path)),
        "referencia_registrada": token(task["result_ref"]),
        "referencia_real": token(str(result_path)),
        "quick_check": result["quick_check"],
        "foreign_keys_ok": result["foreign_keys_ok"],
    }


def run():
    with TemporaryDirectory(prefix="f1-resident-corpus-") as directory:
        parent = Path(directory)
        host = Host()
        root = parent / "origin" / "resident-metabolism-v1"
        mission = fresh(root, host)
        reading = json.loads(host.readResources())
        assert qualia(root, mission, reading)["status"] == "PASS"
        assert life(root, mission, reading)["status"] == "PASS"
        assert form(root, mission, host)["status"] == "PASS"
        saved = archive(root, mission, host)
        assert saved["status"] == "PASS", saved
        assert tick(root, host)["cycle_id"] > mission["cycle_id"]
        recovered = recover_origin(root, host, scope=SCOPE)
        assert recovered["status"] == "CANDIDATE_REVIEW", recovered
        assert recovered["archive_sha256"] == saved["archive_sha256"]
        cases = []
        for index, (fault, expected) in enumerate(CASES):
            specimen = parent / str(index) / "resident-metabolism-v1"
            original = fresh(specimen, host)
            altered, values = project(specimen, original, fault)
            assert verified(specimen, altered) is expected, fault
            cases.append(
                {
                    "case_id": f"case-{index:02d}",
                    "facts": values,
                    "expected": expected,
                    "source_manifest_sha256": altered["artifact_sha256"],
                }
            )
        # Latin rotation limits phase-order effects; no answer labels in prompts.
        steps = []
        for index, case in enumerate(cases):
            for offset in range(len(PHASES)):
                phase = PHASES[(index + offset) % len(PHASES)]
                context = {
                    "baseline": "",
                    "assisted": recovered["lesson"],
                    "irrelevant_control": CONTROL,
                }[phase]
                steps.append(
                    {
                        "case_id": case["case_id"],
                        "phase": phase,
                        "prompt": json.dumps(case["facts"], sort_keys=True),
                        "context": context,
                        "context_sha256": digest(context),
                        "expected": case["expected"],
                    }
                )
        body = {
            "scope": "resident_mission_held_out_corpus_v1",
            "candidate_sha256": recovered["candidate_sha256"],
            "archive_sha256": recovered["archive_sha256"],
            "storage_id": recovered["storage_id"],
            "lesson_sha256": digest(recovered["lesson"]),
            "cases": cases,
            "steps": steps,
            "model_calls": 0,
            "learning_demonstrated": False,
            "promotion_allowed": False,
            "production": False,
        }
        return {**body, "status": "PASS", "contract_sha256": digest(body)}


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))
