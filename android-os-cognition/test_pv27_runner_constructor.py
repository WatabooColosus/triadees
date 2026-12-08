"""Construct the canonical Runner from the isolated mobile probe package."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from triade.models.android_native_provider import MODEL, AndroidNativeProvider

from triade.core.runner import TriadeRunner
from triade.db import connection_metrics, sqlite3


class RunnerConstructorTests(unittest.TestCase):
    def test_canonical_constructor_and_close(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "profile.sqlite3"
            baseline = connection_metrics()["open_connections"]

            def unexpected_transport(*args):
                raise AssertionError("constructor cannot generate")

            provider = AndroidNativeProvider(unexpected_transport)
            with (
                patch("socket.socket.connect", side_effect=AssertionError("network")),
                patch("subprocess.Popen", side_effect=AssertionError("subprocess")),
                patch("triade.core.runner.create_model_client") as factory,
                patch("triade.core.runner.HardwareProfiler") as profiler,
            ):
                runner = TriadeRunner(
                    runs_dir=root / "runs",
                    db_path=db,
                    config_path=root / "missing.yml",
                    use_ollama=False,
                    injected_model_client=provider,
                    shared_model=MODEL,
                    local_only=True,
                    constructor_only=True,
                )
                try:
                    self.assertIs(runner.central.model_client, provider)
                    self.assertIs(runner.hypothalamus.model_client, provider)
                    self.assertEqual(runner.central_model, MODEL)
                    self.assertEqual(runner.hypothalamus_model, MODEL)
                    self.assertFalse(runner.model_selection["enabled"])
                    with self.assertRaisesRegex(RuntimeError, "constructor probe"):
                        runner.run("synthetic fixture")
                    with self.assertRaisesRegex(RuntimeError, "explicit semantic"):
                        runner._get_semantic_search_engine()
                    factory.assert_not_called()
                    profiler.assert_not_called()
                finally:
                    runner.close()
                    runner.close()
            self.assertFalse((root / "runs").exists())
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            with sqlite3.connect(db) as conn:
                count = conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
                self.assertEqual(count, 0)
                self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")
            print(
                "PV27_RUNNER_CONSTRUCTOR_PASS canonical=true run=false production=false"
            )
