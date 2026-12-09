"""Audit generated mobile packages, not APK publication or runtime authority."""

import json
import sys
from pathlib import Path

from package_mobile import package, sha
from pv26_runner_inventory import inventory


def audit(source, default, probe):
    source, default, probe = map(Path, (source, default, probe))
    profiles = {}
    for label, root in (("default", default), ("probe", probe)):
        manifest = json.loads((root / "mobile_sources.json").read_text())
        for name, hashes in manifest.items():
            if sha(root / name) != hashes["packaged_sha256"]:
                raise ValueError("package hash mismatch: " + name)
        report = inventory(source, root)
        roots = report["roots"]
        assert roots["triade.core.runner"]["packaged"] is (label == "probe")
        assert not roots["triade.workers.worker_loop"]["packaged"]
        for module in (
            "worker_supervisor_lab.py",
            "worker_neuron_plan_lab.py",
            "worker_education_lab.py",
            "worker_education_consolidation.py",
        ):
            assert not (root / module).exists()
        profiles[label] = {
            "manifest_entries": len(manifest),
            "transformed_entries": sum(
                row["source_sha256"] != row["packaged_sha256"]
                for row in manifest.values()
            ),
            "runner_direct_missing": roots["triade.core.runner"][
                "direct_missing_from_mobile"
            ],
            "worker_direct_missing": roots["triade.workers.worker_loop"][
                "direct_missing_from_mobile"
            ],
            "static_missing": len(report["missing_from_mobile"]),
        }
    # A probe target cannot be reused for a default build.
    original = sha(probe / "mobile_sources.json")
    try:
        package(source, probe)
    except ValueError as exc:
        if "experimental Runner files" not in str(exc):
            raise
    else:
        raise AssertionError("contaminated default package accepted")
    assert sha(probe / "mobile_sources.json") == original
    return {
        "scope": "generated_python_package_boundary",
        "profiles": profiles,
        "contaminated_target_rejected": True,
        "native_execution_attested": False,
        "full_worker_loop": False,
        "production_activated": False,
    }


if __name__ == "__main__":
    print(json.dumps(audit(*sys.argv[1:]), indent=2, sort_keys=True))
    print("PV27_RELEASE_BOUNDARY_PASS production=false native=false")
