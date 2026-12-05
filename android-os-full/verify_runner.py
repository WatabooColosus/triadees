"""Host readiness probe for the ORIGINAL Runner and the Android provider contract.

Uses synthetic transport, never claims JNI or device execution. Runs in a fresh
directory with no stable memory, network, or subprocesses. Not an OS sandbox.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import sys
import traceback
from contextlib import closing
from pathlib import Path
from unittest.mock import patch


def main(native_transport=None, native_telemetry=None) -> int:
    device = native_transport is not None
    if device and (not hasattr(sys, "getandroidapilevel") or native_telemetry is None):
        raise RuntimeError("native probe requires Android telemetry and transport")
    root = Path.cwd().resolve()
    if os.environ.get("TRIADE_RUNTIME_SCOPE") != "test":
        raise RuntimeError("test scope required")
    if any(root.iterdir()):
        raise RuntimeError("empty workspace required")
    report_path = Path(os.environ["TRIADE_FULL_REPORT"]).resolve()
    denied = []
    calls = []
    transport_calls = []
    platform_calls = []
    report = {
        "scope": "original_runner_device_probe"
        if device
        else "original_runner_host_contract",
        "status": "BLOCKED",
        "transport": "jni" if device else "synthetic",
        "real_android_inference": False,
        "stable_memory_promoted": False,
        "full_android_certified": False,
    }

    def guard(event, args):
        if event in {
            "socket.connect",
            "socket.getaddrinfo",
            "subprocess.Popen",
            "os.system",
        }:
            denied.append(
                {
                    "event": event,
                    "stack": [
                        {
                            "file": Path(frame.filename).name,
                            "function": frame.name,
                            "line": frame.lineno,
                        }
                        for frame in traceback.extract_stack(limit=32)[:-1]
                    ],
                }
            )
            raise PermissionError("offline host contract")

    # Discover actual import dependencies before spending another Android build.
    if os.environ.get("TRIADE_FULL_NO_API_DEPS") == "1":
        from importlib.abc import MetaPathFinder

        class DesktopDependencyGuard(MetaPathFinder):
            def find_spec(self, fullname, path=None, target=None):
                if fullname.split(".")[0] in {
                    "pydantic",
                    "pydantic_core",
                    "fastapi",
                    "uvicorn",
                }:
                    report.setdefault("blocked_imports", []).append(
                        {
                            "module": fullname,
                            "callers": [
                                {
                                    "file": Path(frame.filename).name,
                                    "function": frame.name,
                                    "line": frame.lineno,
                                }
                                for frame in traceback.extract_stack(limit=24)
                                if "importlib" not in frame.filename
                            ],
                        }
                    )
                    raise ModuleNotFoundError(
                        "desktop API dependency unavailable: " + fullname,
                        name=fullname,
                    )

        sys.meta_path.insert(0, DesktopDependencyGuard())
    sys.addaudithook(guard)
    try:
        from platform_adapters import PlatformTelemetry, host_platform_adapters
        from triade.models.android_native_provider import (
            MODEL,
            MODEL_SHA,
            PROVIDER,
            AndroidNativeProvider,
        )

        from triade.core.runner import TriadeRunner

        def transport(system, prompt, limit):
            transport_calls.append(
                {
                    "bytes": len((system + prompt).encode("utf-8")),
                    "max_tokens": limit,
                }
            )
            if device:
                raw = str(native_transport.generate(system, prompt, limit))
                evidence = json.loads(raw)
                transport_calls[-1]["generated_tokens"] = evidence.get(
                    "generated_tokens"
                )
                transport_calls[-1]["prompt_tokens"] = evidence.get("prompt_tokens")
                transport_calls[-1]["elapsed_ms"] = evidence.get("elapsed_ms")
                return raw
            return json.dumps(
                {
                    "status": "PASS",
                    "model_sha256": MODEL_SHA,
                    "cpu_threads": 2,
                    "gpu_layers": 0,
                    "context": 1024,
                    "response": "La suma es 12.",
                    "generated_tokens": 5,
                    "prompt_tokens": 80,
                }
            )

        class ObservedProvider(AndroidNativeProvider):
            def generate(self, model, prompt, system=None, options=None, **kwargs):
                result = super().generate(model, prompt, system, options, **kwargs)
                calls.append(
                    {
                        "model": model,
                        "prompt_bytes": len((system or "").encode("utf-8"))
                        + len(prompt.encode("utf-8")),
                        "ok": result.ok,
                        "error": result.error,
                        "structured_requested": kwargs.get("response_format")
                        is not None,
                    }
                )
                return result

        provider = ObservedProvider(transport)
        # The original migration loader uses a cwd-relative path. Copy only
        # repository schema assets into the disposable workspace, never a DB.
        source = Path(
            os.environ.get(
                "TRIADE_FULL_SOURCE", str(Path(__file__).resolve().parents[1])
            )
        ).resolve()
        assert (
            Path(sys.modules["triade.core.runner"].__file__)
            .resolve()
            .is_relative_to(source)
        ), "Runner imported outside certified source"
        migrations = source / "triade/memory/migrations"
        target = root / "triade/memory/migrations"
        shutil.copytree(migrations, target)
        report["migration_hashes"] = {
            str(p.relative_to(target)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(target.rglob("*.sql"))
        }
        assert "001_9A_semantic_memory.sql" in report["migration_hashes"]
        db = root / "quarantine" / "triade.db"
        db.parent.mkdir()
        runs = root / "quarantine" / "runs"
        cfg = root / "triade.yml"
        cfg.write_text("models:\n  provider: android-native\n", encoding="utf-8")
        telemetry = (
            PlatformTelemetry(**native_telemetry)
            if device
            else PlatformTelemetry.capture_host()
        )
        native_before = int(native_transport.getCalls()) if device else 0
        report["platform_profile"] = telemetry.source
        # Explicit platform adapters and model factory only. No cognitive
        # module or Safety decision is substituted.
        with (
            host_platform_adapters(telemetry, platform_calls),
            patch("triade.core.runner.create_model_client", return_value=provider),
        ):
            runner = TriadeRunner(
                runs_dir=runs,
                db_path=db,
                config_path=cfg,
                use_ollama=True,
                hypothalamus_model=MODEL,
                central_model=MODEL,
                auto_select_models=False,
            )
            assert runner.model_client is provider
            result = runner.run(
                "Cuanto es siete mas cinco?",
                source="test-android-full-runner",
                semantic_recall_enabled=False,
                semantic_allow_experimental=False,
                propose_neurons=False,
            )
        report["original_runner_returned"] = True
        report["runner_status"] = result.get("status")
        report["safety_status"] = result["safety"]["status"]
        report["central_model"] = result["models"]["central"]
        path = Path(result["run_path"]).resolve()
        assert path.is_relative_to(runs.resolve())
        required = (
            "input.json",
            "signals.json",
            "memory.json",
            "crystal.json",
            "plan.json",
            "safety.json",
            "output.json",
            "report.json",
            "integrity.json",
            "triadic_cycle_trace_verification.json",
            "qualia_state.json",
            "experimental_neuron_activity.json",
        )
        report["artifacts"] = {
            name: hashlib.sha256((path / name).read_bytes()).hexdigest()
            for name in required
        }
        trace = json.loads((path / "triadic_cycle_trace_verification.json").read_text())
        report["trace"] = trace["status"]
        with closing(
            sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
        ) as conn:
            report["sqlite_integrity"] = conn.execute("PRAGMA quick_check").fetchone()[
                0
            ]
            report["database_tables"] = [
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
                )
            ]
            report["run_records"] = conn.execute(
                "SELECT COUNT(*) FROM runs WHERE run_id=?", (result["run_id"],)
            ).fetchone()[0]
        assert report["sqlite_integrity"] == "ok"
        assert report["run_records"] == 1
        assert trace["status"] == "verified"
        assert result["status"] == "ok"
        assert result["safety"]["status"] == "approved"
        assert result["models"]["central"]["ok"], (
            "Central fell back or provider rejected"
        )
        assert result["models"]["central"]["provider"] == PROVIDER
        assert transport_calls
        assert platform_calls, "platform adapters not exercised"
        assert not denied, "desktop/network calls attempted"
        outside = []
        for name, module in list(sys.modules.items()):
            if name == "triade" or name.startswith("triade."):
                filename = getattr(module, "__file__", None)
                if filename and not Path(filename).resolve().is_relative_to(source):
                    outside.append(name)
        report["outside_source_modules"] = outside
        assert not outside, "unexpected repository fallback"
        assert not report.get("blocked_imports"), "desktop API imports attempted"
        if device:
            count = int(native_transport.getCalls()) - native_before
            report["native_calls"] = count
            assert count == len(transport_calls) and count > 0
            assert all(
                (item.get("generated_tokens") or 0) > 0 for item in transport_calls
            )
            report["real_android_inference"] = True
            report["status"] = "DEVICE_RUNNER_PASS"
        else:
            report["status"] = "HOST_CONTRACT_PASS"
    except Exception as exc:  # noqa: BLE001 - diagnostic boundary, fail closed
        report["blocker"] = f"{type(exc).__name__}: {exc}"
    finally:
        report["platform_adapter_calls"] = platform_calls
        report["provider_calls"] = calls
        report["transport_calls"] = transport_calls
        report["denied_operations"] = denied
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
    return 0 if report["status"] in {"HOST_CONTRACT_PASS", "DEVICE_RUNNER_PASS"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
